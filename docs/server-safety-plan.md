# Safe and fun servers plan

How SARE servers become safe for the community and fun to play on, step by
step. Each step is one pull request that works on its own. Status as of
0.62 (December 2026).

## Where we are

Dedicated servers (`sa-server`) already have: a signed Ed25519 player
identity per server (`license:`), bounded and validated packets, event rate
limits, sandboxed client scripts, hash-checked downloads, server-decided
world state per instance, FiveM-style ACL permissions, and an in-game
`/admin` menu in SARE Box and RP servers (`sarebox_admin`).

Gaps: no test between separate PCs over the internet, TCP only, no
encryption, movement is client-authoritative, health/damage/weapons are not
synced, state bags stay on the server, server objects are not drawn, no
web admin panel, and player-hosted sessions have no Lua or
shared world.

## Steps, most important first

### Protect players

1. **Verified join and bans** (done). Dedicated servers only admit players
   who pass the identity check (`sv_requireIdentity`, on by default), accept
   nothing from a player before that, drop players who do not sign within 5
   seconds, and refuse banned licenses (`ban`, `unban`, `banlist`,
   `bans.json`).
2. **Moderation basics** (done). `[system]/moderation` on every server:
   `/report` for players with staff notified at once, `/reports`,
   `/closereport`, `/mute` and `/unmute` by license, `/warn`, `/warnings`
   and `/modlog`.
3. **Admin panel, txAdmin-style but built in** (done). A web panel served by
   `sa-server` (local or behind a password): live player list with kick,
   ban, mute and warn, reports, the moderation log, the console, resource
   restarts, and restarts with chat warnings (`restart_in`). Every server
   also gets an in-game `/staff` menu (Home) with reports and moderation.
4. **Player-side safety in the client** (done). `/players` lists IDs,
   `/block <id>` and `/unblock <id>` hide a player's chat just for you this
   session (chat messages now carry their `sender`), and `/chatfilter` hides
   swear words (saved in settings).

### Stop cheating

5. **Real internet test and a public relay.** Two PCs on different networks
   (one behind CGNAT or mobile data) join directly and through `sa-relay`;
   deploy one official relay. Needs people on real machines.
   *Tool done:* **Test connection** in SARE Client (and
   `sa-bots <address> --check`) checks port, server, encrypted join and
   ping. The test itself and the official relay still need people.
6. **Encryption.** Encrypt every connection after the handshake with a
   standard protocol (Noise with X25519 and ChaCha20-Poly1305 via an audited
   crate), keyed to the server key players already verify.
   *Done (protocol 9):* X25519 + ChaCha20-Poly1305 (dalek and RustCrypto
   crates) per connection, both keys signed by the server key. Not full
   Noise; worth an outside review before big public servers.
7. **Server-only spawning and movement checks.** Speed checks done:
   `sv_movementChecks warn|kick|off` catches sustained speed above 25 m/s on
   foot or 110 m/s in a car, logs it, tells staff and (in `kick`) kicks after
   3 strikes in 2 minutes. *Done too:* `sv_entityLockdown strict` stops
   clients sharing traffic cars, and jumps the server did not order
   (`SetEntityCoords` approves them; interior changes and the first 20 s
   after joining are fine) are reported to staff as possible teleport hacks.
   Teleports are not kicked until respawns are known to the server (step 8).
8. **Server-owned health, damage and weapons.** Games report hits; the
   server checks weapon, range, rate and line of sight before applying
   damage, with a script event that can cancel it.
   *Done:* the server keeps health; `__sare:hit` reports are checked for
   range, fire rate, both alive and same bucket, damage comes from the
   server's own weapon table, `weaponDamageEvent` can cancel, deaths raise
   `baseevents:onPlayerKilled`, and `sv_respawnTime` revives. *Later:* line
   of sight (the server has no world collision yet), weapons owned by the
   server (giving/taking guns), and kicking for teleports now that respawns
   are known.

### Make it fun

9. **Proximity voice chat** (done). Talk to players nearby
   (`sv_voiceRange`), with radio channels and calls for scripts
   (`pma-voice` runs unchanged), muted by `/mute` too.
10. **Join queue, whitelist and Discord.** A queue when the server is full
    with priority for staff and supporters, whitelist by license or Discord
    role, `discord:` identifiers and "Playing on <server>" status.
    *Done:* `sv_queueSize` (first come, first served) and `sv_whitelist`
    with `whitelist.json`, and Discord "Playing on <server>" status (the
    game talks to the local Discord app; Settings > Interface > Discord
    status). *Later:* queue priority, `discord:` identifiers and roles.
11. **Finish world sync.** State bags replicated to clients, server objects
    drawn, and entity ownership (the server picks who simulates each car or
    NPC and moves it when they leave).
    *Done:* replicated bags reach games (`GlobalState`, `LocalPlayer.state`,
    `Player(id).state`, `Entity(h).state`, change handlers; late joiners get
    a snapshot), and server objects are drawn and solid in content-pack
    worlds. *Later:* entity ownership/migration, and objects by model file
    outside packs.
12. **Server cards.** Banner, tags, language and rules shown in the server
    list, so good servers stand out.
    *Done:* description, tags (searchable), language, rules and a Discord
    invite from convars, shown in the launcher. *Later:* banner images.
13. **UDP transport.** Movement over an unreliable, encrypted channel (for
    example QUIC) with interest management, for lower lag.
    *Done:* see [Multiplayer 2.0](multiplayer-2.md) (own UDP channel, not
    QUIC), with reconnecting, entity control, checked interactions and
    `sv_movementChecks enforce`.
14. **Player-hosted games like servers.** "Host" in the game starts an
    embedded `sa-server`, so player-hosted games get Lua, world sync,
    moderation and the same safety.

Steps 6, 8, 9 and 13 are the largest; each is a good, self-contained piece
for a contributor or a hired network programmer.
