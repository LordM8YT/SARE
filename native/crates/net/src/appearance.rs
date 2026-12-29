//! How a content-pack character looks: body, face, hair and clothes. The
//! server owns every player's appearance (scripts set it with the
//! `SetPlayerAppearance` native, or a player's game asks with
//! [`WEAR_EVENT`]) and sends it to all players with [`APPEARANCE_EVENT`];
//! clients only draw what they were sent.
//!
//! Clothes have the places FiveM scripts know: twelve components and the
//! props (hats, glasses, watches), each with a drawable and a texture number.
use serde_json::{json, Map, Value as Json};
use std::collections::HashMap;

/// Server -> client: `[{ "<player id>": appearance or null, ... }]`. A `null`
/// entry forgets the player (they left or their look was cleared).
pub const APPEARANCE_EVENT: &str = "__sare:appearance";
/// Client -> server: `[appearance]`, what a script here dressed its player in.
pub const WEAR_EVENT: &str = "__sare:wear";
/// Highest drawable accepted.
pub const MAX_STYLE: u16 = 999;

/// Places for clothes, by component number.
pub const COMPONENTS: [&str; 12] = [
    "head", "berd", "hair", "uppr", "lowr", "hand", "feet", "teef", "accs", "task", "decl", "jbib",
];
/// Places for props, by number; empty ones do not exist.
pub const PROPS: [&str; 8] = [
    "p_head", "p_eyes", "p_ears", "", "", "", "p_lwrist", "p_rwrist",
];
pub const HAIR: usize = 2;
pub const PANTS: usize = 4;
pub const SHOES: usize = 6;
pub const TOP: usize = 11;

type Rgb = [u8; 3];
/// The colours of texture numbers from 1, for clothes that can be dyed and
/// bring no textures of their own.
pub const DYES: [Rgb; 16] = [
    [28, 28, 32],
    [235, 235, 235],
    [130, 130, 135],
    [35, 50, 90],
    [60, 110, 190],
    [52, 62, 84],
    [180, 40, 40],
    [50, 120, 60],
    [230, 190, 50],
    [110, 75, 45],
    [170, 155, 110],
    [220, 120, 160],
    [110, 60, 150],
    [220, 120, 40],
    [96, 24, 34],
    [70, 80, 60],
];
/// Hair colours by number.
pub const HAIR_DYES: [Rgb; 16] = [
    [22, 20, 18],
    [36, 28, 24],
    [58, 40, 28],
    [78, 52, 34],
    [100, 65, 40],
    [122, 82, 50],
    [150, 106, 66],
    [180, 136, 86],
    [215, 180, 110],
    [228, 204, 150],
    [130, 55, 30],
    [170, 50, 30],
    [110, 108, 106],
    [170, 170, 168],
    [60, 90, 200],
    [220, 110, 170],
];

/// One piece of clothing: which, and in which of its textures.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub struct Wear {
    pub drawable: u16,
    pub texture: u8,
}

/// How many textures each style has, by body, whether it is a prop, and
/// component or prop number. 0 is a style that is not there.
pub type Closet = HashMap<(u8, bool, u8), Vec<u8>>;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Appearance {
    /// 0 = male base, 1 = female base.
    pub body: u8,
    /// sRGB colours; `None` leaves each piece its own.
    pub skin: Option<Rgb>,
    pub hair_color: Option<Rgb>,
    pub top_color: Option<Rgb>,
    pub pants_color: Option<Rgb>,
    pub shoes_color: Option<Rgb>,
    /// A whole ready-made outfit from 1, over or instead of the clothes below;
    /// 0 is none. Packs without that outfit leave it out.
    pub outfit: u8,
    /// By number, see [`COMPONENTS`].
    pub components: [Wear; 12],
    /// By number, see [`PROPS`].
    pub props: [Option<Wear>; 8],
}
impl Default for Appearance {
    fn default() -> Self {
        let mut components = [Wear::default(); 12];
        components[HAIR].drawable = 1;
        Self {
            body: 0,
            skin: None,
            hair_color: None,
            top_color: None,
            pants_color: None,
            shoes_color: None,
            outfit: 0,
            components,
            props: [None; 8],
        }
    }
}

fn color(value: Option<&Json>) -> Option<Rgb> {
    let parts = value?.as_array()?;
    if parts.len() != 3 {
        return None;
    }
    let mut out = [0; 3];
    for (slot, part) in out.iter_mut().zip(parts) {
        let v = part.as_f64().filter(|v| v.is_finite())?;
        *slot = v.clamp(0.0, 255.0).round() as u8;
    }
    Some(out)
}
fn number(value: Option<&Json>, max: u16) -> Option<u16> {
    let v = value?.as_f64().filter(|v| v.is_finite())?;
    Some(v.clamp(0.0, f64::from(max)) as u16)
}
/// `[drawable, texture]` by number, as in `{ "11": [3, 1] }`.
fn wears(value: Option<&Json>) -> impl Iterator<Item = (usize, Wear)> + '_ {
    let map = value.and_then(Json::as_object);
    map.into_iter().flatten().filter_map(|(place, wear)| {
        let wear = Wear {
            drawable: number(wear.get(0), MAX_STYLE)?,
            texture: number(wear.get(1), 255).unwrap_or(0) as u8,
        };
        Some((place.parse().ok()?, wear))
    })
}

