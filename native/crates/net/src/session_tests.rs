//! Whole sessions: real sockets, several players, and bad connections.
use super::*;
use conditioner::{Conditioner, Link};
use entities::{EntityKind, EntityState, ModelRef, NetEntity, FIRST_HANDLE};
use replication::Placement;

const LIMIT: Duration = Duration::from_secs(20);

fn server() -> Session {
    let address = "127.0.0.1:0".parse().unwrap();
    Session::dedicated_resources(address, "Server", resources::Share::default()).unwrap()
}
fn until(what: &str, mut done: impl FnMut() -> bool) {
    let end = Instant::now() + LIMIT;
    while !done() {
        assert!(Instant::now() < end, "timed out: {what}");
        thread::sleep(Duration::from_millis(5));
    }
}
fn report(session: &Session) -> Report {
    session.report.lock().unwrap().clone()
}
fn at(x: f32) -> Pose {
    Pose {
        position: [x, 0.0, 0.0],
        ..Pose::default()
    }
}
fn joined(session: &Session) -> bool {
    let r = report(session);
    r.connected && !r.reconnecting
}
fn sees(session: &Session, name: &str) -> Option<Pose> {
    let peers = report(session).peers;
    peers.into_iter().find(|p| p.name == name).map(|p| p.pose)
}
fn crate_at(handle: u32, x: f32) -> (NetEntity, Placement) {
    let state = EntityState {
        handle: FIRST_HANDLE + handle,
        kind: EntityKind::Object,
        model: ModelRef::Name("crate".into()),
        position: [x, 0.0, 0.0],
        heading: 0.0,
        color: None,
    };
    let place = Placement {
        bucket: 0,
        position: [x, 0.0, 0.0],
        range: 300.0,
        everywhere: false,
    };
    let entity = NetEntity {
        state,
        velocity: [0.0; 3],
        owner: 0,
        epoch: 0,
    };
    (entity, place)
}

