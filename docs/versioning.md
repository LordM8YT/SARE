# SARE versions and releases

SARE uses [Semantic Versioning](https://semver.org): `MAJOR.MINOR.PATCH`. The
number tells players and creators what a release means for them. It does not
count commits.

## What each number means

| Step | When | Example |
|---|---|---|
| PATCH | Bug and crash fixes, stability, small speed-ups, fixed regressions | 0.99.0 → 0.99.1 |
| MINOR | New features, new APIs, significant improvements | 0.99.0 → 0.100.0 |
| MAJOR | Broken APIs, big changes of architecture, substantial migration | 0.99.0 → 1.0.0 |

After 0.99 comes 0.100: the parts are whole numbers, not decimals.

SARE is before 1.0, so MAJOR stays 0. Until 1.0, a change that breaks something
raises MINOR, never only PATCH, and its release notes say so under **Breaking
changes**. Going to 1.0.0 is a decision of its own.

Changes that only touch documentation, tests, tools or CI need no release.

## Version, build, tag and release

| | Example | What it is for |
|---|---|---|
| Product version | `0.100.0` | What players and creators talk about. Set once, in `native/Cargo.toml`. |
| Build | `f8978f94f2f0` | The exact source commit. Every push to `main` makes a build. |
| Version tag | `v0.100.0` | Fixed name for the commit that was released. Never moved or deleted. |
| Update tag | `client-<full commit>` | The tag of the GitHub release. Installed copies need it, see below. |
| GitHub release | "SARE 0.100.0" | Notes and downloads. One for each product version. |

**Do not rename the update tag.** Every installed client and server accepts
only releases tagged `client-<commit>` and reads the commit from the tag. A
release tagged only `v0.99.1` would leave all of them unable to update. For the
same reason, a new field in `sare-build.json` or a new kind of file in the
packages needs care: older updaters refuse what they do not know.

Releases from before this policy (up to 0.99.1) were made for every push, so
several share one version. They stay as they are. Tell them apart by commit.

### Which build do I have?

- Client: Help → About SARE, or point at the version at the bottom of the window.
- Studio: point at the version in the status bar.
- Game log: the first line of `sare-runtime.log`.
- Server: `sa-server --version`, the start of the console, or the front page of the admin panel.
- Any package: `commit` in `sare-build.json`.

## One version for all of SARE

The client, SARE Studio, the launcher, the dedicated server, the relay and the
creator bridge (`sa-mcp`) are built from one commit and share one version.

These have numbers of their own, because they change at another pace:

| Number | Where | Changes when |
|---|---|---|
| Network protocol | `VERSION` in `native/crates/net/src/lib.rs` | Older and newer programs can no longer talk |
| World layout format | `VERSION` in `native/crates/scene/src/world_layout.rs` | The file format changes; older files are migrated |
| Interior format | `VERSION` in `native/crates/editor/src/interior.rs` | The file format changes |
| Worlds and resources | `content.json`, `fxmanifest.lua` | Their makers decide |

## Compatibility

### Players and servers

A player can join a server when both have the same **network protocol**. The
product versions may differ. If the protocols differ, the client says which
side needs the update.

| Protocol | SARE versions |
|---|---|
| 9 | 0.62.0 and newer, and builds of 0.61.0 from 18 December 2026 |
| 8 | Earlier builds from 10 October 2026, up to and including most builds of 0.61.0 |

A new protocol is a breaking change. Update this table with it.

A server can still need a newer client without a new protocol, for example for
a world larger than older clients accept. Release notes say so.

### Resources

Ask for the lowest SARE version that has what you use, in `fxmanifest.lua`:

```lua
dependency '/sare:0.99'
```

An older server does not start the resource and says why. `0.99` means 0.99.0
or newer, and 0.100.0 counts as newer. The check is made by the server.

There is no upper limit to set. Before you update a server, look for
**Breaking changes** in the release notes of the versions in between.

### Worlds

In the Discover catalogue, `newer.sare` holds back an update from clients that
are too old for it, and they keep the version they can run. See
[Share your world](../community/README.md).

### What we promise creators

- An API is not removed or changed in a way that breaks resources or worlds without a line under **Breaking changes** that says what to do instead.
- Where we can, the old way keeps working next to the new one for a while, and the notes say which release will drop it.
- A PATCH release never breaks a resource or a world on purpose. If one does, it is a bug: please report it.

## For contributors

**In a normal pull request**, leave the version alone. If players, server owners
or creators will notice the change, add a line under `Unreleased:` at the top of
[client-release-notes.md](client-release-notes.md). Start the line with
`- **Breaking:**` if it breaks something, and say what to do about it.

```
Unreleased:
- Fixed doors that closed on the player.
- **Breaking:** `SetDoor` takes a door name instead of a number. Use `GetDoorName(number)`.
```

**To release**, make a pull request that only sets the version:

```
python tools/release.py prepare patch --title "Doors that behave"
```

Use `minor` or `major` by the table above. The command moves everything under
`Unreleased` to the new version and updates `native/Cargo.toml` and
`native/Cargo.lock`. Read the notes through before you merge.

After the merge, CI tests and packages that build, publishes "SARE 0.99.1" and
tags it `v0.99.1`. Mac packages are added later. If the build fails, nothing is
published; fix it on `main`, and the next good build becomes the release.

### What CI stops

| Mistake | What happens |
|---|---|
| Version skips a step or goes down | The `version` check fails |
| Version raised without release notes | The `version` check fails |
| A PATCH with a breaking change in its notes | The `version` check fails |
| New network protocol without a breaking note | The `version` check fails |
| `Cargo.lock` and `Cargo.toml` disagree | The `version` check fails |
| Push to `main` without a new version | Built and tested, not published |
| A version that is released already | Not published again |
| A build older than the latest release | Publishing fails |

A build that was not released can be downloaded from its run under
[Actions](https://github.com/LordM8YT/SARE/actions) for as long as GitHub keeps it.

Never edit the notes of a released version to say something else, and never
delete or move a tag. If a release is bad, release the next PATCH.
