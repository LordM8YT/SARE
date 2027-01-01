//! Render the actual in-game menus without a GTA installation.
//! Usage: interface-preview <page> <width> <height> <output.png> [background.png]
//! Pages: see `PAGES`. The background stands in for the game world.
//! Use an isolated SARE_CONFIG_DIR; all gameplay data here is a preview fixture.
use eframe::egui;
use std::path::PathBuf;
#[allow(dead_code)]
#[path = "../../../ui/theme.rs"]
mod ui_theme;
mod settings {
    pub use sa_client::settings::*;
}
#[allow(dead_code)]
#[path = "../../runtime/src/streaming/locations.rs"]
mod streaming;
// The preview exercises drawing, not every gameplay action exposed by Menu.
#[allow(dead_code)]
#[path = "../../runtime/src/chat.rs"]
mod chat;
#[allow(dead_code)]
#[path = "../../runtime/src/menu.rs"]
mod menu;
#[allow(dead_code)]
#[path = "../../runtime/src/script_ui.rs"]
mod script_ui;

/// `hud` is the plain game view, `drive` the same in a car on a server.
/// `chat`, `script-hud`, `script-menu` and `script-dialog` add what server
/// scripts show.
const PAGES: [&str; 18] = [
    "main",
    "pause",
    "hud",
    "drive",
    "map",
    "settings",
    "controls",
    "connecting",
    "cars",
    "player",
    "wardrobe",
    "interiors",
    "mods",
    "commands",
    "chat",
    "script-hud",
    "script-menu",
    "script-dialog",
];

fn load_background(path: &str) -> anyhow::Result<egui::ColorImage> {
    let mut decoder = png::Decoder::new(std::io::BufReader::new(std::fs::File::open(path)?));
    decoder.set_transformations(png::Transformations::normalize_to_color8());
    let mut reader = decoder.read_info()?;
    let mut bytes = vec![
        0;
        reader
            .output_buffer_size()
            .ok_or_else(|| anyhow::anyhow!("Background is too large"))?
    ];
    let info = reader.next_frame(&mut bytes)?;
    let size = [info.width as usize, info.height as usize];
    let bytes = &bytes[..info.buffer_size()];
    match info.color_type {
        png::ColorType::Rgb => Ok(egui::ColorImage::from_rgb(size, bytes)),
        png::ColorType::Rgba => Ok(egui::ColorImage::from_rgba_unmultiplied(size, bytes)),
        other => anyhow::bail!("Unsupported background colour type {other:?}"),
    }
}