#[test]
fn old_and_new_games_play_together_and_new_ones_use_udp() {
    let server = server();
    let new = Session::join(server.address, "New").unwrap();
    let old = Session::join_as_older_game(server.address, "Old").unwrap();
    until("both see each other over the best path", || {
        new.update(at(3.0));
        old.update(at(7.0));
        sees(&new, "Old").is_some_and(|p| p.position[0] == 7.0)
            && sees(&old, "New").is_some_and(|p| p.position[0] == 3.0)
            && report(&new).quality.udp
    });
    assert!(report(&new).entities.is_some() && report(&old).entities.is_none());
    let id = |s: &Session| report(s).local_id;
    assert!(server.replicates_to(id(&new)) && !server.replicates_to(id(&old)));
    // Leaving on purpose is not a broken connection.
    drop(new);
    until("the player left", || report(&server).peers.len() == 1);
    assert!(server.take_link_changes().is_empty());
}
#[test]
fn blocked_udp_falls_back_to_tcp_and_returns() {
    let server = server();
    let link = Conditioner::start(server.address, Link::PERFECT).unwrap();
    link.block_udp(true);
    let a = Session::join(link.address(), "A").unwrap();
    let mut x = 0.0;
    let mut moving = |udp: bool| {
        until("moves arrive over the wanted path", || {
            x += 0.5;
            a.update(at(x));
            thread::sleep(Duration::from_millis(20));
            report(&a).quality.udp == udp
                && joined(&a)
                && sees(&server, "A")
                    .is_some_and(|p| p.position[0] > 5.0 && x - p.position[0] < 6.0)
        });
    };
    moving(false);
    link.block_udp(false);
    moving(true);
    link.block_udp(true);
    moving(false);
}
#[test]
fn a_broken_connection_comes_back_with_everything_it_missed() {
    let server = server();
    let link = Conditioner::start(server.address, Link::PERFECT).unwrap();
    let a = Session::join(link.address(), "A").unwrap();
    let b = Session::join(server.address, "B").unwrap();
    until("joined", || {
        a.update(at(1.0));
        b.update(at(2.0));
        joined(&a) && joined(&b) && !link.traffic().is_empty()
    });
    let id = report(&a).local_id;
    server.set_routing_bucket(id, 3);
    let (entity, place) = crate_at(0, 5.0);
    server.put_entity(entity, Placement { bucket: 3, ..place });
    let entities = |s: &Session| report(s).entities.map_or(0, |e| e.len());
    until("the crate arrives", || entities(&a) == 1);
    let mut got = Vec::new();
    for round in 0..3 {
        link.set_down(true);
        until("both sides notice", || {
            report(&a).reconnecting && server.take_link_changes() == [(id, LinkChange::Lost)]
        });
        // The session goes on meanwhile, for both.
        assert!(report(&a).connected && report(&server).peers.len() == 2);
        assert!(sees(&b, "A").is_none(), "other bucket");
        server
            .trigger(Some(id), "missed", &format!("[{round}]"))
            .unwrap();
        a.trigger(None, "said", &format!("[{round}]")).unwrap();
        let (entity, place) = crate_at(round + 1, 6.0);
        server.put_entity(entity, Placement { bucket: 3, ..place });
        server.remove_entity(FIRST_HANDLE + round);
        thread::sleep(Duration::from_millis(100));
        link.set_down(false);
        until("back", || joined(&a));
        assert_eq!(report(&a).local_id, id);
        assert_eq!(server.routing_bucket(id), 3);
        until("the server heard", || {
            got.extend(server.events());
            got.len() == round as usize + 1
        });
        until("the world is right again", || {
            report(&a)
                .entities
                .is_some_and(|e| e.len() == 1 && e[0].0.state.handle == FIRST_HANDLE + round + 1)
        });
        until("both told", || {
            server.take_link_changes() == [(id, LinkChange::Back)]
        });
    }
    let said: Vec<String> = got.into_iter().map(|e| e.payload).collect();
    assert_eq!(said, ["[0]", "[1]", "[2]"]);
    let missed: Vec<String> = a.events().into_iter().map(|e| e.payload).collect();
    assert_eq!(missed, ["[0]", "[1]", "[2]"]);
}
#[test]
fn a_place_is_kept_only_for_its_player_and_only_for_a_while() {
    let server = server();
    server.set_reconnect_grace(1);
    let link = Conditioner::start(server.address, Link::PERFECT).unwrap();
    let a = Session::join(link.address(), "A").unwrap();
    until("joined", || joined(&a) && report(&server).peers.len() == 1);
    let id = report(&a).local_id;
    link.set_down(true);
    // Somebody else asks for the place.
    let kx = secure::Exchange::generate().public_hex();
    let mut thief = Wire::new(TcpStream::connect(server.address).unwrap()).unwrap();
    thief
        .queue(&Message::Hello {
            version: VERSION,
            name: "Thief".into(),
            resources: None,
            nonce: None,
            traffic: false,
            kx: kx.clone(),
            net2: Some(packets::Offer {
                voice: false,
                resume: Some(packets::Resume {
                    id,
                    proof: delivery::resume_proof("guess", id, &kx),
                    received: 0,
                }),
            }),
        })
        .unwrap();
    let mut refused = false;
    until("the thief is refused", || {
        let _ = thief.flush();
        refused |= matches!(thief.read().as_deref(), Ok([Message::Reject(r)]) if r == SESSION_OVER);
        refused
    });
    until("the place is given up", || report(&server).peers.is_empty());
    until("the game gives up too", || !report(&a).connected);
}
#[test]
fn kicked_players_and_closed_servers_do_not_reconnect() {
    let server = server();
    let a = Session::join(server.address, "A").unwrap();
    let b = Session::join(server.address, "B").unwrap();
    until("joined", || joined(&a) && joined(&b));
    server.drop_player(report(&a).local_id, "Kicked: test");
    until("kicked", || report(&a).status.contains("Kicked: test"));
    assert!(!report(&a).connected);
    drop(server);
    until("closed", || report(&b).status == "Host disconnected");
}
/// Bursts far beyond every buffer arrive complete and in order, also on a
/// slow line and for games that do not confirm.
#[test]
fn no_event_is_lost_when_a_line_is_slower_than_the_server() {
    let server = server();
    let slow = Link {
        ping_ms: 60,
        bandwidth: 600_000,
        ..Link::PERFECT
    };
    let link = Conditioner::start(server.address, slow).unwrap();
    let new = Session::join(link.address(), "New").unwrap();
    let old = Session::join_as_older_game(link.address(), "Old").unwrap();
    until("joined", || {
        old.update(at(0.0));
        joined(&new) && joined(&old)
    });
    let text = "x".repeat(1000);
    let count = 1500;
    for i in 0..count {
        until("room", || {
            server
                .trigger(None, "burst", &format!("[{i},\"{text}\"]"))
                .is_ok()
        });
    }
    let (mut a, mut b) = (Vec::new(), Vec::new());
    until("every event", || {
        a.extend(new.events());
        b.extend(old.events());
        a.len() == count && b.len() == count
    });
    for list in [a, b] {
        for (i, event) in list.iter().enumerate() {
            assert!(event.payload.starts_with(&format!("[{i},")));
        }
    }
    assert!(joined(&new) && joined(&old));
}
/// Players and entities stay in step over connections with ping, jitter,
/// loss and little bandwidth.
#[test]
fn everybody_converges_on_bad_connections() {
    let server = server();
    for i in 0..40 {
        let (entity, place) = crate_at(i, i as f32 * 5.0);
        server.put_entity(entity, place);
    }
    let links: Vec<Conditioner> = Link::PRESETS
        .iter()
        .map(|(_, link)| Conditioner::start(server.address, *link).unwrap())
        .collect();
    let games: Vec<Session> = links
        .iter()
        .enumerate()
        .map(|(i, link)| Session::join(link.address(), &format!("P{i}")).unwrap())
        .collect();
    until("joined", || {
        for (i, game) in games.iter().enumerate() {
            game.update(at(i as f32));
        }
        games.iter().all(joined)
    });
    let start = Instant::now();
    while start.elapsed() < Duration::from_secs(5) {
        let t = start.elapsed().as_secs_f32();
        for (i, game) in games.iter().enumerate() {
            game.update(at(i as f32 + t * 5.0));
        }
        for i in 0..40 {
            let (mut entity, mut place) = crate_at(i, i as f32 * 5.0 + t);
            entity.velocity = [1.0, 0.0, 0.0];
            place.position = entity.state.position;
            server.put_entity(entity, place);
        }
        thread::sleep(Duration::from_millis(25));
    }
    for i in 0..40 {
        let (entity, place) = crate_at(i, 100.0 + i as f32);
        server.put_entity(entity, place);
    }
    until("all the same", || {
        for (i, game) in games.iter().enumerate() {
            game.update(at(50.0 + i as f32));
        }
        games.iter().all(|game| {
            let r = report(game);
            r.peers.len() == games.len()
                && (0..games.len()).all(|i| {
                    sees(game, &format!("P{i}")).is_some_and(|p| p.position[0] == 50.0 + i as f32)
                })
                && r.entities.is_some_and(|e| {
                    e.len() == 40
                        && e.iter().enumerate().all(|(i, (e, _))| {
                            e.state.position[0] == 100.0 + i as f32 && e.velocity == [0.0; 3]
                        })
                })
        })
    });
}
#[test]
fn enforced_movement_sends_cheaters_back_and_lets_the_server_move_them() {
    let server = server();
    server.set_movement_checks(true);
    server.set_movement_enforced(true);
    server.set_safe_places(vec![[-4000.0, 0.0, 0.0]]);
    let a = Session::join(server.address, "A").unwrap();
    until("joined", || {
        a.update(at(0.0));
        joined(&a) && sees(&server, "A").is_some()
    });
    // Speed hack: 100 m/s on foot is refused within seconds.
    let start = Instant::now();
    let mut farthest = 0.0_f32;
    until("corrected", || {
        a.update(at(start.elapsed().as_secs_f32() * 100.0));
        farthest = farthest.max(sees(&server, "A").unwrap().position[0]);
        report(&a).correction.is_some()
    });
    let back = report(&a).correction.unwrap();
    assert!(back.position[0] < 20.0, "{back:?}");
    // Until the game goes back, nothing it says counts.
    for _ in 0..20 {
        a.update(at(5000.0));
        thread::sleep(Duration::from_millis(10));
    }
    assert_eq!(sees(&server, "A").unwrap().position, back.position);
    a.update(Pose {
        position: back.position,
        ..Pose::default()
    });
    a.corrected(back.number);
    thread::sleep(Duration::from_millis(200));
    a.update(at(back.position[0] + 1.0));
    until("moving on", || {
        sees(&server, "A").unwrap().position[0] == back.position[0] + 1.0
    });
    assert!(!server.take_movement_strikes().is_empty());
    // Moved by the server, and walking to a spawn point, are fine.
    server.approve_teleport(report(&a).local_id, None);
    a.update(at(3000.0));
    until("server teleport", || {
        sees(&server, "A").unwrap().position[0] == 3000.0
    });
}
#[test]
fn packets_for_the_console_reach_the_server_and_nothing_answers_strangers() {
    let server = server();
    assert!(server.has_udp());
    let stranger = UdpSocket::bind("127.0.0.1:0").unwrap();
    stranger
        .set_read_timeout(Some(Duration::from_millis(200)))
        .unwrap();
    let mut buffer = [0; 64];
    stranger.send_to(&[0x53; 60], server.address).unwrap();
    stranger.send_to(b"hello", server.address).unwrap();
    assert!(stranger.recv_from(&mut buffer).is_err());
    stranger
        .send_to(b"\xff\xff\xff\xffrcon x status", server.address)
        .unwrap();
    let mut strays = Vec::new();
    until("rcon", || {
        strays = server.take_stray_packets();
        !strays.is_empty()
    });
    assert_eq!(strays[0].0, stranger.local_addr().unwrap());
    assert!(server.send_packet(strays[0].0, b"\xff\xff\xff\xffprint ok"));
    assert!(stranger.recv_from(&mut buffer).is_ok());
}
/// Whether `to` hears `from` say something within a moment.
fn hears(from: &Session, to: &Session, range: f32, word: &[u8]) -> bool {
    let (mouth, ear) = (from.voice(), to.voice());
    ear.heard();
    for _ in 0..25 {
        mouth.say(range, word.to_vec());
        thread::sleep(Duration::from_millis(20));
        if ear.heard().iter().any(|f| f.opus == word) {
            return true;
        }
    }
    false
}
#[test]
fn voices_reach_who_is_near_over_udp_and_tcp() {
    let host = Session::host("127.0.0.1:0".parse().unwrap(), "Host").unwrap();
    let link = Conditioner::start(host.address, Link::PERFECT).unwrap();
    link.block_udp(true);
    let near = Session::join(host.address, "Near").unwrap();
    let slow = Session::join(link.address(), "Tcp").unwrap();
    let far = Session::join(host.address, "Far").unwrap();
    let old = Session::join_as_older_game(host.address, "Old").unwrap();
    until("everybody is there, by UDP or without", || {
        host.update(at(0.0));
        near.update(at(5.0));
        slow.update(at(6.0));
        far.update(at(40.0));
        old.update(at(7.0));
        report(&host).peers.len() == 5
            && report(&near).quality.udp
            && [&near, &slow, &far]
                .iter()
                .all(|s| sees(s, "Old").is_some())
    });
    assert_eq!(report(&near).voice_range, voice::DEFAULT_RANGE);
    assert!(hears(&near, &slow, 10.0, b"one"));
    assert!(hears(&slow, &near, 10.0, b"two"));
    assert!(hears(&near, &host, 10.0, b"three"));
    assert!(hears(&host, &near, 10.0, b"four"));
    // Too far, also for a game that says it shouts, and too quiet.
    assert!(!hears(&near, &far, 120.0, b"five"));
    assert!(!hears(&near, &slow, 0.5, b"six"));
    let id = report(&near).local_id;
    let heard = {
        near.voice().say(3.5, b"seven".to_vec());
        let ear = slow.voice();
        let mut heard = Vec::new();
        until("the frame comes with who and how far", || {
            heard.extend(ear.heard());
            heard.iter().any(|f| f.opus == b"seven")
        });
        heard.pop().unwrap()
    };
    assert_eq!((heard.from, heard.range), (id, 3.5));
    host.set_voice_muted(id, true);
    assert!(host.voice_muted(id) && !hears(&near, &slow, 10.0, b"eight"));
    host.set_voice_muted(id, false);
    host.set_routing_bucket(id, 4);
    assert!(!hears(&near, &slow, 10.0, b"nine"));
    host.set_routing_bucket(id, 0);
    assert!(hears(&near, &slow, 10.0, b"ten"));
    host.set_voice_range(0.0);
    assert!(!hears(&near, &slow, 10.0, b"eleven"));
    // Nobody was thrown out over any of it.
    assert_eq!(report(&host).peers.len(), 5);
}
#[test]
fn scripts_choose_who_hears_and_a_new_connection_remembers() {
    let server = server();
    let link = Conditioner::start(server.address, Link::PERFECT).unwrap();
    let a = Session::join(server.address, "A").unwrap();
    let b = Session::join(link.address(), "B").unwrap();
    let c = Session::join(server.address, "C").unwrap();
    until("joined", || {
        a.update(at(0.0));
        b.update(at(400.0));
        c.update(at(1.0));
        [&a, &b, &c].iter().all(|s| sees(s, "C").is_some())
    });
    let targets = |channel, channels: &[u32], players: &[u32]| voice::Targets {
        chosen: true,
        channel,
        channels: channels.iter().copied().collect(),
        players: players.iter().copied().collect(),
    };
    let (a_id, b_id) = (report(&a).local_id, report(&b).local_id);
    b.set_voice_targets(targets(2, &[], &[]));
    a.set_voice_targets(targets(1, &[], &[b_id]));
    let both = HashMap::from([(a_id, 1), (b_id, 2)]);
    until("everybody knows the channels", || {
        [&a, &b, &c].iter().all(|s| s.voice_channels() == both)
    });
    // A radio reaches far, and only those chosen.
    assert!(hears(&a, &b, 2.0, b"one") && !hears(&a, &c, 2.0, b"two"));
    a.set_voice_targets(targets(1, &[2], &[]));
    assert!(hears(&a, &b, 2.0, b"three"));
    link.set_down(true);
    until("the connection breaks", || report(&b).reconnecting);
    b.set_voice_targets(targets(3, &[], &[a_id]));
    link.set_down(false);
    until("it is back and tells its new channel", || {
        joined(&b) && a.voice_channels().get(&b_id) == Some(&3)
    });
    until("and it knows the others'", || {
        b.voice_channels().get(&a_id) == Some(&1)
    });
    assert!(!hears(&a, &b, 2.0, b"four") && hears(&b, &a, 2.0, b"five"));
    a.set_voice_targets(voice::Targets::default());
    until("no script chooses any more", || {
        !c.voice_channels().contains_key(&a_id)
    });
    assert!(hears(&a, &c, 2.0, b"six"));
}