impl Appearance {
    /// The names scripts gave these components before there were twelve.
    const NAMED: [(&'static str, usize); 5] = [
        ("face", 0),
        ("hair", HAIR),
        ("top", TOP),
        ("pants", PANTS),
        ("shoes", SHOES),
    ];

    /// Put on one piece; `None` takes a prop off. A ready-made outfit ends
    /// when something of it is replaced.
    pub fn wear(&mut self, prop: bool, place: usize, wear: Option<Wear>) {
        if prop {
            if let Some(slot) = self.props.get_mut(place) {
                *slot = wear;
            }
        } else if let (Some(slot), Some(wear)) = (self.components.get_mut(place), wear) {
            *slot = wear;
            // Not the face, a mask, hair or a bag.
            if ![0, 1, HAIR, 5].contains(&place) {
                self.outfit = 0;
            }
        }
    }

    /// Read a script table or wire value leniently: missing or broken fields
    /// keep their defaults, numbers are clamped, unknown keys are ignored.
    /// `None` if the value is not an object at all.
    pub fn from_json(value: &Json) -> Option<Self> {
        let map = value.as_object()?;
        let field = |name: &str, alt: &str| color(map.get(name).or_else(|| map.get(alt)));
        let mut look = Self {
            body: number(map.get("body"), 1).unwrap_or(0) as u8,
            skin: color(map.get("skin")),
            hair_color: field("hairColor", "hair_color"),
            top_color: field("topColor", "top_color"),
            pants_color: field("pantsColor", "pants_color"),
            shoes_color: field("shoesColor", "shoes_color"),
            outfit: number(map.get("outfit"), 255).unwrap_or(0) as u8,
            ..Self::default()
        };
        for (name, place) in Self::NAMED {
            if let Some(drawable) = number(map.get(name), MAX_STYLE) {
                look.components[place].drawable = drawable;
            }
        }
        for (place, wear) in wears(map.get("components")) {
            if let Some(slot) = look.components.get_mut(place) {
                *slot = wear;
            }
        }
        for (place, wear) in wears(map.get("props")) {
            if let Some(slot) = look.props.get_mut(place) {
                *slot = Some(wear);
            }
        }
        Some(look)
    }
    pub fn to_json(&self) -> Json {
        let mut map = Map::new();
        map.insert("body".into(), self.body.into());
        map.insert("outfit".into(), self.outfit.into());
        for (name, place) in Self::NAMED {
            map.insert(name.into(), self.components[place].drawable.into());
        }
        for (name, color) in [
            ("skin", self.skin),
            ("hairColor", self.hair_color),
            ("topColor", self.top_color),
            ("pantsColor", self.pants_color),
            ("shoesColor", self.shoes_color),
        ] {
            if let Some(color) = color {
                map.insert(name.into(), json!(color));
            }
        }
        let list = |wears: Vec<(usize, Wear)>| -> Json {
            let entry =
                |(place, w): (usize, Wear)| (place.to_string(), json!([w.drawable, w.texture]));
            Json::Object(wears.into_iter().map(entry).collect())
        };
        // Those with a name of their own are only here for their texture.
        let named = |place: usize| Self::NAMED.iter().any(|(_, p)| *p == place);
        let mut worn: Vec<_> = self.components.into_iter().enumerate().collect();
        worn.retain(|(place, w)| w.texture > 0 || (w.drawable > 0 && !named(*place)));
        if !worn.is_empty() {
            map.insert("components".into(), list(worn));
        }
        let props = self.props.into_iter().enumerate();
        let props: Vec<_> = props.filter_map(|(place, w)| Some((place, w?))).collect();
        if !props.is_empty() {
            map.insert("props".into(), list(props));
        }
        Json::Object(map)
    }

    /// How a ped of this model looks: ordinary people, always the same for the
    /// same model, and the right uniform for the models scripts use most.
    pub fn of_model(model: i64) -> Self {
        let model = model as u32;
        let is = |names: &[&str]| names.iter().any(|name| hash(name) == model);
        if is(&[
            "mp_m_freemode_01",
            "player_zero",
            "player_one",
            "player_two",
        ]) {
            return Self::default();
        }
        if is(&["mp_f_freemode_01"]) {
            return Self {
                body: 1,
                ..Self::default()
            };
        }
        // Hashes of similar names are close, so mix the bits first.
        let mut pick = model.wrapping_mul(0x9E37_79B1) as usize;
        let mut one_of = |many: usize| {
            let choice = pick % many;
            pick /= many;
            choice
        };
        let mut look = Self {
            body: one_of(2) as u8,
            ..Self::default()
        };
        look.components[0].drawable = one_of(5) as u16;
        look.components[HAIR].drawable =
            [[1, 2, 5, 9], [3, 4, 6, 7]][usize::from(look.body)][one_of(4)];
        look.hair_color = Some(HAIR_DYES[one_of(8)]);
        look.components[TOP] = Wear {
            drawable: one_of(5) as u16,
            texture: one_of(9) as u8,
        };
        look.components[PANTS].drawable = one_of(3) as u16;
        look.components[SHOES].drawable = one_of(5) as u16;
        for (body, outfit, names) in UNIFORMS {
            if is(names) {
                (look.body, look.outfit) = (body, outfit);
            }
        }
        look
    }
}

/// Body, outfit and the models that wear it.
const UNIFORMS: [(u8, u8, &[&str]); 7] = [
    (
        0,
        2,
        &[
            "s_m_y_cop_01",
            "s_m_y_sheriff_01",
            "s_m_y_hwaycop_01",
            "s_m_m_security_01",
            "s_m_y_ranger_01",
        ],
    ),
    (
        1,
        4,
        &["s_f_y_cop_01", "s_f_y_sheriff_01", "s_f_y_ranger_01"],
    ),
    (
        0,
        3,
        &[
            "s_m_y_xmech_01",
            "s_m_y_xmech_02",
            "s_m_m_autoshop_01",
            "s_m_m_autoshop_02",
            "mp_m_waremech_01",
            "s_m_m_lathandy_01",
        ],
    ),
    (
        0,
        4,
        &["s_m_m_paramedic_01", "s_m_m_doctor_01", "s_m_y_fireman_01"],
    ),
    (1, 2, &["s_f_y_scrubs_01"]),
    (
        0,
        5,
        &[
            "ig_bankman",
            "cs_bankman",
            "a_m_y_business_01",
            "a_m_y_business_02",
            "a_m_m_business_01",
            "ig_lawyer",
            "s_m_m_highsec_01",
        ],
    ),
    (
        1,
        3,
        &[
            "a_f_y_business_01",
            "a_f_y_business_02",
            "a_f_y_business_04",
            "a_f_m_business_02",
            "ig_molly",
        ],
    ),
];

/// The number a model's name has (Jenkins' one-at-a-time hash).
fn hash(name: &str) -> u32 {
    let mut h = 0u32;
    for byte in name.bytes() {
        h = h.wrapping_add(u32::from(byte.to_ascii_lowercase()));
        h = h.wrapping_add(h << 10);
        h ^= h >> 6;
    }
    h = h.wrapping_add(h << 3);
    h ^= h >> 11;
    h.wrapping_add(h << 15)
}

/// Parse the argument of an [`APPEARANCE_EVENT`]: player id -> look, with
/// `None` for players to forget. Broken entries are skipped.
pub fn parse_event(payload: &str) -> Vec<(u32, Option<Appearance>)> {
    let Ok(Json::Array(args)) = serde_json::from_str::<Json>(payload) else {
        return Vec::new();
    };
    let Some(Json::Object(map)) = args.first() else {
        return Vec::new();
    };
    map.iter()
        .filter_map(|(id, value)| {
            let id = id.parse().ok()?;
            match value {
                Json::Null => Some((id, None)),
                other => Some((id, Some(Appearance::from_json(other)?))),
            }
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn script_tables_are_clamped_and_defaults_fill_gaps() {
        let look = Appearance::from_json(&json!({
            "body": 7, "skin": [300, -4, 12.4], "hair": 3, "topColor": [1, 2],
            "pants_color": [9, 8, 7], "shoes": -2, "extra": true,
            "components": { "11": [4, 2], "12": [1, 1], "9": "vest" }, "props": { "0": [5000] }
        }))
        .unwrap();
        assert_eq!(look.body, 1);
        assert_eq!(look.skin, Some([255, 0, 12]));
        assert_eq!(look.components[HAIR].drawable, 3);
        assert_eq!(look.top_color, None);
        assert_eq!(look.pants_color, Some([9, 8, 7]));
        assert_eq!(look.components[SHOES], Wear::default());
        let jacket = Wear {
            drawable: 4,
            texture: 2,
        };
        assert_eq!(look.components[TOP], jacket);
        assert_eq!(look.props[0].unwrap().drawable, MAX_STYLE);
        assert_eq!(look.outfit, 0);
        let dressed = Appearance::from_json(&json!({ "outfit": 3 })).unwrap();
        assert_eq!(dressed.outfit, 3);
        assert!(Appearance::from_json(&json!("nope")).is_none());
    }
    #[test]
    fn events_round_trip() {
        let mut look = Appearance::of_model(12345);
        look.components[9].drawable = 1;
        look.props[1] = Some(Wear::default());
        let payload = json!([{ "3": look.to_json(), "9": null, "x": {} }]).to_string();
        let mut parsed = parse_event(&payload);
        parsed.sort_by_key(|(id, _)| *id);
        assert_eq!(parsed, vec![(3, Some(look)), (9, None)]);
    }
    #[test]
    fn known_models_wear_their_uniform() {
        let cop = Appearance::of_model(i64::from(hash("s_m_y_cop_01")));
        assert_eq!((cop.body, cop.outfit), (0, 2));
        // Scripts write hashes as signed numbers too.
        let model = hash("mp_f_freemode_01") as i32;
        assert_eq!(Appearance::of_model(i64::from(model)).body, 1);
    }
}
