# SARE RP server project

This is the working plan for the first community RP server built on SARE. The
chosen approach is **full RP, tested locally first, moved to a VPS only after
the local build is reliable**.

This project uses the existing **SARE RP Town** template and resources. It is
not a new framework rewrite and it is not a Qbox server. The framework is SARE
Box, with SARE RP Town's own RP resources layered on top.

## Current foundation

The repository already contains a ready-to-host RP Town setup:

- A standalone 340 × 340 m town content pack; no GTA San Andreas files are
  needed for this map.
- Character identity and appearance, persistent player records, money,
  banking, inventory, shops and owned vehicles.
- Police, EMS, mechanic, taxi and courier job resources.
- Roleplay chat commands, dispatch, fines, jail, billing, garages and a
  player/admin menu.
- A dedicated headless `sa-server` and a first-run **SARE RP Town** template.
- SQLite persistence in `server-data/db/sare.db`; resource KVP is stored
  separately in `server-data/kvp/`.

The existing template is the starting point, not proof that every feature is
already production-ready. We will verify the complete player flows locally.

## Phase 1 — Get a clean local server running

1. Download the latest SARE client and server packages from the
   [GitHub releases](https://github.com/LordM8YT/SARE/releases/latest).
2. Extract the server package into its own folder.
3. Run `start-server.cmd` and select **SARE RP Town** on first start.
4. Keep the generated `server-data/` folder intact. Do not replace it during
   updates; it contains the configuration, database, server identity and
   resource data.
5. Install the free `content/sare-rp-town` pack on every test client. The
   current server cannot distribute or enforce content packs automatically.
6. Connect from the local machine to `127.0.0.1:7777` using the launcher
   Direct Connect flow, or run:
   `sa-runtime --content sare-rp-town --join 127.0.0.1:7777`.

**Exit criteria:** the server starts without resource errors, one client can
join, the RP Town map loads, and the player reaches the intended spawn.

## Phase 2 — Verify the RP core

Test each flow with a fresh character and record the result:

- Character creation, identity card and appearance persistence.
- Spawn, reconnect and character persistence.
- Cash/bank balances, deposits, withdrawals and transfers.
- Inventory capacity, item use, giving/dropping items and shop purchases.
- Vehicle purchase, ownership, garage storage and retrieval.
- Chat ranges and commands: local chat, `/me`, `/do`, `/ooc`, `/911`.
- Resource restart and full server restart without lost player data.

**Exit criteria:** core progression and economy survive reconnects and restarts;
invalid or unauthorized actions are rejected server-side.

## Phase 3 — Verify jobs and services

- Police: duty, equipment, job vehicles, cuffs, search, fines and jail.
- EMS: duty, dispatch, treatment and billing.
- Mechanic: duty, service calls and billing. Vehicle repair/damage mechanics
  are not implemented yet, so do not advertise a full repair loop.
- Taxi: duty, job vehicle and service calls.
- Courier: pickup/loading and deliveries.

Police and EMS are whitelisted. During local testing, an admin can assign jobs
from the console with `setjob <server id> police 0` and
`setjob <server id> ambulance 0`. Taxi and mechanic can be taken at City Hall;
courier is included as an example custom job.

## Phase 4 — Multiplayer and administration

1. Connect a second local client and test player identity, chat, dispatch,
   menus, vehicles and job interactions between both clients.
2. Test disconnect/reconnect, resource restarts and server shutdown/restart.
3. Configure the owner's `identifier.license` in the ACL and verify F11/admin
   access. Do not leave temporary player-ID permissions in the final config.
4. Review logs and error handling; test backup and restore of
   `server-data/db/`, `server-data/kvp/` and `server-data/server.key`.
5. Test with a small invited group before considering any public opening.

**Exit criteria:** two or more clients can complete the essential RP loop
without crashes, data loss or critical desynchronization.

## Phase 5 — Make it our server

Only after the stock RP Town flows are verified:

- Choose the server's final name, language, rules and community identity.
- Tune starting money, paychecks, prices, job grades, item availability and
  vehicle prices in the existing shared/job configs.
- Add original buildings, interiors, locations, vehicles and RP resources.
- Improve weak gameplay loops rather than adding many half-finished features.
- Add moderation procedures, staff roles, player reporting and a clear ruleset.

Keep custom work in clearly named local resources where possible, rather than
forking core resources for every small change.

## Phase 6 — VPS deployment

Do not rent or expose a public server yet. Move to a VPS only after local
acceptance tests pass.

The RP Town guide documents a small Linux VPS baseline. Before opening it to
players, configure the server name and ACL, restrict rcon (disabled by
default), allow only the required TCP game port, prepare automated backups,
and document a restore procedure. SARE's current multiplayer transport is
unencrypted and movement is client-simulated; this is an experimental
community-server foundation, not a hardened competitive or high-security
service.

## Known platform limits to plan around

- The configured server limit is 20 players; this is not a guarantee of
  stable performance at 20 active players.
- Players must install the RP Town content pack manually.
- Network traffic is encrypted (protocol 9); anti-cheat covers speed and
  teleport reports and server-checked hits, not everything.
- Movement is client-simulated; this is not a fully authoritative world.
- Server-owned objects are drawn only in content-pack worlds (as copies of a
  world object with that name), and server vehicles currently have
  driver-seat limitations.
- The mechanic resource does not yet provide a real vehicle repair/damage API.
- SARE Box is SARE's own RP framework; Qbox is not supported.

These limits do not prevent a small private local test server. They do mean
that public launch must wait for testing and an explicit review of the risks.

## Working checklist

- [ ] Start a clean SARE RP Town server locally.
- [ ] Join with one client and verify the map/spawn.
- [ ] Complete character creation and reconnect.
- [ ] Verify money, inventory and vehicle persistence.
- [ ] Verify police, EMS, mechanic, taxi and courier flows.
- [ ] Join with a second client and test shared interactions.
- [ ] Test restart, backup and restore.
- [ ] Tune the server identity and RP economy.
- [ ] Invite a small closed test group.
- [ ] Review limitations and approve VPS deployment.