struct Preview {
    menu: menu::Menu,
    background: Option<egui::TextureHandle>,
    driving: bool,
    chat: chat::Chat,
    scripts: sa_lua::client::Host,
    output: PathBuf,
    frames: usize,
    requested: bool,
}
impl eframe::App for Preview {
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        let ctx = ui.ctx().clone();
        let screenshot = ctx.input(|input| {
            input.events.iter().find_map(|event| {
                if let egui::Event::Screenshot { image, .. } = event {
                    Some(image.clone())
                } else {
                    None
                }
            })
        });
        if let Some(image) = screenshot {
            let result = (|| -> anyhow::Result<()> {
                let file = std::fs::OpenOptions::new()
                    .write(true)
                    .create_new(true)
                    .open(&self.output)?;
                let mut encoder =
                    png::Encoder::new(file, image.size[0] as u32, image.size[1] as u32);
                encoder.set_color(png::ColorType::Rgba);
                encoder.set_depth(png::BitDepth::Eight);
                encoder.write_header()?.write_image_data(
                    &image
                        .pixels
                        .iter()
                        .flat_map(|p| p.to_array())
                        .collect::<Vec<_>>(),
                )?;
                Ok(())
            })();
            if let Err(error) = result {
                eprintln!("Preview failed: {error:#}");
            }
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            return;
        }
        if let Some(background) = &self.background {
            ui.painter().image(
                background.id(),
                ctx.content_rect(),
                egui::Rect::from_min_max(egui::Pos2::ZERO, egui::pos2(1.0, 1.0)),
                egui::Color32::WHITE,
            );
        } else {
            ui_theme::horizon(ui.painter(), ctx.content_rect());
        }
        let _ = self.menu.draw(
            &ctx,
            [2500.0, -1670.0, 13.0],
            false,
            self.driving.then_some(19.4),
            60.0,
            0.0,
            &[],
        );
        let scale = (ctx.content_rect().height() / 900.0).clamp(0.8, 1.5);
        let _ = script_ui::draw(&ctx, &self.scripts, scale);
        self.chat.draw(&ctx, scale);
        self.frames += 1;
        if self.frames >= 10 && !self.requested {
            self.requested = true;
            ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(Default::default()));
        }
        ctx.request_repaint();
    }
}
fn sample_chat(scenario: &str) -> chat::Chat {
    let mut chat = chat::Chat::default();
    if !matches!(scenario, "chat" | "script-hud") {
        return chat;
    }
    let blue = egui::Color32::from_rgb(110, 170, 255);
    chat.add_message("Alex", "Anyone at the harbour?", blue);
    chat.add_message(
        "Kim",
        "On my way with the van, I only have to drop off this delivery at the hotel first",
        egui::Color32::from_rgb(240, 145, 60),
    );
    chat.add_message("", "Server restarts in 10 minutes.", egui::Color32::WHITE);
    if scenario == "chat" {
        chat.handle_event(
            "chat:addSuggestions",
            &[serde_json::json!([
                {"name": "/me", "help": "Describe what you do"},
                {"name": "/respawn", "help": "Start again at the hospital"},
                {"name": "/report", "help": "Tell the moderators about a player"},
            ])],
        );
        chat.open_chat();
    }
    chat
}
fn sample_scripts(scenario: &str) -> sa_lua::client::Host {
    use sa_lua::ui::{Owner, Progress, Ui};
    use serde_json::{json, Value};
    let host = sa_lua::client::Host::new();
    let owner = || Owner::Resource("preview".into());
    let mut ui = host.ui_mut();
    match scenario {
        "script-hud" => {
            for (kind, title, description) in [
                ("success", "Paid", "You received 450 kr for the delivery."),
                ("inform", "", "The bank opens at 08:00."),
                ("warning", "Low fuel", "Find a petrol station soon."),
                ("error", "Locked", "You need a key for this door."),
            ] {
                let note = json!({"type": kind, "title": title, "description": description, "duration": 30_000});
                // Already on screen for a while, past the slide-in.
                ui.notify(&note, -8_000);
            }
            let text = "[E] Open the bank\n[H] Ask for directions";
            ui.set_text(owner(), Some(text.into()));
            ui.progress = Some(Progress {
                label: "Loading the van".into(),
                started_ms: -4_000,
                duration_ms: 10_000,
                owner: owner(),
                token: 1,
            });
        }
        "script-menu" => {
            let menu = json!({"id": "garage", "title": "Garage", "options": [
                {"title": "Family car", "description": "Parked, full tank"},
                {"title": "Pickup", "description": "Parked, needs repair at the workshop before it can drive far"},
                {"title": "Van", "description": "Out on a job", "disabled": true},
                {"title": "Sell a car"},
            ]});
            ui.context = Ui::parse_context(&menu, owner());
        }
        "script-dialog" => {
            let rows = json!([
                {"type": "input", "label": "Name on the account", "required": true, "default": "Alex"},
                {"type": "number", "label": "Amount", "default": 250},
                {"type": "select", "label": "Account", "default": "savings",
                 "options": [{"value": "savings", "label": "Savings"}]},
                {"type": "checkbox", "label": "Send a receipt", "default": true},
            ]);
            ui.dialog = Ui::parse_dialog(&Value::from("Transfer money"), &rows, owner(), 1);
        }
        _ => {}
    }
    drop(ui);
    host
}
fn main() -> anyhow::Result<()> {
    let args: Vec<_> = std::env::args().collect();
    anyhow::ensure!(
        (5..=6).contains(&args.len()),
        "Usage: interface-preview <page> <width> <height> <output.png> [background.png]"
    );
    anyhow::ensure!(
        std::env::var_os("SARE_CONFIG_DIR").is_some(),
        "Set an isolated SARE_CONFIG_DIR"
    );
    let scenario = args[1].clone();
    anyhow::ensure!(
        PAGES.contains(&scenario.as_str()),
        "Unknown preview page, use one of {PAGES:?}"
    );
    let width: f32 = args[2].parse()?;
    let height: f32 = args[3].parse()?;
    anyhow::ensure!(
        (640.0..=4000.0).contains(&width) && (480.0..=2200.0).contains(&height),
        "Unsupported preview size"
    );
    let output = PathBuf::from(&args[4]);
    anyhow::ensure!(!output.exists(), "Preview output already exists");
    let background = args.get(5).map(|path| load_background(path)).transpose()?;
    eframe::run_native(
        "SARE interface preview",
        eframe::NativeOptions {
            viewport: egui::ViewportBuilder::default().with_inner_size([width, height]),
            ..Default::default()
        },
        Box::new(move |cc| {
            let mut menu = menu::Menu::new(&cc.egui_ctx, vec!["Example resource".into()]);
            menu.settings = settings::Settings::default();
            menu.settings.show_hud = true;
            menu.settings.show_minimap = true;
            menu.settings.show_speedometer = true;
            menu.zone = Some("Fjordvik".into());
            menu.pack_travel = Some(scenario != "drive");
            menu.clock = (19, 24);
            menu.has_played = scenario != "main";
            menu.page = match scenario.as_str() {
                "pause" => Some(menu::Page::Pause),
                "hud" | "drive" | "chat" | "script-hud" | "script-menu" | "script-dialog" => None,
                "map" => Some(menu::Page::Map),
                "settings" => Some(menu::Page::Settings),
                "controls" => Some(menu::Page::Controls),
                "connecting" => Some(menu::Page::Connecting),
                "cars" => Some(menu::Page::Cars),
                "player" => Some(menu::Page::Peds),
                "wardrobe" => Some(menu::Page::Wardrobe),
                "interiors" => Some(menu::Page::Interiors),
                "mods" => Some(menu::Page::Mods),
                "commands" => Some(menu::Page::Commands),
                _ => Some(menu::Page::Main),
            };
            menu.cars = ["Family car", "Pickup", "Taxi", "Police car", "Van"]
                .map(String::from)
                .to_vec();
            menu.peds = ["Alex", "Paramedic", "Mechanic"].map(String::from).to_vec();
            menu.clothes = vec![("Jacket".into(), true), ("Cap".into(), false)];
            menu.graphics_device = "Preview graphics card".into();
            menu.graphics_resolution = format!("{width} x {height}");
            menu.overlay.blips = vec![menu::MapBlip {
                position: [2560.0, -1620.0],
                color: menu::blip_color(3),
                label: Some("Police station".into()),
                route: false,
                short_range: false,
                radius: 0.0,
            }];
            if scenario == "drive" {
                menu.network_active = true;
                menu.network_players = vec!["Player".into(), "Preview guest".into()];
                menu.network_status = "Preview session".into();
                menu.health_hud = Some((80.0, 100.0, false));
                menu.wanted = (2, false);
                menu.weapon_hud = Some(("Micro SMG".into(), 32, 180, false, false));
            }
            let background = background.map(|image| {
                cc.egui_ctx
                    .load_texture("background", image, egui::TextureOptions::LINEAR)
            });
            Ok(Box::new(Preview {
                menu,
                background,
                driving: scenario == "drive",
                chat: sample_chat(&scenario),
                scripts: sample_scripts(&scenario),
                output,
                frames: 0,
                requested: false,
            }))
        }),
    )
    .map_err(|error| anyhow::anyhow!("{error}"))?;
    Ok(())
}
