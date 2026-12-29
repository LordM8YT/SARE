//! Voice chat as scripts see it: FiveM's Mumble natives. Scripts choose who
//! hears the player, how far the voice carries and how loud others are; the
//! game does the talking. `voice.lua` builds the natives on the functions
//! here.
use super::{Shared, SharedRef};
use mlua::{Lua, Table};
use std::collections::{BTreeMap, BTreeSet, HashMap};

/// Lists of listeners a script may keep, as in Mumble.
const MAX_SLOTS: i64 = 30;
/// Players or channels in one list, and players with a volume of their own.
const MAX_LISTED: usize = 256;

/// What scripts read about voice chat.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct VoiceView {
    /// How far voices carry on this server; 0 = no voice chat.
    pub range: f32,
    /// This player is talking.
    pub talking: bool,
    /// The others who are, by server id.
    pub others: Vec<u32>,
    /// The channel each player is in, by server id.
    pub channels: HashMap<u32, u32>,
}
/// What scripts want of voice chat. By itself, everybody near hears it.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct VoiceWish {
    /// Only these channels and players hear the player.
    pub listeners: Option<(BTreeSet<u32>, BTreeSet<u32>)>,
    pub channel: u32,
    /// Metres; `None` = as far as the server says.
    pub range: Option<f32>,
    /// Players who are this loud wherever they are.
    pub volumes: BTreeMap<u32, f32>,
    /// Players who sound like a radio.
    pub radio: BTreeSet<u32>,
    /// A script holds the key to talk.
    pub pressed: bool,
    pub silent: bool,
}
#[derive(Default)]
pub(super) struct Voice {
    /// The last script that chose something. It all goes when it stops.
    owner: String,
    wish: VoiceWish,
    slots: BTreeMap<i64, (BTreeSet<u32>, BTreeSet<u32>)>,
    /// The list in use; 0 = everybody near.
    slot: i64,
    /// Resources that know voice chat is there.
    pub(super) told: BTreeSet<String>,
}
impl Voice {
    pub(super) fn next_frame(&mut self) {
        self.wish.pressed = false;
    }
    pub(super) fn forget(&mut self, resource: &str) {
        self.told.remove(resource);
        if self.owner == resource {
            let told = std::mem::take(&mut self.told);
            *self = Self {
                told,
                ..Self::default()
            };
        }
    }
    pub(super) fn wish(&self) -> VoiceWish {
        VoiceWish {
            listeners: (self.slot != 0)
                .then(|| self.slots.get(&self.slot).cloned().unwrap_or_default()),
            ..self.wish.clone()
        }
    }
    fn change(&mut self, resource: &str) -> &mut VoiceWish {
        if self.owner != resource {
            self.owner = resource.into();
        }
        &mut self.wish
    }
    fn list(&mut self, resource: &str, slot: i64) -> Option<&mut (BTreeSet<u32>, BTreeSet<u32>)> {
        self.change(resource);
        let fits = (1..=MAX_SLOTS).contains(&slot);
        fits.then(|| self.slots.entry(slot).or_default())
    }
}
fn add(list: &mut BTreeSet<u32>, value: u32) {
    if list.len() < MAX_LISTED {
        list.insert(value);
    }
}

