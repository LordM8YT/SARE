# Server safety plan

How SARE servers become safer and more reliable, step by step. Each step is
one pull request that works on its own. Status as of 0.62 (December 2026).

## Where we are

Dedicated servers (`sa-server`) already have: a signed Ed25519 player
identity per server (`license:`), bounded and validated packets, event rate
limits, sandboxed client scripts, hash-checked downloads, server-decided
world state per instance, and FiveM-style ACL permissions.

Gaps: no test between separate PCs over the internet, TCP only, no
encryption, movement is client-authoritative, health/damage/weapons are not
synced, state bags stay on the server, server objects are not drawn, and
player-hosted sessions have no Lua or shared world.

## Steps, most important first

1. **Verified join and bans** (done in this PR). Dedicated servers only
   admit players who pass the identity check (`sv_requireIdentity`, on by
   default), accept nothing from a player before that, drop players who do
   not sign within 5 seconds, and refuse banned licenses (`ban`, `unban`,
   `banlist`, `bans.json`).
2. **Real internet test and a public relay.** Two PCs on different networks
   (one behind CGNAT or mobile data) join a dedicated server directly and
   through `sa-relay`; deploy one official relay. Fix what breaks. Needs
   people on real machines, so it is planned with the community.
3. **Encryption.** Encrypt every connection after the handshake with a
   standard protocol (Noise with X25519 and ChaCha20-Poly1305 via an audited
   crate), keyed to the server key players already verify. Stops snooping on
   chat and script events and stops someone in between from changing them.
4. **Server movement checks.** The server keeps each player's last
   position and refuses impossible moves: speed above the limit for walking
   or the player's car, and jumps that the server did not order (teleports,
   respawns and interior doors become server-approved). Mode per server:
   `off`, `warn` (log for admins) or `correct` (snap back), then kick after
   repeated strikes.
5. **Server-owned health, damage and weapons.** The server keeps health,
   armour and weapons. Games report hits; the server checks weapon, range,
   rate and line of sight before applying damage, with a script event that
   can cancel it (like FiveM's `weaponDamageEvent`).
6. **Finish world sync.** Replicate state bags to clients (with
   per-key write rules) and draw server objects in the game.
7. **More hardening and admin tools.** Rate limits on every message type,
   connection limits per address that understand relays, an admin log of
   joins, kicks, bans and movement strikes, and a simple admin panel.
8. **UDP transport.** Movement over an unreliable, encrypted UDP channel
   (for example QUIC) with interest management, for lower lag with many
   players.
9. **Player-hosted sessions like servers.** "Host" in the game starts an
   embedded `sa-server`, so player-hosted games get Lua, world sync and the
   same safety as dedicated servers.

Steps 3, 5 and 8 are the largest; each is a good, self-contained piece for a
contributor or a hired network programmer.
