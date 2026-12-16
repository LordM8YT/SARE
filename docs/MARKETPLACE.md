# SARE Marketplace: selling assets, worlds and scripts

Status: **plan** (December 2026). Nothing here is built yet. This document
describes how creators could sell their work through SARE, what has to be in
place first, and the order to build it in. Each step is meant to be one pull
request.

The [clean-room rules](../AGENTS.md) and the money rule apply to everything:

- SARE itself stays free and open source: the client, SARE Studio, the server,
  the directory and free publishing cost nothing.
- Every price is shown in **real money** (for example `49 kr` or `€4.99`),
  including VAT, before the buyer pays. **No virtual currency**, no coin packs,
  no bundles that hide what something costs.
- No Rockstar content, ever, free or paid.

## The deal for creators

| | |
| --- | --- |
| What can be sold | Assets (models, vehicles, clothing, props, textures, sounds), worlds (Studio worlds and content packs), scripts (server resources, Lua/JS) |
| SARE's cut | **5 %** at launch. Later **10 %**, announced at launch with a fixed date (12 months after the first sale), never raised without at least 3 months' notice |
| What the cut is taken from | The price **excluding VAT** |
| Payment provider fees | Paid by the sale, shown to the creator on every payout line |
| Free publishing | Unchanged: free worlds stay on the existing [Publish to Discover](sare-directory.md#publish-to-discover) path |

For comparison (December 2026): Roblox keeps roughly 70 % of what developers
earn, Steam and the Unity Asset Store 30 %, Epic's Fab 12 %. SARE at 5–10 % is
the cheapest place to sell.

Example, a script priced at **100 kr** to a buyer in Norway (25 % MVA;
Stripe's fees are rough and depend on card and country):

| Line | Amount |
| --- | --- |
| Buyer pays | 100.00 kr |
| MVA (SARE reports and pays it) | −20.00 kr |
| Price excluding VAT | 80.00 kr |
| Stripe card fee (about 1.5–3 % + a fixed part) | about −4.50 kr |
| Stripe Tax and Connect fees | about −1.00 kr |
| SARE 5 % | −4.00 kr |
| **Creator receives** | **about 70.50 kr** |

## Payments: Stripe Connect (decided 2026-12-15)

Patrick chose **Stripe**. With Stripe Connect, SARE's ENK is the seller in
the checkout and pays creators their share. That means SARE, not a
provider, is responsible for VAT and disputes, so this has to be set up with
care:

- **Stripe Checkout** shows the final price with VAT in NOK, EUR or USD.
  **Stripe Tax** works out the VAT for the buyer's country.
- **VAT is SARE's job.** In the EU, a platform that sells other people's
  digital products in its own checkout is normally treated as the seller for
  VAT. So SARE's ENK must be registered for MVA in Norway (needed once sales
  pass 50,000 kr in 12 months), register for the EU's non-Union OSS scheme
  for EU buyers, and check US state sales tax with Stripe Tax as sales grow.
  Check this with Skatteetaten before launch; see decision 6 for the launch
  plan (NOK only at first).
- **Creators** connect a **Stripe Express** account from Studio. Stripe
  checks their identity and pays out to their bank. SARE never stores bank
  details.
- **Each sale** uses *separate charges and transfers*: the buyer pays SARE's
  platform account through Checkout, and the creator's share is sent with a
  Transfer afterwards. Stripe's planner (2026-12-15) defaults marketplaces to
  destination charges, but with Stripe Tax the VAT would then land on the
  creator's account and have to be pulled back with a transfer reversal on
  every sale. Separate transfers avoid that, and let SARE wait out the
  **48-hour refund window** before paying the creator.
- **Transfer amount** = price excluding VAT (`amount_subtotal`) − SARE's cut
  (5 %, later 10 %) − the Stripe fees for that payment. SARE keeps the rest
  and pays the VAT from it.

- **Refunds and chargebacks** come back through Stripe webhooks, revoke the
  purchase and reverse the creator's transfer.
- **Stripe Managed Payments** (Stripe's own merchant of record, 2026) would
  take VAT off SARE's hands, but it is not clear that it supports
  marketplaces with Connect. Ask Stripe; if it does, switch to it.

### Stripe integration plan (from Stripe's planner, 2026-12-15)

| Choice | Setting |
| --- | --- |
| Platform type | Marketplace, SARE is merchant of record. Never `on_behalf_of` |
| Creators | Accounts v2 with `configuration.recipient` and the `stripe_balance.stripe_transfers` capability, `dashboard: express`, `fees_collector` and `losses_collector` = `application`. Not the legacy `type: express` |
| Cross-border | Norway is in the EEA, so creators in 100+ countries can be paid out |
| Onboarding | Stripe-hosted Account Link opened in the browser from Studio (embedded onboarding needs a web page, which SARE does not have yet). Check `stripe_transfers` status before any transfer |
| Creator dashboard | Express Dashboard through a login link |
| Charges | Checkout Session on the platform account, `automatic_tax` on, product tax code for downloadable software or digital goods |
| Fee | Transfer less than the charge (no `application_fee_amount`, which does not work with separate transfers) |
| Risk | SARE carries fraud and dispute losses: Radar for Platforms on from day one; accept loss liability under Connect platform profile before creating accounts |
| Webhooks | `checkout.session.completed` grants the purchase; `charge.refunded` and `charge.dispute.created` revoke it and reverse the creator's transfer if it was already sent |
| Keys | Development in a Stripe **sandbox**. `STRIPE_SECRET_KEY` (a restricted key) and `STRIPE_WEBHOOK_SECRET` only as secrets on Render, never in the repository |

Dashboard steps for Patrick (M0): register the platform under Connect, fill in
the business details and platform profile, set branding (name SARE, logo),
accept loss liability, turn on Stripe Tax with Norway as origin, and create a
sandbox for development.

Alternatives considered: Tebex (merchant of record, used for FiveM; split
payouts through Tebex Wallet) and Paddle / Lemon Squeezy (merchants of record,
but not built for many independent sellers).

## What has to be true before the first sale

1. **A legal seller-side entity.** Patrick needs a company (ENK or AS in
   Norway) to sign with Stripe, receive SARE's cut and publish terms.
2. **Terms.** Creator terms (what may be sold, the cut, payouts, takedowns,
   tax responsibility for their own income) and buyer terms (refunds, what a
   license allows). Written in plain English, linked from Studio and Client.
3. **A way to take things down fast** (report flow and DMCA, step M6), live
   **before** the first sale, not after.

## How it fits the current system

Today a free world is published like this: Studio signs a publish request with
the creator's SARE ID (Ed25519 key), `sa-directory` checks it, stores the ZIP
as a GitHub pre-release on `LordM8YT/SARE` and adds an entry to `worlds.json`
on the `worlds` branch. Anyone can download it.

Paid content cannot use that path, because GitHub releases are public. The
marketplace adds three things next to it:

```text
          Studio (creator)                         Client (buyer)
               │ signed "sell" request                  │ Buy  → opens checkout in the browser
               ▼                                        ▼
        sa-directory ──── product entry ───►  catalog (price, license, previews)
               │                                        │
               │ ZIP → private storage                  │ signed "download" request (SARE ID)
               ▼                                        ▼
     private bucket (R2/B2)  ◄── short-lived link ── entitlement check
                                                        ▲
                         Stripe webhook    (paid / refunded / chargeback)
```

- **Private storage.** Paid ZIPs go to a private bucket (Cloudflare R2 has no
  download fees; Backblaze B2 is an alternative). The directory hands out a
  signed link valid for a few minutes, only to a SARE ID that owns the item.
- **Entitlements.** A small table: `(sare_id_owner_tag, product_id, order_id,
  status)`. Written only by the signed Stripe webhook, never by the client.
  A refund or chargeback sets it to revoked.
- **Persistent storage for the directory.** Today the directory keeps friends
  in memory and the free Render plan sleeps. Purchases must survive
  restarts, so they are kept as small records in the same private bucket as
  the paid files (one object per purchase). No database server is needed,
  and R2's free tier covers it to start with.

### Buying with a SARE ID

SARE has no accounts or passwords, and that stays. At checkout, the client
opens Stripe Checkout with the buyer's SARE ID owner tag in the order
metadata. The Stripe webhook tells the directory "owner tag X bought
product Y". To download, the client signs a request with the same SARE ID key.
If a player loses `identity.key` they lose their purchases, so step M5 adds a
**recovery code** (shown once, like a 2FA backup code) and the Stripe receipt
e-mail as proof for manual restore.

### Who needs to buy what

- **Assets and scripts for servers** are bought by the **server owner**. The
  server streams them to players as it already does for native asset
  resources, and players do not pay. The license forbids extracting and
  re-uploading; there is no DRM, because SARE is open and DRM only hurts
  honest buyers.
- **Worlds** are bought by the player who wants to play or host them, or the
  creator can sell a world as "host license" for servers.
- **Assets for Studio** are bought by the creator who uses them. A world that
  uses a paid asset can be published (free or paid) only if the asset's
  license allows it, and the asset is then delivered inside that world.

## Licenses

Every product must pick one license. The catalog shows it next to the price.

| License | Means |
| --- | --- |
| SARE Standard | Use in your own worlds and servers, including ones that earn money. No reselling or re-uploading the files themselves |
| SARE Standard + source | Same, and the buyer gets editable sources (Blender files, unminified scripts) |
| Open license (MIT, Apache-2.0, CC BY, …) | Sold as a convenience or a donation; the license allows anyone to share it |
| GPL / AGPL | Allowed, but the buyer gets full source and may share it under the GPL. Scripts built on GPL code **must** use this |

Rules checked when a product is submitted:

- A script that includes GPL code cannot be sold under a closed license.
- A product built from someone else's open asset must keep its credit lines.
- No content ripped from other games (Rockstar, Roblox, other stores). This is
  the biggest risk for the whole platform.

## Quality: ratings and previews

- At least one screenshot is required; a video link and a free demo or
  "lite" version are optional.
- Only buyers can rate (1–5 stars plus text). A creator can reply once.
- New creators' first **3 products are reviewed by hand** before they go live.
  After that, products go live directly but can be pulled on report.
- Discover keeps the curated **Featured** shelf; paid products can be featured
  the same way, never by paying for it.

## Theft, reports and takedowns

- Every product page has **Report** with reasons: stolen or ripped content,
  license breach, malware or harmful script, misleading listing.
- A **DMCA / copyright** page ([COPYRIGHT.md](COPYRIGHT.md)) with a claim
  form and a counter-notice process, as GitHub and other stores have.
- When a valid claim arrives: the product is hidden at once, new sales stop,
  the creator's pending payout for it is held, existing buyers keep what they
  have unless it is clearly stolen.
- Three upheld claims close the creator's selling ability.
- Scripts are scanned when submitted for obvious harm (network calls to
  unknown hosts, file access outside the resource) and flagged for review.

## Steps (one PR each)

| Step | What | Depends on |
| --- | --- | --- |
| **M0** | Stripe account for the ENK with Connect (Express) and Stripe Tax, VAT plan (decision 6: NOK only until MVA and OSS registration), creator and buyer terms. No code (Patrick) | — |
| **M1** | Product schema: price (minor units + currency), license, previews, `kind` (asset/world/script). Catalog and Client show prices as "Coming soon"; nothing can be bought yet. **Done:** `sa_net::market`, see [community/README.md](../community/README.md#priced-worlds-sare-marketplace-preview) | — |
| **M2** | Directory: private bucket for paid ZIPs and purchase records (no separate database needed), signed short-lived download links, admin grant. **Done:** `sa_net::market`, `sa_net::s3`, see [sare-directory.md](sare-directory.md#marketplace-downloads) | M1 |
| **M3** | Checkout: Buy button opens Stripe Checkout with the SARE ID owner tag; signed Stripe webhook writes entitlements; refunds and chargebacks revoke. **Webhook and Checkout endpoint done** (`sa_net::stripe`, `POST /v1/market/stripe`, `POST /v1/market/checkout`, NOK only); **Buy button done** in SARE Client Discover ("Buy 49 kr" opens Checkout in the browser, "Install bought" downloads the copy the SARE ID owns). **Creator payouts done** (M3c): Stripe transfer of the creator's share 48 hours after the sale, held during a takedown, reversed after a chargeback; creators' connected accounts are set by hand in the product file until M4 | M0, M2 |
| **M4** | Studio: "Sell" in the Publish window (price, license, previews), creator onboarding to Stripe Express, review queue for first 3 products. **Creator onboarding done** (M4a): *Get paid* in Studio's Publish window opens Stripe onboarding for the SARE ID (`POST /v1/market/payouts`), and payouts find the creator's account by SARE ID | M3 |
| **M5** | Client: **Library** of purchases, re-download and updates, recovery code for the SARE ID | M3 |
| **M6** | Trust & safety: report reasons, DMCA page, takedown and payout hold, script scan on submit (should land before M3 goes live). **Done (M6a):** Report button with reasons in Discover, [COPYRIGHT.md](COPYRIGHT.md) and claim form, `/v1/market/takedown`, automatic script check on publish (`sa_net::market::scan_script`) | M2 |
| **M7** | Ratings (buyers only) and creator replies, previews and demos on product pages | M5 |
| **M8** | Server side: server owner purchases unlock paid resources on their server; players get them streamed free | M5 |
| **M9** | Creator dashboard: sales, payouts, refunds, the cut on each line | M4 |

Steps M1, M2 and M6 can be built and tested without a payment provider. M3 is
the first step that needs M0 done.

## Decisions (Patrick, 2026-12-15)

1. Seller entity: Patrick's Norwegian sole proprietorship (ENK) signs with
   Stripe. Payment provider: **Stripe Connect** (Patrick, 2026-12-15).
2. Currencies: **NOK, EUR and USD**. The creator sets a price in each (or one
   price converted once and shown rounded); the buyer always sees the final
   price in their currency before paying.
3. The cut goes from 5 % to 10 % **12 months after the first sale**, announced
   at launch.
4. Price range: **10 kr – 2,000 kr** (and about the same in EUR and USD).
5. Refunds: within **48 hours** if the item does not work, refunded
   through Stripe, on top of what the law requires.
6. **Launch in NOK for buyers in Norway only.** Until SARE's ENK passes
   50,000 kr in sales over 12 months it is not registered for MVA, so no VAT
   is charged and no Stripe Tax registration is added. EUR and USD prices stay
   in the product schema but Checkout does not offer them yet. EUR opens once
   SARE is registered for the EU's non-Union OSS scheme (EU VAT on digital
   sales to consumers is due from the first euro for sellers outside the EU);
   USD opens after that (US sales tax only applies past about $100,000 or 200
   sales in one state). Patrick has no accountant: check the rules with
   Skatteetaten's free help, and use an accounting app (Fiken, Conta) for the
   MVA return once registered.
