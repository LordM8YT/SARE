//! Server-owned vehicles and peds from a SARE server (`CreateVehicle`,
//! `CreatePed`). The server only sends the entities in this player's routing
//! bucket; they are drawn through the remote-actor path, like other players'
//! parked cars and avatars. Current servers replicate them to the network
//! thread ([`ServerEntities::take`]); older ones send events. Objects are drawn in content-pack worlds by
//! `PlayLogic` (play_logic.rs, `sync_server_objects`).
use crate::ORIGIN;
use sa_net::entities::{
    parse_deletes, parse_entities, EntityKind, EntityState, ModelRef, NetEntity, ENTITIES_EVENT,
    ENTITY_DELETE_EVENT, MAX_ENTITIES,
};
use sa_net::{Peer, Pose, VehiclePose};
use std::collections::{BTreeMap, HashMap};

/// Remote-actor ID of the first ped or car a script made in this game only;
/// server entities and players are far below.
pub(crate) const LOCAL_ACTORS: u32 = 0x8000_0000;

/// How many cars and peds the game knows.
type CatalogSizes = (usize, usize);
#[derive(Default)]
pub(crate) struct ServerEntities {
    pub entities: BTreeMap<u32, EntityState>,
    /// Who controls each entity, how fast it moves and since which server
    /// time it is where it is. Empty on older servers.
    pub net: HashMap<u32, (NetEntity, u32)>,
    /// `Report::entities_revision` last taken over.
    taken: Option<u64>,
    /// Catalog entries by entity: where they were looked up, and the
    /// (ped, car) found.
    models: HashMap<u32, (CatalogSizes, Option<(usize, usize)>)>,
    /// Bumped on every change, so remote actors are rebuilt once.
    pub revision: u64,
    /// Remote-actor poses for the entities, and the revision they show.
    pub peers: Vec<Peer>,
    pub peers_revision: Option<u64>,
}
impl ServerEntities {
    /// Take over what the server replicates, if there is something new.
    pub fn take(&mut self, report: &sa_net::Report) {
        let Some(list) = &report.entities else { return };
        if self.taken == Some(report.entities_revision) {
            return;
        }
        self.taken = Some(report.entities_revision);
        self.entities = list
            .iter()
            .map(|(e, _)| (e.state.handle, e.state.clone()))
            .collect();
        self.net = list
            .iter()
            .map(|(e, time)| (e.state.handle, (e.clone(), *time)))
            .collect();
        self.models.retain(|h, _| self.entities.contains_key(h));
        self.revision += 1;
    }
    /// The catalog entries of an entity, looked up once: models never change,
    /// catalogs only grow or shrink. True when it was looked up just now.
    pub fn models(
        &mut self,
        handle: u32,
        catalogs: (usize, usize),
        find: impl FnOnce(&EntityState) -> Option<(usize, usize)>,
    ) -> (Option<(usize, usize)>, bool) {
        match self.models.get(&handle) {
            Some((seen, found)) if *seen == catalogs => (*found, false),
            _ => {
                let found = self.entities.get(&handle).and_then(find);
                self.models.insert(handle, (catalogs, found));
                (found, true)
            }
        }
    }
    /// Apply a replication event; false for other events.
    pub fn handle_event(&mut self, name: &str, payload: &str) -> bool {
        match name {
            ENTITIES_EVENT => {
                for entity in parse_entities(payload) {
                    if self.entities.len() < MAX_ENTITIES
                        || self.entities.contains_key(&entity.handle)
                    {
                        self.entities.insert(entity.handle, entity);
                    }
                }
            }
            ENTITY_DELETE_EVENT => {
                for handle in parse_deletes(payload) {
                    self.entities.remove(&handle);
                }
            }
            _ => return false,
        }
        self.revision += 1;
        true
    }
}

