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

Example, a script priced at **100 kr** to a buyer in Norway (25 % MVA; numbers
are rough and depend on the provider chosen in step M0):

| Line | Amount |
| --- | --- |
| Buyer pays | 100.00 kr |
| VAT (collected and paid by the provider) | −20.00 kr |
| Price excluding VAT | 80.00 kr |
| Provider fee (about 5 % + card fee) | about −6.50 kr |
| SARE 5 % | −4.00 kr |
| **Creator receives** | **about 69.50 kr** |

## Why a merchant of record

Selling digital content to consumers in Norway, the EU and elsewhere means
collecting VAT in the buyer's country, handling refunds and chargebacks, and
paying sellers in many countries. In the EU, a platform that sells other
people's electronic services in its own checkout is normally treated as the
seller for VAT purposes. SARE should not hold buyers' money or run VAT
returns, so it should use a **merchant of record** (MoR): a provider that is
the legal seller, collects and pays VAT, handles chargebacks and pays out to
creators.

Candidates (verify current terms in step M0):

| Provider | Merchant of record | Split payouts to many creators | Notes |
| --- | --- | --- | --- |
| **Tebex** | Yes | Yes, through Tebex Wallet (used by BuiltByBit for split payments) | Known to FiveM and Minecraft creators. Standard platform fee 5 % (FiveM stores 15 %). Payout every 7 days |
| Stripe Connect | No (SARE or each creator is the seller) | Yes, built for marketplaces | Cheapest and most flexible, but SARE would own VAT and disputes. Only an option once SARE is a registered company with an accountant |
| Paddle / Lemon Squeezy | Yes | Not designed for many independent sellers | Fits selling SARE's own things, not a marketplace |

**Recommendation:** Tebex first, if they confirm that a third-party
marketplace can split each sale between the creator's wallet and SARE.
Otherwise Stripe Connect, but only after SARE is a company with VAT handled.

## What has to be true before the first sale

1. **A legal seller-side entity.** Patrick needs a company (ENK or AS in
   Norway) to sign with the provider, receive SARE's cut and publish terms.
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
                         provider webhook (paid / refunded / chargeback)
```

- **Private storage.** Paid ZIPs go to a private bucket (Cloudflare R2 has no
  download fees; Backblaze B2 is an alternative). The directory hands out a
  signed link valid for a few minutes, only to a SARE ID that owns the item.
- **Entitlements.** A small table: `(sare_id_owner_tag, product_id, order_id,
  status)`. Written only by the provider's signed webhook, never by the client.
  A refund or chargeback sets it to revoked.
- **Persistent storage for the directory.** Today the directory keeps friends
  in memory and the free Render plan sleeps. Purchases must survive
  restarts, so they are kept as small records in the same private bucket as
  the paid files (one object per purchase). No database server is needed,
  and R2's free tier covers it to start with.

### Buying with a SARE ID

SARE has no accounts or passwords, and that stays. At checkout, the client
opens the provider's page with the buyer's SARE ID owner tag in the order
metadata. The provider's webhook tells the directory "owner tag X bought
product Y". To download, the client signs a request with the same SARE ID key.
If a player loses `identity.key` they lose their purchases, so step M5 adds a
**recovery code** (shown once, like a 2FA backup code) and the provider's
order e-mail as proof for manual restore.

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
| **M0** | Decide provider and company, sign up, write creator and buyer terms. No code (Patrick) | — |
| **M1** | Product schema: price (minor units + currency), license, previews, `kind` (asset/world/script). Catalog and Client show prices as "Coming soon"; nothing can be bought yet. **Done:** `sa_net::market`, see [community/README.md](../community/README.md#priced-worlds-sare-marketplace-preview) | — |
| **M2** | Directory: private bucket for paid ZIPs and purchase records (no separate database needed), signed short-lived download links, admin grant. **Done:** `sa_net::market`, `sa_net::s3`, see [sare-directory.md](sare-directory.md#marketplace-downloads) | M1 |
| **M3** | Checkout: Buy button opens provider checkout with the SARE ID owner tag; signed webhook writes entitlements; refunds and chargebacks revoke | M0, M2 |
| **M4** | Studio: "Sell" in the Publish window (price, license, previews), creator onboarding to the provider's payout wallet, review queue for first 3 products | M3 |
| **M5** | Client: **Library** of purchases, re-download and updates, recovery code for the SARE ID | M3 |
| **M6** | Trust & safety: report reasons, DMCA page, takedown and payout hold, script scan on submit (should land before M3 goes live). **Done (M6a):** Report button with reasons in Discover, [COPYRIGHT.md](COPYRIGHT.md) and claim form, `/v1/market/takedown`, automatic script check on publish (`sa_net::market::scan_script`) | M2 |
| **M7** | Ratings (buyers only) and creator replies, previews and demos on product pages | M5 |
| **M8** | Server side: server owner purchases unlock paid resources on their server; players get them streamed free | M5 |
| **M9** | Creator dashboard: sales, payouts, refunds, the cut on each line | M4 |

Steps M1, M2 and M6 can be built and tested without a payment provider. M3 is
the first step that needs M0 done.

## Decisions (Patrick, 2026-12-15)

1. Seller entity: Patrick's Norwegian sole proprietorship (ENK) signs with the
   provider.
2. Currencies: **NOK, EUR and USD**. The creator sets a price in each (or one
   price converted once and shown rounded); the buyer always sees the final
   price in their currency before paying.
3. The cut goes from 5 % to 10 % **12 months after the first sale**, announced
   at launch.
4. Price range: **10 kr – 2,000 kr** (and about the same in EUR and USD).
5. Refunds: within **48 hours** if the item does not work, handled by the
   provider, on top of what the law requires.
