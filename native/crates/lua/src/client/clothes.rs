//! What peds wear ([`Appearance`]). `clothes.lua` builds FiveM's natives on
//! the functions here. The player's own clothes go to the server, which tells
//! everyone; those of peds that a script made stay in this game.
use super::{Host, Output, Shared, SharedRef};
use mlua::{Lua, Table};
use sa_net::appearance::{Appearance, Closet, Wear, HAIR_DYES, MAX_STYLE, WEAR_EVENT};
use std::collections::BTreeMap;

/// How long the server may take to tell what this game told it.
const ECHO_MS: i64 = 3000;

#[derive(Default)]
pub(super) struct Clothes {
    /// Everybody's looks, by player.
    looks: BTreeMap<u32, Appearance>,
    /// A script here dressed the player since the last frame.
    changed: bool,
    /// What the server was told, and when.
    told: Vec<(Appearance, i64)>,
    closet: Closet,
}
impl Shared {
    /// 0 is the player.
    fn look(&self, ped: i64) -> Option<Appearance> {
        if ped < 0 {
            return self.locals.look(ped);
        }
        let player = if ped == 0 {
            self.view.local_id
        } else {
            u32::try_from(ped).ok()?
        };
        let look = self.clothes.looks.get(&player).copied();
        look.or((ped == 0).then(Appearance::default))
    }
    fn change_look(&mut self, ped: i64, change: impl FnOnce(&mut Appearance)) {
        let Some(mut look) = self.look(ped) else {
            return;
        };
        let before = look;
        change(&mut look);
        if ped < 0 {
            self.locals.set_look(ped, look);
        } else if ped == 0 && look != before {
            self.clothes.looks.insert(self.view.local_id, look);
            self.clothes.changed = true;
        }
    }
    /// Let the server, and through it everyone, know what a script put on.
    pub(super) fn tell_clothes(&mut self) {
        if !std::mem::take(&mut self.clothes.changed) {
            return;
        }
        let Some(look) = self.look(0) else {
            return;
        };
        let now = self.now_ms;
        self.clothes.told.retain(|(_, at)| now - at < ECHO_MS);
        self.clothes.told.push((look, now));
        self.outputs.push(Output::ServerEvent {
            name: WEAR_EVENT.into(),
            payload: serde_json::json!([look.to_json()]).to_string(),
        });
    }
}
impl Host {
    /// What the characters of this world can put on.
    pub fn set_closet(&mut self, closet: Closet) {
        self.shared.borrow_mut().clothes.closet = closet;
    }
    /// The server says how a player looks.
    pub fn looks(&mut self, player: u32, look: Option<Appearance>) {
        let state = &mut *self.shared.borrow_mut();
        let (own, now) = (state.view.local_id, state.now_ms);
        let clothes = &mut state.clothes;
        let Some(look) = look else {
            clothes.looks.remove(&player);
            return;
        };
        // The answer to what a script here put on may come after it has
        // changed its mind.
        let echo = |(told, at): &(Appearance, i64)| *told == look && now - at < ECHO_MS;
        if player != own || !clothes.told.iter().any(echo) {
            clothes.looks.insert(player, look);
        }
    }
}

