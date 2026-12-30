//! The server's client scripts: downloads bundles, feeds the sandbox what
//! scripts may read each frame and applies what they asked for.
use super::{
    menu::{blip_color, MapBlip, Page, WAYPOINT},
    State, ORIGIN,
};
use sa_lua::client::{EntityView, Output, PlayerView, View, INTERACT};
use sa_net::entities::ModelRef;
use winit::keyboard::KeyCode;

/// SA world coordinates of a pose (`[x - ORIGIN.x, z, ORIGIN.y - y]`), as
/// sa-server reports them.
fn world_position(position: [f32; 3]) -> [f32; 3] {
    [
        position[0] + ORIGIN[0],
        ORIGIN[1] - position[2],
        position[1],
    ]
}

impl State {
    pub(super) fn update_client_scripts(&mut self) {
        let Some(session) = self.network_session.as_ref().filter(|_| !self.network_host) else {
            return;
        };
        for sha256 in self.scripts.take_requests() {
            session.request_script(&sha256);
        }
        if let Some(sha256) = self.web.wanted_part() {
            session.request_script(&sha256);
        }
        for (sha256, bytes) in session.take_scripts() {
            if self.web.received(&sha256, &bytes) {
                continue;
            }
            if let Err(error) = self.scripts.load(&sha256, &bytes) {
                self.chat
                    .log(format!("Client script bundle rejected: {error}"));
            }
        }
        let local = self.local_pose();
        let players = self
            .script_peers
            .iter()
            .map(|peer| {
                let pose = if peer.id == self.script_local_id {
                    local
                } else {
                    peer.pose
                };
                let ride = if peer.id == self.script_local_id {
                    self.passenger
                } else {
                    pose.ride
                };
                PlayerView {
                    id: peer.id,
                    name: peer.name.clone(),
                    position: world_position(pose.position),
                    heading: pose.yaw.to_degrees().rem_euclid(360.0),
                    in_vehicle: pose.driving || ride.is_some(),
                    ride: ride.map(|ride| (ride.owner, ride.seat)),
                    car: pose.vehicle.filter(|_| pose.driving).map(|car| {
                        let heading = car.yaw.to_degrees().rem_euclid(360.0);
                        (world_position(car.position), heading, pose.speed)
                    }),
                }
            })
            .collect();
        let keys = self.script_keys();
        self.scripts.choose_keys(&self.menu.settings.script_keys);
        if self.menu.page == Some(Page::Controls) {
            self.menu.script_keys = self.scripts.key_mappings();
            if self.speech.range > 0.0 {
                let talk = crate::voice_chat::talk_key(&self.menu.settings);
                self.menu.script_keys.insert(0, talk);
            }
        }
        let game = self.script_game();
        self.script_view.look = [0.0; 2];
        self.scripts.tick(View {
            local_id: self.script_local_id,
            players,
            entities: self.entity_views(),
            network: self.script_network,
            keys,
            game,
            rays: std::mem::take(&mut self.script_view.rays),
            voice: self.speech.view.clone(),
        });
        self.script_view.wishes = self.scripts.wishes();
        let own = self.pack.server_vehicle;
        if let Some((car, _)) = &mut self.car {
            car.upgrades = own.map_or([1.0; 3], |own| self.scripts.vehicle_upgrades(own));
        }
        if let Some(paint) = own.and_then(|own| self.scripts.vehicle_paint(own)) {
            self.pack.paint = paint;
        }
        self.cast_script_rays();
        if let Some(driver) = self.script_view.wishes.ride {
            if self.passenger.is_none() && self.ride_request.is_none() && !self.driving {
                self.request_ride(Some(driver));
            }
        }
        let controlled = self.scripts.controlled();
        if let Some(session) = &self.network_session {
            let moves: Vec<sa_net::EntityMove> = controlled
                .iter()
                .map(|e| sa_net::EntityMove {
                    handle: e.handle,
                    epoch: e.epoch,
                    position: e.position,
                    heading: e.heading,
                    velocity: e.velocity,
                })
                .collect();
            session.set_entity_moves(&moves);
        }
        self.controlled = controlled.into_iter().map(|e| (e.handle, e)).collect();
        self.entity_prompt = self
            .player
            .as_ref()
            .filter(|_| self.walking && !self.driving && !self.dead)
            .and_then(|p| self.scripts.interaction(world_position(p.feet.to_array())));
        for output in self.scripts.take_outputs() {
            match output {
                Output::ServerEvent { name, payload } => {
                    if let Some(session) = &self.network_session {
                        if session.trigger(None, &name, &payload).is_err() {
                            self.chat.log(format!("Script event {name} dropped"));
                        }
                    }
                }
                Output::LeaveVehicle if self.driving || self.passenger.is_some() => {
                    self.toggle_car()
                }
                Output::LeaveVehicle => {}
                Output::VehicleHealth(health) => {
                    if let Some((car, _)) = self.car.as_mut().filter(|_| self.driving) {
                        if health >= 1000.0 {
                            car.damage = Default::default();
                        }
                        car.damage.health = health;
                    }
                }
                Output::Teleport(position) => self.pending_coords = Some(position),
                Output::Cursor(at) => self.web.cursor_to = Some(at),
                Output::Waypoint(at) => self.menu.waypoint = at,
                Output::Heading(heading) => self.face(heading),
                Output::Console(line) => {
                    // Each script error once, for who runs the server.
                    if line.starts_with("SCRIPT ERROR")
                        && self.script_errors.len() < 200
                        && self.script_errors.insert(line.clone())
                    {
                        crate::runtime_log::line(&line);
                    }
                    self.chat.log(line);
                }
                Output::Chat { name, payload } => {
                    let args = serde_json::from_str::<Vec<_>>(&payload).unwrap_or_default();
                    self.chat.handle_event(&name, &args);
                }
                Output::Web(order) => self.web.order(order),
            }
        }
        // Menus and dialogs need the mouse; give it back to the game after.
        self.update_web_ui();
        let wants = self.scripts_want_cursor();
        if wants && self.captured {
            self.capture(false);
            if !self.scripts.web_focus().keep_input {
                self.keys.clear();
            }
            self.script_cursor = true;
        } else if !wants {
            self.web.cursor_to = None;
            self.release_script_cursor();
        }
        if let Some([x, y]) = self.web.cursor_to.take_if(|_| wants) {
            let (wide, high) = (self.size.width as f32, self.size.height as f32);
            let place = winit::dpi::PhysicalPosition::new(x * wide, y * high);
            let _ = self.window.set_cursor_position(place);
        }
    }
    /// A script's menu or web page needs the mouse.
    pub(super) fn scripts_want_cursor(&self) -> bool {
        self.scripts.ui().wants_cursor() || self.web.wants_cursor(&self.scripts.web_focus())
    }
    /// The server's entities as scripts may read them.
    fn entity_views(&self) -> Vec<EntityView> {
        let net = &self.server_entities.net;
        self.server_entities
            .entities
            .values()
            .map(|e| {
                let more = net.get(&e.handle).map(|(n, _)| n);
                EntityView {
                    handle: e.handle,
                    kind: e.kind.type_id(),
                    model: match &e.model {
                        ModelRef::Hash(hash) => *hash,
                        ModelRef::Name(name) => sa_lua::cfxlua::joaat(name).into(),
                    },
                    position: e.position,
                    heading: e.heading,
                    velocity: more.map_or([0.0; 3], |n| n.velocity),
                    owner: more.map_or(0, |n| n.owner),
                    epoch: more.map_or(0, |n| n.epoch),
                }
            })
            .collect()
    }
    /// E at an entity the server lets players use. True when there was one;
    /// the server decides what comes of it.
    pub(super) fn interact_entity(&mut self) -> bool {
        let (Some((handle, _)), None) = (&self.entity_prompt, self.menu.page) else {
            return false;
        };
        if let Some(session) = &self.network_session {
            let _ = session.trigger(None, INTERACT, &format!("[{handle}]"));
        }
        true
    }
    /// Script blips and the GPS line, for radar and map. A script's route
    /// blip wins over the player's own waypoint, which clears on arrival.
    pub(super) fn update_map_overlay(&mut self, coordinates: [f32; 3]) {
        let at = [coordinates[0], coordinates[1]];
        if self
            .menu
            .waypoint
            .is_some_and(|w| (w[0] - at[0]).hypot(w[1] - at[1]) < 25.0)
        {
            self.menu.waypoint = None;
        }
        let blips = self.scripts.blips();
        let route = blips.iter().rev().find(|blip| blip.route);
        let (target, color) = match route {
            Some(blip) => (
                Some([blip.position[0], blip.position[1]]),
                blip_color(blip.colour),
            ),
            None => (self.menu.waypoint, WAYPOINT),
        };
        if self.world_roads.set_streets(self.scripts.streets()) {
            self.gps = Default::default();
        }
        let roads = self.roads.as_ref().or(self.world_roads.graph());
        self.gps.update(roads, at, target);
        let overlay = &mut self.menu.overlay;
        overlay.route = self.gps.line(at);
        overlay.route_color = color;
        overlay.blips = blips
            .iter()
            .map(|blip| MapBlip {
                position: [blip.position[0], blip.position[1]],
                color: blip_color(blip.colour),
                label: blip.label.clone(),
                route: blip.route,
                short_range: blip.short_range,
                radius: blip.radius,
            })
            .collect();
    }
    /// The keys scripts may see: what is held while the player plays, never
    /// what is typed in the chat or a menu.
    fn script_keys(&mut self) -> Vec<&'static str> {
        let playing = self.captured || self.scripts.web_focus().keep_input;
        if !playing || self.menu.page.is_some() || self.chat.active() {
            self.held.clear();
            self.wheel = Wheel::default();
        }
        let wheel = self.wheel.key();
        let mouse = [
            (self.fire_held, "MOUSE_LEFT"),
            (self.aim_held, "MOUSE_RIGHT"),
        ];
        let mouse = mouse.into_iter().filter(|(down, _)| playing && *down);
        let keys = self.held.iter().filter_map(|c| control_name(*c));
        keys.chain(mouse.map(|(_, name)| name))
            .chain(wheel)
            .collect()
    }
    pub(super) fn release_script_cursor(&mut self) {
        if std::mem::take(&mut self.script_cursor)
            && self.menu.page.is_none()
            && !self.chat.active()
        {
            self.capture(true);
        }
    }
}