/// The catalog index for a server model: an original model file name
/// (`infernus`), a catalog display name, an original model ID from the
/// player's data files (`411`), or a FiveM-style hash of a model name.
pub(crate) fn resolve_model(
    model: &ModelRef,
    names: &[String],
    models: &HashMap<String, String>,
    ids: &HashMap<i32, String>,
) -> Option<usize> {
    let file = |i: usize| models.get(&names[i]).map(String::as_str);
    match model {
        ModelRef::Name(wanted) => (0..names.len()).find(|&i| {
            file(i).is_some_and(|f| f.eq_ignore_ascii_case(wanted))
                || names[i].eq_ignore_ascii_case(wanted)
        }),
        ModelRef::Hash(number) => {
            let by_id = i32::try_from(*number)
                .ok()
                .and_then(|id| ids.get(&id))
                .and_then(|m| (0..names.len()).find(|&i| file(i) == Some(m.as_str())));
            by_id.or_else(|| {
                let hash = *number as i32;
                (0..names.len()).find(|&i| {
                    file(i).is_some_and(|f| sa_lua::cfxlua::joaat(f) == hash)
                        || sa_lua::cfxlua::joaat(&names[i]) == hash
                })
            })
        }
    }
}

/// A remote-actor pose for an entity with resolved catalog indices. World
/// coordinates become runtime coordinates as `__sare:setCoords` does.
pub(crate) fn entity_peer(entity: &EntityState, ped: usize, car: usize) -> Option<Peer> {
    let [x, y, z] = entity.position;
    let position = [x - ORIGIN[0], z, ORIGIN[1] - y];
    let yaw = entity.heading.to_radians();
    let mut pose = Pose {
        position,
        yaw,
        ped_model: u16::try_from(ped).ok()?,
        car_model: u16::try_from(car).ok()?,
        paint: entity.color,
        ..Pose::default()
    };
    match entity.kind {
        EntityKind::Vehicle => {
            pose.vehicle = Some(VehiclePose {
                position,
                yaw,
                ..VehiclePose::default()
            })
        }
        EntityKind::Ped => {}
        EntityKind::Object => return None,
    }
    Some(Peer {
        id: entity.handle,
        name: String::new(),
        pose,
    })
}

