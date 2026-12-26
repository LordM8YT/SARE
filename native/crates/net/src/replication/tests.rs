use super::*;
use crate::entities::{EntityKind, EntityState, ModelRef, NetEntity, FIRST_HANDLE};
use crate::{PassengerSeat, Pose, RideReply, RideRequest, RideResult, VehiclePose};
use std::collections::{BTreeMap, VecDeque};

/// A small, seedable random generator, so a failure can be repeated.
struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0
    }
    fn below(&mut self, n: u64) -> u64 {
        (self.next() >> 8) % n
    }
    fn chance(&mut self, percent: u64) -> bool {
        self.below(100) < percent
    }
}
fn place(x: f32) -> Placement {
    Placement {
        bucket: 0,
        position: [x, 0.0, 0.0],
        range: 400.0,
        everywhere: false,
    }
}
fn fields(values: &[u8]) -> Fields {
    let mut fields: Fields = Default::default();
    for (field, value) in fields.iter_mut().zip(values) {
        if *value != 0 {
            field.push(*value);
        }
    }
    fields
}
fn focus() -> Focus {
    Focus {
        id: 0,
        own_skip: 0,
        bucket: 0,
        position: [0.0; 3],
    }
}
fn deliver(replicas: &mut Replicas, packets: &[Vec<u8>]) {
    for packet in packets {
        assert!(packet.len() <= MAX_PACKET);
        replicas.apply(packet).unwrap();
    }
}