pub(super) fn natives(lua: &Lua, native: &Table, shared: &SharedRef) -> mlua::Result<()> {
    macro_rules! native {
        ($name:expr, |$state:ident, $args:tt : $ty:ty| $body:expr) => {{
            let shared = shared.clone();
            native.set(
                $name,
                lua.create_function(move |_, $args: $ty| {
                    let $state = &mut *shared.borrow_mut();
                    Ok($body)
                })?,
            )?;
        }};
    }
    type Rgb = Option<[u8; 3]>;
    // Drawable and texture; -1 is nothing there.
    native!("worn", |state, (ped, prop, place): (i64, bool, usize)| {
        let look = state.look(ped).unwrap_or_default();
        let wear = if prop {
            look.props.get(place).copied().flatten()
        } else {
            look.components.get(place).copied()
        };
        wear.map_or((-1, 0), |w| (i64::from(w.drawable), i64::from(w.texture)))
    });
    type Put = (i64, bool, usize, i64, i64);
    native!(
        "wear",
        |state, (ped, prop, place, drawable, texture): Put| {
            let wear = (drawable >= 0).then(|| Wear {
                drawable: drawable.min(MAX_STYLE.into()) as u16,
                texture: texture.clamp(0, 255) as u8,
            });
            state.change_look(ped, |look| look.wear(prop, place, wear));
        }
    );
    // How many drawables there are to put on, or textures of one of them.
    native!("closet", |state,
                       (ped, prop, place, drawable): (
        i64,
        bool,
        u8,
        Option<usize>
    )| {
        let body = state.look(ped).unwrap_or_default().body;
        let styles = state.clothes.closet.get(&(body, prop, place));
        match drawable {
            Some(drawable) => styles.and_then(|s| s.get(drawable)).copied().unwrap_or(0) as usize,
            None => styles.map_or(0, Vec::len),
        }
    });
    native!("hair_color", |state, (ped, number): (i64, i64)| {
        let color = HAIR_DYES[number.rem_euclid(HAIR_DYES.len() as i64) as usize];
        state.change_look(ped, |look| look.hair_color = Some(color));
    });
    native!("hair_colors", |state, ped: i64| {
        let color: Rgb = state.look(ped).and_then(|look| look.hair_color);
        let number = HAIR_DYES.iter().position(|c| Some(*c) == color);
        (HAIR_DYES.to_vec(), number.unwrap_or(0))
    });
    native!("become", |state, (ped, model): (i64, i64)| {
        state.change_look(ped, |look| *look = Appearance::of_model(model));
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use crate::client::{tests::*, Host};
    use sa_net::appearance::{parse_event, Appearance, Wear};

    #[test]
    fn clothes_reach_the_server_once_and_can_be_asked_for() {
        let mut host = Host::new();
        host.set_closet([((0, false, 11), vec![1, 17])].into());
        let script = "local ped = PlayerPedId()
             RegisterCommand('dress', function()
               SetPedComponentVariation(ped, 11, 1, 4, 2)
               SetPedPropIndex(ped, 0, 3, 0, true)
               SetPedHairColor(ped, 2, 0)
               assert(GetPedDrawableVariation(ped, 11) == 1 and GetPedTextureVariation(ped, 11) == 4)
               assert(GetPedPropIndex(ped, 0) == 3 and GetPedPropIndex(ped, 1) == -1)
               assert(GetNumberOfPedDrawableVariations(ped, 11) == 2)
               assert(GetNumberOfPedTextureVariations(ped, 11, 1) == 17)
               assert(GetPedHairColor(ped) == 2)
               print('dressed')
             end)
             RegisterCommand('bare', function() ClearPedProp(ped, 0) end)
             RegisterCommand('woman', function() SetPlayerModel(PlayerId(), `mp_f_freemode_01`) end)
             Tom = CreatePed(4, `s_m_y_cop_01`, 0.0, 0.0, 0.0, 0.0, false, true)
             SetPedComponentVariation(Tom, 9, 1, 0, 0)";
        start(&mut host, 1, "clothes", &[("client.lua", script)]);
        let frame = |host: &mut Host| {
            host.tick(view());
            let told = format!("{:?}", host.take_outputs());
            assert!(told.matches("__sare:wear").count() < 2, "{told}");
            told
        };
        assert!(!frame(&mut host).contains("__sare:wear"));
        let cop = &host.wishes().actors[0].look;
        assert_eq!((cop.outfit, cop.components[9].drawable), (0, 1));
        host.command("dress");
        let told = frame(&mut host);
        assert!(
            told.contains("dressed") && told.contains("__sare:wear"),
            "{told}"
        );
        assert!(!frame(&mut host).contains("__sare:wear"), "said once");
        host.command("bare");
        frame(&mut host);
        let own = host.shared.borrow().look(0).unwrap();
        let jacket = Wear {
            drawable: 1,
            texture: 4,
        };
        assert_eq!((own.components[11], own.props[0]), (jacket, None));
        // The echo of what it wore before does not bring the hat back.
        let mut hat = own;
        hat.props[0] = Some(Wear {
            drawable: 3,
            texture: 0,
        });
        let id = host.shared.borrow().view.local_id;
        host.looks(id, Some(hat));
        assert_eq!(host.shared.borrow().look(0), Some(own));
        // What a server script says goes.
        let event = format!(r#"[{{"{id}":{{"body":1,"outfit":2}}}}]"#);
        host.looks(id, parse_event(&event)[0].1);
        assert_eq!(host.shared.borrow().look(0).unwrap().outfit, 2);
        host.command("woman");
        let woman = Appearance {
            body: 1,
            ..Default::default()
        };
        assert_eq!(host.shared.borrow().look(0), Some(woman));
    }
}
