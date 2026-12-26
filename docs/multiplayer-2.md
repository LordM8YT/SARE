# SARE Multiplayer 2.0

What the multiplayer core looked like before this work, what replaces it, and
in which order. Player and hosting instructions stay in
[multiplayer.md](multiplayer.md); safety work stays in
[server-safety-plan.md](server-safety-plan.md).

## Assessment (main at e34d9c07, 0.61.0)

What works and is kept:

- `sa-net` runs off the render thread and is shared by dedicated servers,
  player-hosted games, the relay and the tools.
- Signed Ed25519 identities, X25519 + ChaCha20-Poly1305 encryption, bans,
  whitelist, join queue, routing buckets and passenger seats.
- The server already decides health, damage, world gameplay (Studio logic
  and scripts), state bags, and who may enter a server vehicle.

What limits it:

| # | Finding | Effect |
|---|---------|--------|
| 1 | Every snapshot is the full JSON pose of up to 20 players, 20 times a second, changed or not | Bandwidth grows with players squared; most bytes repeat |
| 2 | One TCP stream carries poses, events and downloads | A lost packet stops everything behind it for a resend |
| 3 | A snapshot that does not fit the 64 KiB send buffer disconnects the player | A short network dip becomes a kick |
| 4 | A script event that does not fit that buffer, or the 256-event inbox, is dropped without a trace; the server records entity updates as delivered anyway | An entity or state bag can stay wrong until it changes again |
| 5 | A broken connection ends the session: new ID, scripts restart, server vehicle and state are gone | No recovery from a Wi-Fi hiccup |
| 6 | Server entities go to everybody in the routing bucket, whatever the distance | Cost grows with world size, not with what is near |
| 7 | Entities only move when a server script moves them; there is no velocity, no owner and no migration | Creators cannot build shared moving things |
| 8 | The client chases the newest pose; packets carry no time or sequence | Jitter and loss are visible as stutter |
| 9 | Impossible movement is reported to staff but still passed on to everyone | The client decides where it is |
| 10 | Load is only tested with `sa-bots` by hand | No numbers to compare against |

## Is UDP right for SARE?

Yes, next to TCP rather than instead of it.

- **Reliable, ordered data** (join, events, state bags, downloads) stays on the
  existing TCP connection. It passes the relay and strict firewalls, and is
  already encrypted and tested.
- **Latest-only data** (poses, snapshots) moves to UDP on the same port number,
  sealed with keys from the same handshake. A lost packet is replaced by the
  next one instead of delaying it.
- If UDP does not get through (relay, firewall, only TCP forwarded) the same
  packets travel over TCP, and the game switches by itself both ways.

A QUIC library would give streams and congestion control, but brings an async
runtime and TLS certificates into a small threaded crate, and would replace a
working handshake that is bound to player identities. The protocol above needs
no new dependency.

## Design

**Compatibility.** The protocol version stays 9. `Hello` and `Welcome` gain an
optional `net2` part; when either side lacks it, both use the old messages. Old
games can join new servers and the other way round.

**Replication** (`sa-net::replication`). Everything shared is an entity: an ID,
a kind (player, vehicle, ped, object), a position for relevance and up to 15
small encoded fields. The server remembers when each field last changed and,
per player, which change that player has confirmed. A packet holds, for each
entity, only the fields changed since then, with absolute values, so any later
packet repairs a lost one and nothing is resent once confirmed. Removals
repeat until confirmed.

**Interest.** A spatial grid finds the entities near a player. They compete
for a byte budget per tick by distance and time waited: near things update
every tick, far things less often, unchanged things cost nothing. Players in
the same bucket stay known at a low rate however far away they are, so player
lists and map markers keep working.

**Authority.** The server owns every entity and hands out *simulation
ownership*: one player may move an entity until the server takes it back. Each
hand-over raises an epoch, and updates with an old epoch are ignored, so two
players can never both move the same thing. Player movement is a request: the
server checks it and can refuse it and send the player back.

**Feel.** Remote things are shown slightly in the past between two known
states on the server's clock, and carried on along their velocity for a moment
when packets are late. The local player and owned entities move at once and
are only corrected when the server disagrees.

**Reconnect.** Events are numbered and kept until confirmed. A game that loses
its connection comes back with a proof made from a secret of the old one, and
gets its ID, state and missed events back.

**Limits kept on purpose.** The server does not run the game's physics: it
checks movement against what is possible instead of simulating it again. A
player's own movement is therefore predicted locally and corrected, not
replayed from inputs.

## Where things are

| Part | Code |
| --- | --- |
| Fields, confirmation, grid, budget | `sa-net` `replication/` |
| Numbered events, resume | `sa-net` `delivery.rs` |
| UDP packets, sealing, fallback | `sa-net` `packets.rs`, `host.rs`, `client.rs` |
| Smooth playback of late and lost updates | `sa-net` `smooth.rs` |
| Entity registry, ownership, limits | `sa-server` `entities.rs` |
| Requests, interactions, natives, events | `sa-server` `networking.rs` |
| Client natives and prediction of controlled entities | `sa-lua` `client/entities.rs` |
| Drawing, carrying players, corrections | `sa-runtime` `multiplayer.rs`, `server_entities.rs`, `play_logic.rs` |

The API for resources is in [server-hosting.md](server-hosting.md#moving-controlling-and-using-entities)
and [client-scripts.md](client-scripts.md#entities-and-control); the example
is `[examples]/sare_networking`.

## Measured

@@RESULTS@@
