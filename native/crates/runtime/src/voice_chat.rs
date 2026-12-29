//! Voice chat in the game: when the microphone is on, who is heard and how
//! loud. The network decides who hears whom (`sa_net::voice`), and the sound
//! has a thread of its own (`sa_audio::voice`).
use super::{client_scripts::control_name, State};
use glam::{Quat, Vec3};
use sa_audio::voice::{Controls, Ears, Heard, Line, Voice};
use sa_client::settings::VoiceChat;
use sa_lua::client::{KeyMapping, VoiceView, VoiceWish};
use sa_net::voice::{Targets, VoiceLink};

pub(super) const TALK: &str = "N";
/// Where the player's own key to talk is kept, next to those of scripts.
const TALK_ID: &str = "sare:talk";

struct Wire(VoiceLink);
impl Line for Wire {
    fn say(&mut self, range: f32, opus: Vec<u8>) {
        self.0.say(range, opus);
    }
    fn heard(&mut self) -> Vec<Heard> {
        let frames = self.0.heard().into_iter();
        frames
            .map(|f| Heard {
                from: f.from,
                number: f.number,
                range: f.range,
                opus: f.opus,
            })
            .collect()
    }
}

/// What the screen says about voice chat.
#[derive(Clone, Debug, Default, PartialEq)]
pub(super) struct VoiceHud {
    pub talking: bool,
    /// Names of the others who can be heard.
    pub others: Vec<String>,
    /// The microphone's loudness, 0-1.
    pub level: f32,
    pub problem: Option<String>,
}
#[derive(Default)]
pub(super) struct Speech {
    /// `true`: joined to a server, not only to oneself.
    voice: Option<(Voice, bool)>,
    /// How far voices carry on this server; 0 = no voice chat.
    pub range: f32,
    /// The player was told which key to hold.
    told: bool,
    pub view: VoiceView,
}

pub(super) fn talk_key(settings: &sa_client::settings::Settings) -> KeyMapping {
    let key = settings.script_keys.get(TALK_ID).map_or(TALK, |k| k);
    let (resource, command) = TALK_ID.split_once(':').expect("both parts");
    KeyMapping {
        resource: resource.into(),
        command: command.into(),
        description: "Talk (voice chat)".into(),
        default: TALK.into(),
        key: key.into(),
    }
}
/// Who hears the player: everybody near, or whom the scripts chose.
fn targets(wish: &VoiceWish) -> Targets {
    let (chosen, (channels, players)) = match &wish.listeners {
        Some(lists) => (true, lists.clone()),
        None => Default::default(),
    };
    Targets {
        chosen,
        channel: wish.channel,
        channels,
        players,
    }
}

impl State {
    pub(super) fn update_voice(&mut self) {
        let settings = &self.menu.settings;
        let mode = settings.voice_chat;
        let joined =
            self.network_session.is_some() && self.speech.range > 0.0 && mode != VoiceChat::Off;
        let echo = std::mem::take(&mut self.menu.hear_myself)
            && self.menu.page == Some(crate::menu::Page::Settings);
        self.menu.hear_myself = echo;
        self.speech.view = VoiceView::default();
        if !joined && !echo {
            self.speech.voice = None;
            self.menu.voice = VoiceHud::default();
            return;
        }
        if (self.speech.voice.as_ref()).is_none_or(|(_, line)| *line != joined) {
            let link = self.network_session.as_ref().filter(|_| joined);
            let line = link.map(|s| Box::new(Wire(s.voice())) as Box<dyn Line>);
            let Ok(voice) = Voice::start(line) else {
                return;
            };
            if let Some(Err(error)) = self.audio.as_mut().map(|a| a.play_voice(&voice)) {
                self.chat.log(format!("No voice chat: {error:#}"));
            }
            self.speech.voice = Some((voice, joined));
        }
        let key = talk_key(settings).key;
        if joined && !self.speech.told {
            self.speech.told = true;
            let hint = match mode {
                VoiceChat::Open => "Voice chat is on, and your microphone too.".into(),
                _ if key.is_empty() => "Voice chat is on. Choose a key for it in Controls.".into(),
                _ => format!("Voice chat is on: hold {key} to talk."),
            };
            self.chat.log(hint);
        }
        let playing = (self.captured || self.scripts.web_focus().keep_input)
            && self.menu.page.is_none()
            && !self.chat.active();
        let held = playing
            && (self.held.iter())
                .filter_map(|c| control_name(*c))
                .any(|k| k == key);
        let wish = &self.script_view.wishes.voice;
        let Some((voice, _)) = &self.speech.voice else {
            return;
        };
        let may = joined && !wish.silent;
        voice.control(Controls {
            pressed: may && (held || wish.pressed),
            open: may && mode == VoiceChat::Open,
            echo,
            range: wish.range.unwrap_or(self.speech.range),
            microphone: settings.microphone.clone(),
            gain: settings.microphone_volume,
        });
        voice.set_volume(settings.voice_volume);
        let mouth = voice.mouth();
        let mut hud = VoiceHud {
            talking: mouth.talking,
            others: Vec::new(),
            level: mouth.level,
            problem: mouth.problem,
        };
        let talking = voice.talking();
        if let Some(session) = self.network_session.as_ref().filter(|_| joined) {
            session.set_voice_targets(targets(wish));
            let me = self.local_pose().position;
            let right = (Quat::from_rotation_y(self.yaw) * Vec3::X).to_array();
            for (id, range) in &talking {
                let peer = self.script_peers.iter().find(|p| p.id == *id);
                let ears = match wish.volumes.get(id) {
                    _ if self.chat.blocked.contains(id) => Ears::default(),
                    Some(volume) => Ears::flat(*volume, wish.radio.contains(id)),
                    None => peer.map_or(Ears::default(), |p| {
                        Ears::at(me, right, p.pose.position, *range)
                    }),
                };
                voice.place(*id, ears);
                if let Some(peer) = peer.filter(|_| ears.left + ears.right > 0.02) {
                    hud.others.push(peer.name.clone());
                }
            }
            self.speech.view = VoiceView {
                range: self.speech.range,
                talking: hud.talking,
                others: talking.iter().map(|(id, _)| *id).collect(),
                channels: session.voice_channels(),
            };
        }
        self.menu.voice = hud;
    }
    /// The session is over.
    pub(super) fn stop_voice(&mut self) {
        self.speech = Speech::default();
        self.menu.voice = VoiceHud::default();
    }
}
