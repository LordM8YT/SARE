# Team Create (building together in SARE Studio)

Team Create lets several people build one world at the same time, each in
their own SARE Studio, and see each other's changes live.

Status: **step 1 of 5**. The session core (`sa-editor::team`) is done and
tested; Studio does not show it yet.

| Step | What | Status |
| --- | --- | --- |
| 1 | Session core: host/join, joining gets the world, edits in one order, conflicts, ids, undo | done (no UI) |
| 2 | Studio: *Team Create* panel (Host, Join with address + code, who is in), remote edits in the viewport, world files (models, textures) downloaded on join | next |
| 3 | See each other: cameras and selections with names; an object someone has selected is locked for the others | |
| 4 | Roles (owner, builder, view only), kick, scripts and imported models shared while building | |
| 5 | Join through SARE's relay / Discover, without opening ports | |

## How it works

One editor **hosts** the world it has open; the others **join** with the
host's address (port 7790 by default, not the game's 7777) and a six-letter
join code. The host's copy is the real world: only the host saves to disk.

Every change in Studio is already a `Command` (place, delete, move, rename,
settings, ...) that knows how to undo itself (`sa-editor::history`). Team
Create sends commands, not the world:

1. A guest applies its own edit at once and sends it to the host.
2. The host applies edits in the order they arrive, checks the world is
   still valid, numbers the edit and sends it to everyone (the author too).
3. A guest keeps its own unconfirmed edits on top of the confirmed world.
   When someone else's edit arrives first, it takes its own edits back,
   applies the other edit and puts its own on top again. Everyone ends up
   with the host's order.

**Conflicts.** An edit replaces whole objects, so when two people change the
same object the later edit wins (like Roblox). An edit that no longer fits,
for example moving an object someone just deleted, is refused and taken back
on the author's screen, and Studio tells them. Step 3 adds selection locks so
this rarely happens.

**Ids.** New objects need ids nobody else picks at the same moment. The host
grants every editor a block of 100,000 ids and a new block before half is
used (`IdBlock` in `sa-scene::world_layout`). Blocks are never saved; the
world's `next_id` stays above every id, so the world opens normally alone.

**Undo.** Ctrl+Z takes back only your own edits. An undo is sent as the
inverse command, so it reaches everyone like any other edit.

**If a copy goes wrong** (a bug, or messages lost), the guest asks for a fresh
copy of the world and keeps going.

## Network and performance

- Plain TCP. Each connection has a reader and a writer thread; Studio's
  `poll` only empties a channel each frame and never waits on the network.
- Edits are small (only the objects that changed). The whole world is sent
  once, when someone joins.
- Messages are a 4-byte length plus JSON. Guests may send at most 4 MB at
  once, the host 64 MB (a whole world).
- A quiet connection pings every 5 seconds; one that is silent for 20
  seconds is closed.

## Safety

The join code is a simple check, not a password, and the connection is not
encrypted: share the code with people you trust, and use it on your LAN, a
VPN or with port 7790 forwarded only while you build. The host checks every
edit against the same rules a saved world must follow, so a guest cannot
make the world unloadable. At most 16 people per session.

## Code

- `native/crates/editor/src/team/`: `Authority` (host logic), `Replica`
  (guest logic), `Host` / `Guest` (TCP), `Wire` (messages), tests.
- `History::last_done`, `History::last_undone`, `Command::inverse` and
  `History::forget` are what Studio uses to send edits, undos and redos and
  to drop refused edits from its undo list.
