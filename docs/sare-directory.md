# SARE directory: friends, online status and publishing worlds

`sa-directory` is the small service behind **Friends** in SARE Client. It is
part of SARE (`native/crates/net/src/directory.rs`), open source like the rest,
and anyone can run one. The client uses the official directory
(`https://sare-directory.onrender.com`, on Render's Starter plan) unless the
player sets another under **Settings › Friends**, or `SARE_DIRECTORY`.

## How it works

- **No accounts, no passwords, no e-mail.** A player's SARE ID is an Ed25519
  key derived from the secret SARE already keeps in `identity.key`. Its friend
  code (`ABCD-EFGH-JKLM`) is a short hash of the public key. The SARE ID is
  separate from the license a player has on each server, and servers never
  see it.
- About once a minute, an open SARE Client sends a **signed heartbeat**: name,
  what it is playing (world, and the server address if it joined one by IP)
  and the friend codes it has added.
- The directory answers with the friends who are online **and have added the
  player back**. Adding a stranger's code shows nothing until they add yours.
- It also tells a player **who added them** (`added_by`), so SARE Client can
  show a notice with *Add back* and *Ignore*. Whoever adds a code shows their
  own name and code to that player, but not whether they are online or what
  they play. The one who adds learns nothing until they are added back.
- Everything is kept **in memory only**. Nothing is written to disk. A player
  shows as offline 150 seconds after their last heartbeat, and what they
  played is dropped. Their name and the codes they added are kept in memory
  for up to 30 days, so someone who was offline still hears of it (offline
  players are forgotten sooner when more than 10 000 are remembered). A
  restart forgets everyone until they open SARE Client again. There are no
  logs of who was online.
- Heartbeats with a bad signature, a clock more than five minutes off, more
  than 200 friends or more than 16 KiB are refused. At most 64 requests are
  handled at once.

API: `POST /v1/heartbeat` with `{"payload": "<heartbeat JSON>", "signature":
"<hex>"}`, answered with `{"online": [{"code", "name", "playing"}],
"added_by": [{"code", "name"}]}` (`added_by` is left out when empty), and
`GET /health` with `{"online": <count>, "publishing": <true when world
publishing is set up>, "market": <true when the marketplace is set up>}`.
World publishing is described in [Publish to Discover](#publish-to-discover),
the marketplace in [Marketplace downloads](#marketplace-downloads).

## Discord stats

**Servers.** Every SARE server announces itself to the directory about once
a minute (`POST /v1/servers/announce` with `{"port": 7777}`). The directory
then asks the server itself, on the address the announcement came from, for
its name, players, slots and world (the same query the server list uses),
so only real SARE servers are counted and the numbers come from the server.
A server that does not answer is still counted, as not reachable from the
internet, and its console says so: players outside its network cannot join
until its TCP port is forwarded. The answer is
`{"address": "ip:port", "reachable": true}`. A server stops counting 150
seconds after its last announcement.

- `sv_master1 ""` (a hidden server) does not announce itself.
- `set sv_directory "https://..."` announces to another directory; `""`
  turns it off.
- Servers published through a relay (`sv_relay`) do not announce.

**Players** are counted from the heartbeats SARE Client already sends.

Everything is kept in memory: a sample every five minutes for 24 hours. No
player names, friend codes or server addresses are shared, only totals and
the names of servers that answered. `GET /v1/stats` answers with
`{"now": {"online", "playing", "on_servers", "servers", "servers_online", "servers_reachable", "server_players"}, "peak_24h": {"online", "servers"}}`.
Behind a reverse proxy such as Render, set `SARE_BEHIND_PROXY=1` so the
directory reads the server's address from the proxy's headers
(`True-Client-IP`, else the first `X-Forwarded-For`); `render.yaml` does.

To show the numbers in Discord:

1. In the Discord channel: *Edit Channel › Integrations › Webhooks › New
   Webhook*, then *Copy Webhook URL*. The URL is a password for posting in
   that channel: never put it in the repository or a public message.
2. On the Render service page, *Environment*: set
   `SARE_DISCORD_STATS_WEBHOOK` to that URL and save (Render redeploys).
3. Five minutes after it starts, the directory posts one message and edits
   it every five minutes after that. The log shows
   `Discord stats: posted message <id>`; set `SARE_DISCORD_STATS_MESSAGE`
   to that id so the same message keeps being edited after a restart instead
   of a new one being posted. If the message is deleted, a new one is posted.

## Run one locally

```text
cargo run --release -p sa-net --features directory --bin sa-directory -- 127.0.0.1:7780
```

Set **Settings › Friends** to `http://127.0.0.1:7780` (plain `http://` is
only accepted for `127.0.0.1` and `localhost`) and open Friends.

## Host the official directory on Render (free, no card)

The repository has a Render Blueprint (`render.yaml`) that builds
`sa-directory` from `native/crates/net/directory.Dockerfile`. Render gives it
an `https://….onrender.com` address with a certificate, so no VM, domain or
reverse proxy is needed. Without an argument, `sa-directory` listens on
`0.0.0.0:$PORT`, which Render sets.

1. Sign in at [render.com](https://render.com) with **GitHub**. The Starter
   plan ($7/month, never sleeps) needs a card on file; a test copy can use
   the free plan instead (change `plan:` in `render.yaml`).
2. *New › Blueprint*, give Render access to the SARE repository and pick it.
   Render reads `render.yaml` and shows one web service,
   `sare-directory`. Press **Deploy Blueprint**. The first build takes a few
   minutes.
3. **Check**: open `https://sare-directory.onrender.com/health` (Render shows
   the exact address on the service page). It answers `{"online":0,"publishing":false,"market":false}` (`true` once each is set up).
4. **Make it the default**: set `DEFAULT_DIRECTORY` in
   `native/crates/launcher/src/friends.rs` to that address and release a
   client.

A free Render service sleeps after 15 minutes with no requests and takes
about half a minute to wake up; the client waits up to 45 seconds for a
heartbeat, and every open client sends one each minute, so it stays awake
while anyone is online. Sleeping forgets everyone, which is fine: players
reappear with their next heartbeat. To update, press *Manual Deploy* on the
service page (`autoDeploy` is off so pushes to `main` do not restart it).

The same container runs anywhere Docker does:

```text
cd native
docker build -f crates/net/directory.Dockerfile -t sa-directory .
docker run -p 7780:7780 sa-directory
```

## Host it on Oracle Cloud Always Free (a VM of your own)

An alternative to Render that never sleeps, at the cost of running a VM.

The service speaks plain HTTP on a local port. A reverse proxy in front of it
adds HTTPS; Caddy does that with a free Let's Encrypt certificate and no
extra setup.

1. **Create the account** at [oracle.com/cloud/free](https://www.oracle.com/cloud/free/).
   It asks for a card to verify you; Always Free resources are not charged.
   Pick a home region close to your players (for example Stockholm or
   Frankfurt); it cannot be changed later.
2. **Create a VM**: *Compute › Instances › Create instance*. Image *Ubuntu
   24.04*, shape *VM.Standard.A1.Flex* (Ampere, Always Free eligible) with
   1 OCPU and 6 GB memory, which is plenty. Download the SSH key it offers.
3. **Open HTTPS**: in the instance's *Virtual cloud network › Security list*,
   add ingress rules for TCP 80 and 443 from `0.0.0.0/0`. On the VM:

   ```bash
   sudo iptables -I INPUT -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save
   ```

4. **A name**: point a DNS name at the VM's public IP (an `A` record such as
   `directory.example.org`). A free name from a dynamic DNS service works too.
5. **Build and install** on the VM:

   ```bash
   sudo apt update && sudo apt install -y build-essential git caddy
   curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
   . ~/.cargo/env
   git clone https://github.com/LordM8YT/SARE.git && cd SARE/native
   cargo build --release -p sa-net --features directory --bin sa-directory
   sudo install target/release/sa-directory /usr/local/bin/
   ```

6. **Run it as a service**: save as `/etc/systemd/system/sa-directory.service`

   ```ini
   [Unit]
   Description=SARE directory
   After=network.target

   [Service]
   ExecStart=/usr/local/bin/sa-directory 127.0.0.1:7780
   DynamicUser=yes
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```

   then `sudo systemctl enable --now sa-directory`.
7. **HTTPS**: replace `/etc/caddy/Caddyfile` with

   ```text
   directory.example.org {
       reverse_proxy 127.0.0.1:7780
   }
   ```

   and run `sudo systemctl reload caddy`.
8. **Check** from any PC: `https://directory.example.org/health` shows
   `{"online":0,"publishing":false,"market":false}`.
9. **Make it the default**: set `DEFAULT_DIRECTORY` in
   `native/crates/launcher/src/friends.rs` to the `https://` address and
   release a client.

To update: `git pull`, build again, `sudo install ...` and
`sudo systemctl restart sa-directory`. Players reappear within a minute.

## Publish to Discover

Creators publish worlds from SARE Studio (*Workspace › Sharing › 🌍 Publish
to Discover*, see [build-mode.md](build-mode.md)), and every SARE Client
lists them under **Discover**. The directory checks and stores each world; it keeps
nothing on its own disk, so it still runs on Render's free plan.

- **Storage is the SARE repository itself.** Each world is a pre-release
  tagged `world-<id>` holding its ZIP and cover picture (pre-releases never
  become the latest release, which SARE Client updates from), and
  `worlds.json` on the `worlds` branch is the catalog. SARE Client reads
  `https://raw.githubusercontent.com/LordM8YT/SARE/worlds/worlds.json` and
  downloads worlds from GitHub directly, so Discover works even while the
  directory sleeps. Only the newest version of a world is kept. CI does not
  run for the `worlds` branch.
- **No accounts.** A world belongs to the SARE ID (the same key as
  Friends) that published it first. Only that ID can update or unpublish
  it. The catalog stores a one-way hash of the key as `owner`, not the
  key or the friend code.
- **Checks.** The request is signed and at most five minutes old; the ZIP
  must have the signed size and SHA-256, hold exactly one world whose
  `content.json` has the signed id, and stay within Discover's limits
  (4096 files and 512 MiB unpacked, a ZIP of 256 MiB). An update must raise the version. One creator may
  publish once every 30 seconds and have up to 25 worlds; the catalog holds
  up to 500. One world is published at a time; others are told to retry.
- **Reports** become an issue labelled `report` in the repository.
  A player can report a world once and send at most ten reports an hour.
  Admins (`SARE_WORLDS_ADMINS`) can unpublish any world; a maintainer can
  also delete its entry from `worlds.json` by hand.

### API

`POST /v1/worlds/publish`: the body is one line with
`{"payload": "<publish JSON>", "signature": "<hex>"}`, a newline, then the
ZIP bytes. `Content-Length` is the whole body. The publish JSON:

```json
{
  "key": "<SARE ID public key, hex>",
  "time": 1800000000,
  "id": "hill-race",
  "name": "Hill Race",
  "author": "Sam",
  "description": "A short downhill race with jumps.",
  "version": "1.1.0",
  "license": "CC-BY-4.0",
  "tags": ["racing"],
  "sha256": "<SHA-256 of the ZIP, hex>",
  "bytes": 4200000
}
```

The signature is Ed25519 over `sare-worlds-v1\n` followed by the payload
text. The answer is `{"world": <catalog entry>}` or `{"error": "..."}`. A
`cover.png` in the world folder becomes its card picture.

`POST /v1/worlds/action` with a signed `{"key", "time", "action":
"unpublish" | "report", "id", "reason"}` answers `{"message": "..."}`.

### Set it up on Render

The `worlds` branch (with an empty `worlds.json`) and the `report` label
already exist in the SARE repository.

1. Create a **fine-grained personal access token** on GitHub (*Settings ›
   Developer settings › Fine-grained tokens*): *Only select repositories*
   with just `LordM8YT/SARE`, and the permissions *Contents: Read and write*
   and *Issues: Read and write*. Nothing else.
2. On the `sare-directory` service in Render, *Environment*: add
   `SARE_WORLDS_TOKEN` with the token, and optionally `SARE_WORLDS_ADMINS`
   with friend codes separated by commas. Then *Manual Deploy*.
3. **Check**: `/health` answers `"publishing":true`.

Another repository or branch can be used with `SARE_WORLDS_REPO`
(`owner/name`) and `SARE_WORLDS_BRANCH`.

Without the token the directory runs as before and answers publishing
requests with `503`.

## Marketplace downloads

Step M2 of the [marketplace plan](MARKETPLACE.md). Nothing can be bought
yet; this is the part that keeps paid files private and lets only their
owners download them.

- **Storage.** A private S3-compatible bucket (Cloudflare R2 for the official
  directory: free up to 10 GB, no download fees). The directory only ever
  uses short presigned URLs, so the bucket is never public.
  - `products/<id>.json`: the current file of a paid product,
    `{"zip": "<object key>", "sha256", "bytes", "version"}`.
  - `products/<id>/<sha256>.zip`: the file itself.
  - `purchases/<owner tag>/<id>.json`: who owns what,
    `{"product", "order", "active", "updated"}`. `active` is false after a
    refund or chargeback.
- **No accounts.** A purchase belongs to the buyer's SARE ID owner tag (the
  same one-way hash the world catalog uses), never to an e-mail address.
- `POST /v1/market/download` with a signed `{"key", "time", "product"}`
  (signed with the `sare-market-v1` domain) answers
  `{"url", "sha256", "bytes", "version", "expires"}` to an owner; the link
  works for 5 minutes. Everyone else gets `400 You have not bought this`.
- `POST /v1/market/grant` with a signed `{"key", "time", "owner", "product",
  "order", "revoke"}` lets an admin (`SARE_WORLDS_ADMINS`) give or take back a
  product by hand.
- `POST /v1/market/stripe` is Stripe's webhook (step M3). The
  `Stripe-Signature` header is checked against `STRIPE_WEBHOOK_SECRET`
  (signatures older than 5 minutes are refused). A paid
  `checkout.session.completed` grants the product named in the session's
  `metadata.owner` / `metadata.product` and stores
  `orders/<payment intent>.json` (`{"owner", "product", "revoked", "updated"}`);
  a full `charge.refunded` or a `charge.dispute.created` revokes it. A revoked
  order is never granted again, even when Stripe retries an old event.
- `POST /v1/market/checkout` with a signed `{"key", "time", "product"}` (the
  same shape as a download) answers `{"url"}`: a Stripe Checkout page in NOK
  for that SARE ID, to open in the browser. It needs `STRIPE_SECRET_KEY` and a
  NOK price in `products/<id>.json` (`"name"` and
  `"price": {"nok": 4900}` next to the file fields). Owners get
  `400 You already own this`. Only NOK is sold until SARE is registered for
  MVA and OSS (decision 6 in [MARKETPLACE.md](MARKETPLACE.md)).
- `POST /v1/market/takedown` with a signed `{"key", "time", "product",
  "reason", "restore"}` lets an admin take a product down after a valid
  report or [copyright claim](COPYRIGHT.md) (`takedowns/<id>.json`), or
  restore it. While it is down, downloads are refused and payouts are held.
- **Creator payouts** (step M3c). A paid order is queued in
  `payouts/pending.json`. Every 15 minutes the directory pays each order
  older than **48 hours** (the refund window) that was not refunded,
  disputed or taken down: a Stripe transfer of the price without VAT, less
  SARE's cut (`SARE_MARKET_CUT_PERCENT`, default 5) and Stripe's fee for
  that payment, to `"creator_account": "acct_..."` in `products/<id>.json`
  (the creator's connected account; empty for SARE's own products). The
  transfer is tied to the buyer's charge (`source_transaction`) and sent
  once per order (idempotency key `sare-transfer-<order>`), and its id is
  kept in the order record. A chargeback after the payout reverses it.
- `POST /v1/market/payouts` with a signed `{"key", "time", "email",
  "country"}` (step M4, Studio's *Publish to Discover › Get paid*) creates a
  Stripe connected account for that SARE ID the first time (Accounts v2,
  `recipient` configuration, Express dashboard, SARE collects fees and
  covers losses), keeps it in `creators/<owner>.json`, and answers
  `{"url", "account", "ready"}`: a single-use Stripe onboarding page and
  whether Stripe can pay the account yet. Payouts for a product go to the
  account of the SARE ID in its `"creator"` field when `"creator_account"`
  is empty.

### Set it up on Render

1. In Cloudflare: *R2 › Create bucket* (for example `sare-market`, private),
   then *Manage API tokens › Create token* with **Object Read & Write** on
   that bucket only.
2. On the `sare-directory` service in Render, *Environment*:
   `SARE_MARKET_BUCKET` (bucket name), `SARE_MARKET_ENDPOINT`
   (`https://<account id>.r2.cloudflarestorage.com`), `SARE_MARKET_KEY_ID`
   and `SARE_MARKET_SECRET` (from the token). Optional `SARE_MARKET_REGION`
   (default `auto`). Then *Manual Deploy*.
3. **Check**: `/health` answers `"market":true`.
4. **Stripe** (sandbox first): in the Stripe Dashboard, *Developers ›
   Webhooks › Add destination*, endpoint
   `https://sare-directory.onrender.com/v1/market/stripe`, events
   `checkout.session.completed`, `checkout.session.async_payment_succeeded`,
   `charge.refunded` and `charge.dispute.created`. Copy its signing secret
   (`whsec_...`) into `STRIPE_WEBHOOK_SECRET` on Render and deploy again.
   `/health` then answers `"stripe":true`.
5. **Checkout and payouts**: *Developers › API keys › Create restricted
   key* with **Checkout Sessions: Write**, **PaymentIntents: Read**,
   **Charges: Read**, **Balance transaction sources: Read** and
   **Transfers: Write**, plus for Get paid **Account Links: Write**
   (Connect) and under Accounts v2 **Accounts v2: Read**, **Recipient
   Configuration: Write** and **Merchant Configuration: Write** (it covers
   `/v2/core/account_links`), nothing else. Put it in `STRIPE_SECRET_KEY` on Render
   (never in the repository or a chat), and optionally
   `SARE_MARKET_RETURN_URL` for the page buyers land on after paying. Deploy;
   `/health` answers `"checkout":true`.

Until step M4 (selling from Studio), product files are uploaded to the bucket
by hand.
