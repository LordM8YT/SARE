# Community lists

This folder holds the two public lists SARE Client reads: servers
(`servers.json`) and shared worlds (`worlds.json`). Both are changed with a
pull request.

## Servers

`servers.json` is the public server list SARE Client shows under **Servers**.
The client downloads it from this repository, then asks every listed server
itself for its name, player count, world and protocol version. Nothing here is
typed in by hand except the name, address and an optional description, so the
numbers players see are always the server's own.

### Add your server

1. Run `sa-server` on a machine players can reach: a public IP or DNS name and
   TCP port 7777 (or your `endpoint_add_tcp` port) open in the firewall and
   router. See [server hosting](../docs/server-hosting.md).
2. Open a pull request that adds one entry to `servers`:

   ```json
   {
     "name": "Grove Street RP",
     "address": "play.example.org:7777",
     "description": "Roleplay, English, whitelist-free",
     "website": "https://example.org"
   }
   ```

   - `name`: up to 48 characters.
   - `address`: `host:port`; the host may be an IP or a DNS name.
   - `description` (optional): up to 200 characters.
   - `website` (optional): an `https://` link, up to 200 characters.
3. A maintainer merges it when the server answers. Servers that stay offline
   for a long time are removed again.

Test your entry before the pull request: save a copy of the list and start the
client with `SARE_SERVER_LIST=/path/to/servers.json`.

### Rules

- SARE is free: no paid access, paid perks, donations or sponsorships.
- No servers that use Rockstar or GTA logos or branding.
- One entry per server address.

Entries that break these rules, or that the client rejects (bad address, name
too long, `http://` website), are left out.

## Worlds

`worlds.json` lists worlds (content packs) anyone can install from
**Discover › From the community** with one click. SARE Client downloads the
ZIP, checks its size and SHA-256 against the list, checks the world's
`content.json`, and puts it in the player's `content/` folder. A world the
player made or copied in themselves with the same id is never replaced; a
newer catalog version replaces an older catalog install.

Worlds published from SARE Studio are listed in Discover too, from a
separate catalog the SARE directory keeps (see
[Publish to Discover](../docs/sare-directory.md#publish-to-discover)). This
file is for worlds shared by hand.

### Share your world

In SARE Studio, *Workspace › Sharing › Export world* does steps 1 and 3
for you: it makes the ZIP, its size and SHA-256, and copies the entry below
with only the download link left to fill in.

1. Zip the world folder (the folder with `content.json`; the ZIP may hold the
   folder itself or its contents). Up to 256 MiB as a ZIP, 512 MiB and 4096
   files unpacked.
2. Upload the ZIP somewhere that serves it over `https://` without a login,
   for example as a file on a GitHub release of your own repository.
3. Get its size in bytes and SHA-256 (`sha256sum world.zip` on Linux and
   macOS, `Get-FileHash world.zip` in PowerShell).
4. Open a pull request that adds an entry:

   ```json
   {
     "id": "hill-race",
     "name": "Hill Race",
     "author": "Your name",
     "description": "A short downhill race with jumps.",
     "version": "1.0.0",
     "license": "CC-BY-4.0",
     "download": "https://github.com/you/hill-race/releases/download/v1.0.0/hill-race.zip",
     "sha256": "…64 hex digits…",
     "bytes": 4200000
   }
   ```

   Optional age metadata can be added to the entry:

   ```json
   {
     "age_rating": 16,
     "content_descriptors": ["violence", "bad-language", "user-interaction"]
   }
   ```

   `age_rating` accepts 3, 7, 12, 16 or 18. Descriptors accept
   `violence`, `fear`, `bad-language`, `sex-nudity`, `drugs`,
   `gambling`, `discrimination`, `user-interaction` and
   `in-game-purchases`. The client shows an explicit **Not yet rated**
   label when the field is missing. These are creator-declared SARE age
   bands aligned with PEGI, not official PEGI classifications or certificates.

   `id` must match the `id` in the world's `content.json`. For an update,
   change `version`, `download`, `sha256` and `bytes` together.

   An update that needs a newer SARE goes in `newer` instead, beside the old
   values. Older clients keep offering the version they can run:

   ```json
   "newer": {
     "sare": "0.94.0",
     "version": "2.0.0",
     "download": "https://…",
     "sha256": "…64 hex digits…",
     "bytes": 4200000
   }
   ```

Worlds follow the same rules as servers, and must not contain files from
Rockstar games or anything you do not have the right to share.

### Priced worlds (SARE Marketplace preview)

An entry may carry a price in real money, including VAT, in minor units
(øre or cents), for one or more of NOK, EUR and USD
([marketplace plan](../docs/MARKETPLACE.md)):

```json
{
  "id": "harbour-rp",
  "name": "Harbour RP",
  "author": "Your name",
  "description": "A small RP town with a harbour.",
  "version": "1.0.0",
  "license": "SARE Standard",
  "price": { "nok": 4900, "eur": 449, "usd": 499 },
  "previews": ["https://…/shot-1.png"]
}
```

Prices must be 10–2,000 kr, or €1–€200 and $1–$200. Up to four `previews`
(`https://`). Nothing can be bought yet: SARE Client shows the price and a
disabled **Coming soon** button and never downloads the world. A priced
entry must **not** have `download`, `sha256` or `bytes`, so clients from
before this change (which need them) leave it out instead of installing it.
`kind` is `world` (the default); `asset` and `script` are for later
marketplace steps and are not listed yet.

### Featured

The top-level `featured` list picks worlds by hand for the **Featured**
shelf at the top of Discover, in that order (up to 12):

```json
{
  "version": 1,
  "featured": ["hill-race", "harbour-town"],
  "worlds": [ … ]
}
```

An id may name a world in this file or one published from SARE Studio. Ids
with no world are skipped. Only maintainers change `featured`, in a pull
request of its own: a person plays the world first and checks that it works,
looks finished and is not a pile of generated filler. Featured worlds are
not shown a second time under *From the community*. Clients older than this
list ignore it.
