//! What scripts keep on a server vehicle besides its place: plate, lock,
//! engine, fuel and damage. The server has it as a replicated state bag, so
//! every game knows it; the driver's game may change what [`Side::Driver`] may.
use serde_json::{json, Value as Json};

/// State bag key on `entity:<handle>`.
pub const KEY: &str = "sare:vehicle";
/// Client -> server: `[handle, { field = value }]`, from the driver, or the last
/// one while nobody drives it.
pub const CHANGE: &str = "__sare:changeVehicle";
/// Letters on a plate, as in GTA.
const PLATE: usize = 8;

/// Who wants to change something.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Side {
    Server,
    Driver,
}
/// The state of a new vehicle.
pub fn new(model: i64, handle: u32) -> Json {
    json!({
        "model": model,
        "driver": 0,
        "plate": plate(handle),
        "lock": 1,
        "engine": false,
        "fuel": 100.0,
        "engineHealth": 1000.0,
        "bodyHealth": 1000.0,
        "dirt": 0.0,
    })
}
/// A plate of its own until a script gives it another: `12ABC345`.
fn plate(handle: u32) -> String {
    // Neighbours get plates that look nothing alike.
    let mut n = u64::from(handle.wrapping_mul(2_654_435_761));
    let mut take = |of: u64| {
        let digit = n % of;
        n /= of;
        digit
    };
    let letters: String = (0..3).map(|_| (b'A' + take(26) as u8) as char).collect();
    format!("{:02}{letters}{:03}", take(100), handle % 1000)
}
/// Set one field. False when `side` may not or the value makes no sense.
pub fn change(state: &mut Json, side: Side, field: &str, value: &Json) -> bool {
    let number = |most: f64| {
        let n = value.as_f64().filter(|n| n.is_finite())?;
        Some(json!(n.clamp(0.0, most)))
    };
    let value = match field {
        "plate" if side == Side::Server => value.as_str().map(|text| {
            let text = text.trim().to_uppercase();
            let text = text.chars().filter(|c| !c.is_control());
            json!(text.take(PLATE).collect::<String>())
        }),
        "driver" if side == Side::Server => value.as_u64().map(|id| json!(id)),
        // It stands still, whoever drives it (`FreezeEntityPosition`).
        "frozen" if side == Side::Server => value.as_bool().map(|on| json!(on)),
        // The paint a script gave it, or null for the model's own.
        "color" => serde_json::from_value::<Option<[u8; 3]>>(value.clone())
            .ok()
            .map(|paint| json!(paint)),
        // GTA V's numbers of the two paints; -1 for the model's own.
        "paints" => serde_json::from_value::<[i64; 2]>(value.clone())
            .ok()
            .map(|paints| json!(paints.map(|paint| paint.clamp(-1, 255)))),
        "mods" => mods(value),
        "lock" => value.as_f64().map(|n| json!(n.clamp(0.0, 10.0) as i64)),
        "engine" => value.as_bool().map(|on| json!(on)),
        "fuel" => number(100.0),
        "engineHealth" | "bodyHealth" => number(1000.0),
        "dirt" => number(15.0),
        _ => None,
    };
    let (Some(value), Some(fields)) = (value, state.as_object_mut()) else {
        return false;
    };
    fields.insert(field.into(), value);
    true
}
/// Upgrades by GTA V's number of the part: its level, 0 for none.
const PARTS: [(&str, u64); 4] = [("11", 4), ("12", 3), ("13", 3), ("18", 1)];
fn mods(value: &Json) -> Option<Json> {
    // An empty Lua table arrives as a list.
    let none = serde_json::Map::new();
    let given = match value {
        Json::Array(list) if list.is_empty() => &none,
        value => value.as_object()?,
    };
    let fitted = PARTS.iter().filter_map(|(part, most)| {
        let level = given.get(*part)?.as_u64()?.min(*most);
        (level > 0).then(|| (part.to_string(), json!(level)))
    });
    Some(Json::Object(fitted.collect()))
}
/// How much its upgrades improve a car: pull, top speed and brakes, 1 as made.
pub fn upgrades(state: &Json) -> [f32; 3] {
    let level = |part: &str| state["mods"][part].as_u64().unwrap_or(0) as f32;
    let (engine, brakes, gears, turbo) = (level("11"), level("12"), level("13"), level("18"));
    [
        1.0 + 0.06 * engine + 0.03 * gears + 0.12 * turbo,
        1.0 + 0.02 * engine + 0.01 * gears + 0.03 * turbo,
        1.0 + 0.1 * brakes,
    ]
}
/// Whether nobody can get in (`SetVehicleDoorsLocked`: 0 and 1 are open).
pub fn locked(state: &Json) -> bool {
    state["lock"].as_i64().is_some_and(|lock| lock > 1)
}

/// FiveM's vehicle natives that the server and the game both have.
pub const PRELUDE: &str = include_str!("vehicle.lua");

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn values_are_checked_on_the_way_in() {
        let mut car = new(5, 1_000_123);
        assert_eq!(car["plate"].as_str().unwrap().len(), PLATE);
        assert_ne!(car["plate"], new(5, 1_000_124)["plate"]);
        assert!(change(
            &mut car,
            Side::Server,
            "plate",
            &json!(" abc 1234567 ")
        ));
        assert_eq!(car["plate"], "ABC 1234");
        assert!(!change(&mut car, Side::Driver, "plate", &json!("MINE")));
        assert!(!change(&mut car, Side::Driver, "driver", &json!(3)));
        assert!(!change(&mut car, Side::Driver, "frozen", &json!(false)));
        assert!(change(&mut car, Side::Server, "frozen", &json!(true)));
        assert!(!change(&mut car, Side::Server, "wings", &json!(2)));
        assert!(!change(&mut car, Side::Driver, "fuel", &json!("full")));
        assert!(change(&mut car, Side::Driver, "fuel", &json!(400)));
        assert_eq!(car["fuel"], 100.0);
        assert!(change(&mut car, Side::Server, "color", &json!([1, 2, 3])));
        assert!(!change(
            &mut car,
            Side::Server,
            "color",
            &json!([1, 2, 999])
        ));
        assert_eq!(car["color"], json!([1, 2, 3]));
        assert_eq!(upgrades(&car), [1.0; 3]);
        let parts = json!({ "11": 9, "12": 0, "18": 1, "wings": 3 });
        assert!(change(&mut car, Side::Driver, "mods", &parts));
        assert_eq!(car["mods"], json!({ "11": 4, "18": 1 }));
        assert!(upgrades(&car)[0] > 1.3 && upgrades(&car)[2] == 1.0);
        assert!(change(&mut car, Side::Driver, "mods", &json!([])));
        assert_eq!(car["mods"], json!({}));
        assert!(!locked(&car));
        assert!(change(&mut car, Side::Driver, "lock", &json!(2)));
        assert!(locked(&car));
    }
}