#[test]
fn acks_remember_the_last_packets_and_wrap_around() {
    let mut ack = Ack::default();
    assert!(!ack.contains(0));
    for seq in [1, 3, 2] {
        assert!(ack.receive(seq));
        assert!(!ack.receive(seq));
    }
    assert!(ack.contains(1) && ack.contains(3) && !ack.contains(4));
    assert!(ack.receive(67));
    assert!(ack.contains(3) && !ack.contains(2) && !ack.contains(66));
    assert!(!ack.receive(1), "too old to tell");
    assert!(ack.receive(500) && !ack.contains(67));
    let mut ack = Ack {
        latest: u32::MAX,
        bits: 0,
    };
    assert!(ack.receive(1) && ack.contains(u32::MAX) && later(1, u32::MAX));
}
#[test]
fn only_changed_fields_travel_and_confirmed_state_costs_nothing() {
    let (mut world, mut viewer, mut game) = Default::default();
    let _: (&World, &Viewer, &Replicas) = (&world, &viewer, &game);
    World::put(&mut world, 7, Kind::Object, place(10.0), fields(&[1, 2, 3]));
    let mut now = 0;
    let mut tick = |world: &World, viewer: &mut Viewer, game: &mut Replicas| {
        now += 50;
        let packets = viewer.build(world, &focus(), now, 0);
        deliver(game, &packets);
        viewer.confirm(&game.ack, now);
        packets.iter().map(Vec::len).sum::<usize>()
    };
    let full = tick(&world, &mut viewer, &mut game);
    assert_eq!(game.get(7).unwrap().fields, fields(&[1, 2, 3]));
    let idle = tick(&world, &mut viewer, &mut game);
    assert_eq!(idle, 13, "header only");
    world.put(7, Kind::Object, place(10.0), fields(&[1, 9, 3]));
    let change = tick(&world, &mut viewer, &mut game);
    assert!(change < full && change > idle, "{idle} {change} {full}");
    assert_eq!(game.get(7).unwrap().fields, fields(&[1, 9, 3]));
    // Clearing a field travels too.
    world.put(7, Kind::Object, place(10.0), fields(&[1, 0, 3]));
    tick(&world, &mut viewer, &mut game);
    assert_eq!(game.get(7).unwrap().fields, fields(&[1, 0, 3]));
    world.remove(7);
    tick(&world, &mut viewer, &mut game);
    assert!(game.get(7).is_none());
    assert_eq!(tick(&world, &mut viewer, &mut game), 13);
    assert!(viewer.known_is_forgotten());
}
#[test]
fn scope_follows_distance_and_bucket_without_flicker_at_the_edge() {
    let mut world = World::default();
    let (mut viewer, mut game) = (Viewer::default(), Replicas::default());
    world.put(1, Kind::Object, place(390.0), fields(&[1]));
    world.put(2, Kind::Object, place(410.0), fields(&[2]));
    let everywhere = Placement {
        everywhere: true,
        ..place(5000.0)
    };
    world.put(3, Kind::Player, everywhere, fields(&[3]));
    let mut now = 0;
    let mut see = |world: &World, x: f32, bucket: u32| {
        now += 1000;
        let at = Focus {
            position: [x, 0.0, 0.0],
            bucket,
            ..focus()
        };
        deliver(&mut game, &viewer.build(world, &at, now, 0));
        viewer.confirm(&game.ack, now);
        let mut ids: Vec<u32> = game.iter().map(|(id, _)| id).collect();
        ids.sort_unstable();
        ids
    };
    assert_eq!(see(&world, 0.0, 0), [1, 3]);
    assert_eq!(see(&world, -30.0, 0), [1, 3], "stays a little longer");
    assert_eq!(see(&world, -60.0, 0), [3]);
    assert_eq!(see(&world, 15.0, 0), [1, 2, 3]);
    assert!(see(&world, 15.0, 4).is_empty());
    // Moving an entity between buckets and cells keeps the index right.
    world.put(
        2,
        Kind::Object,
        Placement {
            bucket: 4,
            ..place(-900.0)
        },
        fields(&[2]),
    );
    assert_eq!(see(&world, -800.0, 4), [2]);
    assert_eq!(see(&world, 0.0, 0), [1, 3]);
}
#[test]
fn a_small_budget_serves_near_things_first_and_everything_in_the_end() {
    let mut world = World::default();
    let (mut viewer, mut game) = (Viewer::default(), Replicas::default());
    let big = |v: u8| {
        let mut f = fields(&[]);
        f[0] = vec![v; 200];
        f
    };
    for id in 1..=60 {
        world.put(id, Kind::Object, place(id as f32 * 6.0), big(id as u8));
    }
    for tick in 1..=20 {
        viewer.set_budget(1200);
        let now = tick * 50;
        let packets = viewer.build(&world, &focus(), now, 0);
        assert_eq!(packets.len(), 1);
        deliver(&mut game, &packets);
        viewer.confirm(&game.ack, now);
        if tick == 1 {
            assert!((1..=4).all(|id| game.get(id).is_some()));
            assert!(game.get(60).is_none());
        }
    }
    assert_eq!(game.iter().count(), 60);
}
#[test]
fn a_reconnected_game_keeps_its_copies_until_the_server_told_everything() {
    let mut world = World::default();
    let (mut viewer, mut game) = (Viewer::default(), Replicas::default());
    world.put(1, Kind::Object, place(1.0), fields(&[1]));
    world.put(2, Kind::Object, place(2.0), fields(&[2]));
    deliver(&mut game, &viewer.build(&world, &focus(), 50, 0));
    // Away: 1 goes, 2 changes.
    world.remove(1);
    world.put(2, Kind::Object, place(2.0), fields(&[5]));
    game.restart();
    viewer = Viewer::default();
    assert_eq!(game.iter().count(), 2);
    deliver(&mut game, &viewer.build(&world, &focus(), 99, 0));
    game.drop_stale();
    assert!(game.get(1).is_none());
    assert_eq!(game.get(2).unwrap().fields, fields(&[5]));
}
/// Whatever the network does, a game ends up with the server's state.
#[test]
fn lossy_reordered_and_repeated_packets_still_converge() {
    for seed in 1..=40_u64 {
        let mut rng = Rng(seed.wrapping_mul(0x9e37_79b9_7f4a_7c15));
        let mut world = World::default();
        let (mut viewer, mut game) = (Viewer::default(), Replicas::default());
        let mut truth: BTreeMap<u32, Fields> = BTreeMap::new();
        // Packets under way: arrival tick and contents.
        let mut down: Vec<(u32, Vec<u8>)> = Vec::new();
        let mut up: Vec<(u32, Ack)> = Vec::new();
        let mut recent: VecDeque<Vec<u8>> = VecDeque::new();
        for tick in 1..=400_u32 {
            let calm = tick > 300;
            for _ in 0..if calm { 0 } else { 6 } {
                let id = 1 + rng.below(40) as u32;
                if rng.chance(12) {
                    world.remove(id);
                    truth.remove(&id);
                } else {
                    let x = rng.below(700) as f32;
                    let state = fields(&std::array::from_fn::<u8, 6, _>(|_| rng.below(5) as u8));
                    assert!(world.put(id, Kind::Vehicle, place(x), state.clone()));
                    if x <= 400.0 {
                        truth.insert(id, state);
                    } else if x > 440.0 {
                        truth.remove(&id);
                    } else {
                        // Kept only if it was in scope: put it clearly out.
                        world.put(id, Kind::Vehicle, place(900.0), state);
                        truth.remove(&id);
                    }
                }
            }
            for packet in viewer.build(&world, &focus(), tick * 50, 0) {
                recent.push_back(packet.clone());
                if calm && tick > 340 || !rng.chance(30) {
                    down.push((tick + rng.below(6) as u32, packet));
                }
                if rng.chance(5) {
                    let old = recent[rng.below(recent.len() as u64) as usize].clone();
                    down.push((tick + 1, old));
                }
                if recent.len() > 90 {
                    recent.pop_front();
                }
            }
            for (_, packet) in down.extract_if(.., |(at, _)| *at <= tick) {
                let _ = game.apply(&packet);
            }
            if !rng.chance(30) {
                up.push((tick + rng.below(6) as u32, game.ack));
            }
            for (_, ack) in up.extract_if(.., |(at, _)| *at <= tick) {
                viewer.confirm(&ack, tick * 50);
            }
        }
        let copies: BTreeMap<u32, Fields> =
            game.iter().map(|(id, r)| (id, r.fields.clone())).collect();
        assert_eq!(copies, truth, "seed {seed}");
    }
}
#[test]
fn poses_and_entities_survive_the_trip() {
    let car = VehiclePose {
        position: [1010.5, 3.25, -899.75],
        yaw: -1.5,
        pitch: 0.125,
        roll: -0.25,
        speed: -7.5,
        interior: 0,
    };
    let walking = Pose {
        position: [1012.0, 3.0, -900.0],
        yaw: 3.0,
        speed: 1.5,
        moving: true,
        interior: 4,
        car_model: 200,
        ped_model: 3,
        clothes: 0xffff,
        vehicle: Some(car),
        ride_reply: Some(RideReply {
            sequence: 9,
            result: RideResult::Lost,
        }),
        ride_request: Some(RideRequest {
            sequence: 10,
            owner: None,
        }),
        wanted: 6,
        paint: Some([1, 2, 3]),
        ..Pose::default()
    };
    let driving = Pose {
        position: car.position,
        yaw: car.yaw,
        pitch: car.pitch,
        roll: car.roll,
        speed: car.speed,
        driving: true,
        moving: true,
        vehicle: Some(car),
        ride: Some(PassengerSeat { owner: 5, seat: 2 }),
        ..Pose::default()
    };
    for pose in [Pose::default(), walking, driving] {
        let mut out = Vec::new();
        codec::write_fields(&mut out, &codec::pose_fields("Bjørn Åse", &pose));
        let mut r = bytes::Reader(&out);
        let fields = codec::read_fields(&mut r).unwrap();
        assert!(r.is_empty());
        let (name, back) = codec::read_pose(&fields).unwrap();
        assert_eq!(name, "Bjørn Åse");
        assert!((back.yaw - pose.yaw).abs() < 0.001);
        let yaw = |p: Pose| Pose {
            yaw: 0.0,
            vehicle: p.vehicle.map(|v| VehiclePose { yaw: 0.0, ..v }),
            ..p
        };
        assert_eq!(yaw(back), yaw(pose));
        // Far smaller than the JSON it replaces.
        assert!(out.len() * 4 < serde_json::to_vec(&pose).unwrap().len());
    }
    for (kind, model, velocity, owner) in [
        (
            EntityKind::Object,
            ModelRef::Name("crate_01".into()),
            [0.0; 3],
            0,
        ),
        (
            EntityKind::Vehicle,
            ModelRef::Hash(-1216765807),
            [1.5, -20.0, 0.25],
            12,
        ),
    ] {
        let entity = NetEntity {
            state: EntityState {
                handle: FIRST_HANDLE + 3,
                kind,
                model,
                position: [2510.5, -1680.25, 13.5],
                heading: 270.0,
                color: Some([9, 8, 7]),
            },
            velocity,
            owner,
            epoch: owner,
        };
        let fields = codec::entity_fields(&entity);
        assert_eq!(
            codec::read_entity(FIRST_HANDLE + 3, kind, &fields),
            Some(entity)
        );
    }
}
#[test]
fn garbage_is_refused_without_harm() {
    let mut world = World::default();
    let mut viewer = Viewer::default();
    let entity = codec::pose_fields("A", &Pose::default());
    world.put(1, Kind::Player, place(0.0), entity);
    let good = viewer.build(&world, &focus(), 50, 0).remove(0);
    let mut rng = Rng(77);
    for _ in 0..20_000 {
        let mut packet = good.clone();
        for _ in 0..=rng.below(4) {
            let at = rng.below(packet.len() as u64) as usize;
            packet[at] = rng.next() as u8;
        }
        packet.truncate(1 + rng.below(packet.len() as u64) as usize);
        let mut game = Replicas::default();
        if game.apply(&packet).is_err() {
            assert_eq!(game.iter().count(), 0);
            assert_eq!(game.ack, Ack::default());
        }
        for (id, replica) in game.iter() {
            let _ = codec::read_pose(&replica.fields);
            let _ = codec::read_entity(id, EntityKind::Object, &replica.fields);
        }
        let _ = codec::read_fields(&mut bytes::Reader(&packet));
    }
    let mut world = World::default();
    let nan = Placement {
        position: [f32::NAN, 0.0, 0.0],
        ..place(0.0)
    };
    assert!(!world.put(1, Kind::Object, nan, fields(&[1])));
    assert!(world.put(1, Kind::Object, place(0.0), fields(&[1])));
    assert!(!world.put(1, Kind::Player, place(0.0), fields(&[1])));
}