/// How a ped of a model that content-pack characters do not have looks:
/// ordinary clothes, always the same for the same model. The ready-made
/// outfits are left alone, some are uniforms.
pub(crate) fn stranger(model: i64) -> sa_net::appearance::Appearance {
    const SKIN: [[u8; 3]; 4] = [
        [232, 184, 150],
        [214, 160, 120],
        [150, 102, 70],
        [96, 64, 46],
    ];
    const HAIR: [[u8; 3]; 4] = [[28, 24, 22], [58, 40, 28], [120, 78, 44], [150, 150, 150]];
    const TOP: [[u8; 3]; 5] = [
        [176, 58, 52],
        [236, 232, 222],
        [66, 122, 88],
        [206, 160, 62],
        [84, 78, 120],
    ];
    const PANTS: [[u8; 3]; 3] = [[52, 62, 84], [44, 44, 48], [150, 132, 104]];
    // Hashes of similar names are close, so mix the bits first.
    let mut pick = (model as u32).wrapping_mul(0x9E37_79B1) as usize;
    let mut one_of = |many: usize| {
        let choice = pick % many;
        pick /= many;
        choice
    };
    sa_net::appearance::Appearance {
        body: one_of(2) as u8,
        skin: SKIN[one_of(SKIN.len())],
        hair: 1 + one_of(4) as u8,
        hair_color: HAIR[one_of(HAIR.len())],
        top: one_of(4) as u8,
        top_color: TOP[one_of(TOP.len())],
        pants: one_of(3) as u8,
        pants_color: PANTS[one_of(PANTS.len())],
        ..Default::default()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sa_net::entities::FIRST_HANDLE;
    fn catalog() -> (Vec<String>, HashMap<String, String>, HashMap<i32, String>) {
        let names = vec!["My mod car".to_string(), "Infernus".into(), "Taxi".into()];
        let models = HashMap::from([
            ("Infernus".to_string(), "infernus".to_string()),
            ("Taxi".to_string(), "taxi".to_string()),
        ]);
        let ids = HashMap::from([(411, "infernus".to_string()), (420, "taxi".to_string())]);
        (names, models, ids)
    }
    #[test]
    fn models_resolve_by_file_name_display_name_id_and_hash() {
        let (names, models, ids) = catalog();
        let resolve = |m: ModelRef| resolve_model(&m, &names, &models, &ids);
        assert_eq!(resolve(ModelRef::Name("INFERNUS".into())), Some(1));
        assert_eq!(resolve(ModelRef::Name("my mod car".into())), Some(0));
        assert_eq!(resolve(ModelRef::Hash(420)), Some(2));
        let hash = sa_lua::cfxlua::joaat("infernus");
        assert_eq!(resolve(ModelRef::Hash(i64::from(hash))), Some(1));
        // Unsigned hashes from scripts that use them wrap the same way.
        assert_eq!(resolve(ModelRef::Hash(i64::from(hash as u32))), Some(1));
        assert_eq!(resolve(ModelRef::Name("adder".into())), None);
    }
    #[test]
    fn a_stranger_keeps_their_clothes_and_wears_no_uniform() {
        let models = 0..200;
        let looks: Vec<_> = models.map(stranger).collect();
        assert!(looks.iter().all(|look| look.outfit == 0));
        assert_eq!(looks[7], stranger(7));
        assert!(looks.windows(2).filter(|w| w[0] == w[1]).count() < 5);
    }
    #[test]
    fn replicated_entities_replace_the_list_and_models_are_looked_up_once() {
        let entity = |handle: u32| NetEntity {
            state: EntityState {
                handle,
                kind: EntityKind::Vehicle,
                model: ModelRef::Name("taxi".into()),
                position: [0.0; 3],
                heading: 0.0,
                color: None,
            },
            velocity: [0.0; 3],
            owner: 4,
            epoch: 1,
        };
        let mut report = sa_net::Report {
            entities: Some(vec![(entity(FIRST_HANDLE), 50)].into()),
            entities_revision: 1,
            ..Default::default()
        };
        let mut list = ServerEntities::default();
        list.take(&report);
        list.take(&report);
        assert_eq!((list.entities.len(), list.revision), (1, 1));
        assert_eq!(list.net[&FIRST_HANDLE].0.owner, 4);
        let found = list.models(FIRST_HANDLE, (3, 3), |_| Some((0, 2)));
        assert_eq!(found, (Some((0, 2)), true));
        let found = list.models(FIRST_HANDLE, (3, 3), |_| unreachable!());
        assert_eq!(found, (Some((0, 2)), false));
        assert!(list.models(FIRST_HANDLE, (3, 4), |_| None).1);
        report.entities = Some(vec![(entity(FIRST_HANDLE + 1), 90)].into());
        report.entities_revision = 2;
        list.take(&report);
        assert_eq!(
            list.entities.keys().copied().collect::<Vec<_>>(),
            [FIRST_HANDLE + 1]
        );
        assert!(list.models.is_empty());
    }
    #[test]
    fn events_add_update_and_remove_entities_and_poses_use_world_coordinates() {
        let mut list = ServerEntities::default();
        let car = format!(
            r#"[[{{"h":{FIRST_HANDLE},"k":"vehicle","m":"taxi","p":[2510.0,-1680.0,13.5],"r":90}}]]"#
        );
        assert!(list.handle_event(ENTITIES_EVENT, &car));
        assert!(!list.handle_event("chat:addMessage", "[]"));
        let entity = &list.entities[&FIRST_HANDLE];
        let peer = entity_peer(entity, 0, 2).unwrap();
        assert_eq!(peer.pose.position, [10.0, 13.5, 10.0]);
        assert_eq!(peer.pose.vehicle.unwrap().position, [10.0, 13.5, 10.0]);
        assert!((peer.pose.yaw - std::f32::consts::FRAC_PI_2).abs() < 1e-6);
        assert!(!peer.pose.driving && peer.pose.car_model == 2);
        let object = EntityState {
            kind: EntityKind::Object,
            ..entity.clone()
        };
        assert!(entity_peer(&object, 0, 0).is_none());
        let revision = list.revision;
        assert!(list.handle_event(ENTITY_DELETE_EVENT, &format!("[[{FIRST_HANDLE}]]")));
        assert!(list.entities.is_empty() && list.revision > revision);
    }
}