pub(super) fn natives(
    lua: &Lua,
    native: &Table,
    shared: &SharedRef,
    resource: &str,
) -> mlua::Result<()> {
    macro_rules! native {
        ($name:expr, |$state:ident, $by:ident, $args:tt : $ty:ty| $body:expr) => {{
            let shared = shared.clone();
            let owner = resource.to_string();
            native.set(
                $name,
                lua.create_function(move |_, $args: $ty| {
                    let $state: &mut Shared = &mut shared.borrow_mut();
                    let $by = owner.as_str();
                    Ok($body)
                })?,
            )?;
        }};
    }
    native!("voice_on", |state, _by, (): ()| state.view.voice.range
        > 0.0);
    native!("voice_range", |state, _by, (): ()| {
        let chosen = state.voice.wish.range;
        chosen.unwrap_or(state.view.voice.range)
    });
    native!("set_voice_range", |state, by, metres: f32| {
        let metres = (metres.is_finite() && metres > 0.0).then_some(metres);
        state.voice.change(by).range = metres
    });
    native!("voice_talking", |state, _by, id: u32| {
        let view = &state.view;
        if id == view.local_id {
            view.voice.talking
        } else {
            view.voice.others.contains(&id)
        }
    });
    native!("voice_channel", |state, _by, id: u32| {
        // One's own is true at once: scripts wait for it.
        if id == state.view.local_id {
            return Ok(i64::from(state.voice.wish.channel));
        }
        let channel = state.view.voice.channels.get(&id);
        channel.map_or(-1, |c| i64::from(*c))
    });
    native!("set_voice_channel", |state, by, channel: u32| {
        state.voice.change(by).channel = channel
    });
    native!("voice_slot", |state, by, slot: i64| {
        state.voice.change(by);
        state.voice.slot = slot.clamp(0, MAX_SLOTS);
    });
    native!("voice_add", |state,
                          by,
                          (slot, channel, player): (
        i64,
        Option<u32>,
        Option<u32>
    )| {
        if let Some((channels, players)) = state.voice.list(by, slot) {
            channel.into_iter().for_each(|c| add(channels, c));
            player.into_iter().for_each(|p| add(players, p));
        }
    });
    native!("voice_drop", |state,
                           by,
                           (slot, channel, player): (
        i64,
        Option<u32>,
        Option<u32>
    )| {
        if let Some((channels, players)) = state.voice.list(by, slot) {
            channels.retain(|c| Some(*c) != channel);
            players.retain(|p| Some(*p) != player);
        }
    });
    native!("voice_clear", |state,
                            by,
                            (slot, channels, players): (
        i64,
        bool,
        bool
    )| {
        if let Some((all_channels, all_players)) = state.voice.list(by, slot) {
            if channels {
                all_channels.clear();
            }
            if players {
                all_players.clear();
            }
        }
    });
    native!("voice_volume", |state,
                             by,
                             (player, volume): (u32, f32)| {
        let volumes = &mut state.voice.change(by).volumes;
        if !volume.is_finite() || volume < 0.0 {
            volumes.remove(&player);
        } else if volumes.len() < MAX_LISTED {
            volumes.insert(player, volume.min(2.0));
        }
    });
    native!("voice_radio", |state,
                            by,
                            (player, radio): (u32, bool)| {
        let list = &mut state.voice.change(by).radio;
        if radio {
            add(list, player);
        } else {
            list.remove(&player);
        }
    });
    native!("voice_press", |state, _by, (): ()| state
        .voice
        .wish
        .pressed = true);
    native!("voice_silent", |state, by, silent: bool| {
        state.voice.change(by).silent = silent
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::super::tests::{start, view};
    use super::super::{Host, Output, View};
    use super::*;

    fn said(host: &mut Host) -> Vec<String> {
        let line = |o| match o {
            Output::Console(line) => Some(line),
            _ => None,
        };
        host.take_outputs().into_iter().filter_map(line).collect()
    }
    fn with_voice() -> View {
        View {
            voice: VoiceView {
                range: 15.0,
                talking: true,
                others: vec![],
                channels: HashMap::from([(7, 70)]),
            },
            ..view()
        }
    }

    #[test]
    fn scripts_choose_who_hears_the_player_as_with_mumble() {
        let mut host = Host::new();
        host.tick(view());
        let script = "
            print('before', MumbleIsConnected(), GetGameName())
            AddEventHandler('mumbleConnected', function(address, again)
              print('connected', type(address), again, MumbleIsConnected(), MumbleGetTalkerProximity())
              MumbleSetTalkerProximity(7.0)
              MumbleClearVoiceTarget(1)
              MumbleSetVoiceTarget(1)
              MumbleSetVoiceChannel(nil)
              MumbleSetVoiceChannel(4)
              MumbleAddVoiceTargetChannel(1, 70)
              MumbleAddVoiceTargetPlayerByServerId(1, 9)
              MumbleSetVolumeOverrideByServerId(9, 0.6)
              local radio = CreateAudioSubmix('Radio')
              SetAudioSubmixEffectRadioFx(radio, 0)
              SetAudioSubmixEffectParamInt(radio, 0, GetHashKey('default'), 1)
              AddAudioSubmixOutput(radio, 0)
              MumbleSetSubmixForServerId(9, radio)
              MumbleSetSubmixForServerId(8, CreateAudioSubmix('Call'))
              print('channels', MumbleGetVoiceChannelFromServerId(3), MumbleGetVoiceChannelFromServerId(7), MumbleGetVoiceChannelFromServerId(9))
              print('talking', MumbleIsPlayerTalking(PlayerId()) == 1, NetworkIsPlayerTalking(PlayerId()) == 1)
              while true do SetControlNormal(0, 249, 1.0) Wait(0) end
            end)";
        start(&mut host, 1, "voice", &[("client.lua", script)]);
        host.tick(view());
        assert_eq!(host.wishes().voice, VoiceWish::default());
        host.tick(with_voice());
        host.tick(with_voice());
        let all = said(&mut host);
        for line in [
            "before\tfalse\tsare",
            "connected\tstring\tfalse\ttrue\t15.0",
            "channels\t4\t70\t-1",
            "talking\ttrue\ttrue",
        ] {
            let times = all.iter().filter(|l| l.contains(line)).count();
            assert_eq!(times, 1, "{line}: {all:?}");
        }
        let expected = VoiceWish {
            listeners: Some(([70].into(), [9].into())),
            channel: 4,
            range: Some(7.0),
            volumes: [(9, 0.6)].into(),
            radio: [9].into(),
            pressed: true,
            silent: false,
        };
        assert_eq!(host.wishes().voice, expected);
        // Everybody near again once the script stops, and it hears of voice
        // chat anew when it is back.
        host.stop("voice");
        host.tick(with_voice());
        assert_eq!(host.wishes().voice, VoiceWish::default());
        start(&mut host, 2, "voice", &[("client.lua", script)]);
        host.tick(with_voice());
        assert_eq!(host.wishes().voice.channel, 4);
    }
}