/// The mouse wheel as a key to scripts: each step is down for a frame and up
/// for the next.
#[derive(Default)]
pub(super) struct Wheel {
    steps: f32,
    down: bool,
}

impl Wheel {
    pub(super) fn turn(&mut self, lines: f32) {
        self.steps = (self.steps + lines).clamp(-5.0, 5.0);
    }
    fn key(&mut self) -> Option<&'static str> {
        self.down = !self.down && self.steps.abs() >= 1.0;
        if !self.down {
            return None;
        }
        let up = self.steps > 0.0;
        self.steps -= self.steps.signum();
        Some(if up {
            "MOUSEWHEEL_UP"
        } else {
            "MOUSEWHEEL_DOWN"
        })
    }
}

/// Keys that move the player or their car.
pub(super) fn moves(code: KeyCode) -> bool {
    use KeyCode::*;
    matches!(
        code,
        KeyW | KeyA
            | KeyS
            | KeyD
            | Space
            | ShiftLeft
            | ControlLeft
            | AltLeft
            | ArrowUp
            | ArrowDown
            | ArrowLeft
            | ArrowRight
    )
}
/// FiveM key names for IsControlPressed: also keys the game uses itself.
pub(super) fn control_name(code: KeyCode) -> Option<&'static str> {
    Some(match code {
        KeyCode::KeyA => "A",
        KeyCode::KeyD => "D",
        KeyCode::KeyE => "E",
        KeyCode::KeyF => "F",
        KeyCode::KeyG => "G",
        KeyCode::KeyI => "I",
        KeyCode::KeyM => "M",
        KeyCode::KeyP => "P",
        KeyCode::KeyQ => "Q",
        KeyCode::KeyR => "R",
        KeyCode::KeyS => "S",
        KeyCode::KeyV => "V",
        KeyCode::KeyW => "W",
        KeyCode::KeyX => "X",
        KeyCode::Digit1 => "1",
        KeyCode::Digit2 => "2",
        KeyCode::Digit3 => "3",
        KeyCode::Digit4 => "4",
        KeyCode::Digit5 => "5",
        KeyCode::Digit6 => "6",
        KeyCode::Digit7 => "7",
        KeyCode::Digit8 => "8",
        KeyCode::Digit9 => "9",
        KeyCode::F3 => "F3",
        KeyCode::F4 => "F4",
        KeyCode::F5 => "F5",
        KeyCode::F6 => "F6",
        KeyCode::F7 => "F7",
        KeyCode::F9 => "F9",
        KeyCode::F10 => "F10",
        KeyCode::AltLeft => "LMENU",
        KeyCode::ShiftLeft => "LSHIFT",
        KeyCode::ControlLeft => "LCONTROL",
        KeyCode::Space => "SPACE",
        KeyCode::Enter | KeyCode::NumpadEnter => "RETURN",
        KeyCode::Backspace => "BACK",
        KeyCode::ArrowUp => "UP",
        KeyCode::ArrowDown => "DOWN",
        KeyCode::ArrowLeft => "LEFT",
        KeyCode::ArrowRight => "RIGHT",
        _ => return key_name(code),
    })
}
/// The rest: keys the game does not use itself.
fn key_name(code: KeyCode) -> Option<&'static str> {
    Some(match code {
        KeyCode::F1 => "F1",
        KeyCode::F2 => "F2",
        KeyCode::F11 => "F11",
        KeyCode::F12 => "F12",
        KeyCode::KeyB => "B",
        KeyCode::KeyC => "C",
        KeyCode::KeyH => "H",
        KeyCode::KeyJ => "J",
        KeyCode::KeyK => "K",
        KeyCode::KeyL => "L",
        KeyCode::KeyN => "N",
        KeyCode::KeyO => "O",
        KeyCode::KeyU => "U",
        KeyCode::KeyY => "Y",
        KeyCode::KeyZ => "Z",
        KeyCode::Digit0 => "0",
        KeyCode::Tab => "TAB",
        KeyCode::CapsLock => "CAPITAL",
        KeyCode::AltRight => "RMENU",
        KeyCode::ShiftRight => "RSHIFT",
        KeyCode::ControlRight => "RCONTROL",
        KeyCode::Backquote => "GRAVE",
        KeyCode::Minus => "MINUS",
        KeyCode::Equal => "EQUALS",
        KeyCode::Comma => "COMMA",
        KeyCode::Period => "PERIOD",
        KeyCode::Numpad0 => "NUMPAD0",
        KeyCode::Numpad1 => "NUMPAD1",
        KeyCode::Numpad2 => "NUMPAD2",
        KeyCode::Numpad3 => "NUMPAD3",
        KeyCode::Numpad4 => "NUMPAD4",
        KeyCode::Numpad5 => "NUMPAD5",
        KeyCode::Numpad6 => "NUMPAD6",
        KeyCode::Numpad7 => "NUMPAD7",
        KeyCode::Numpad8 => "NUMPAD8",
        KeyCode::Numpad9 => "NUMPAD9",
        KeyCode::Home => "HOME",
        KeyCode::End => "END",
        KeyCode::Insert => "INSERT",
        KeyCode::Delete => "DELETE",
        KeyCode::PageUp => "PAGEUP",
        KeyCode::PageDown => "PAGEDOWN",
        _ => return None,
    })
}

#[cfg(test)]
mod tests {
    use super::Wheel;

    #[test]
    fn each_step_of_the_wheel_is_a_press_of_its_own() {
        let mut wheel = Wheel::default();
        wheel.turn(-2.0);
        let seen: Vec<_> = (0..5).map(|_| wheel.key().is_some()).collect();
        assert_eq!(seen, [true, false, true, false, false]);
        wheel.turn(1.0);
        assert_eq!(wheel.key(), Some("MOUSEWHEEL_UP"));
    }
}
