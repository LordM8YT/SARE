# Copyright, reports and takedowns

SARE lets creators share worlds, assets and scripts in Discover, and later
sell them in the [SARE Marketplace](MARKETPLACE.md). Everything there must be
the creator's own work or used with permission. Content ripped from other
games (Rockstar, Roblox, other stores) is never allowed, free or paid.

## Report something in SARE Client

Every world published through Discover has a **Report** link. Pick a reason
(stolen or ripped content, license breach, harmful script or files,
misleading listing, something else) and say what is wrong. The report reaches
the SARE maintainers as an issue labelled `report`; reports about stolen
content or harmful scripts are marked urgent. Reporting needs no account; the
report carries the reporter's SARE ID tag so one person cannot flood the
queue (10 reports an hour).

## Copyright claims (takedown requests)

If something in SARE uses your work without permission, open a
[copyright claim](https://github.com/LordM8YT/SARE/issues/new?template=copyright-claim.yml).
The form asks for what the DMCA and the EU's Digital Services Act expect:

1. the item in SARE (id, or name and creator),
2. your original work and where it was first published,
3. what was copied,
4. who you are, and who you act for,
5. a statement that you believe in good faith the use is not allowed, and that
   the claim is accurate and you own the rights or may act for the owner.

Claims are public issues. For something you cannot say in public, ask in the
claim for a private way to send it.

Content stored in the SARE GitHub repository itself (code, the community
lists, published world files) can also be reported to GitHub through its own
[DMCA process](https://docs.github.com/en/site-policy/content-removal-policies/dmca-takedown-policy).

## What happens next

- **Within a few days** a maintainer checks the claim. When it looks valid,
  the item is hidden at once: a world is unpublished from Discover; a paid
  product is taken down (`POST /v1/market/takedown`, see
  [sare-directory.md](sare-directory.md#marketplace-downloads)), so nobody
  gets new download links, new sales stop and the creator's payouts for it
  are held.
- The creator is told in the issue and can answer with a **counter-notice**:
  why the use is allowed (their own work, a license, permission). If the
  claimant does not follow up within 14 days, or the counter-notice is
  clearly right, the item is restored.
- Buyers who already downloaded an item keep their copy unless it is clearly
  stolen; refunds for taken-down items follow the buyer terms.
- **Three upheld claims** close a creator's ability to publish and sell.

## Harmful scripts

Every world published to Discover gets an automatic **script check**: its
Lua and JavaScript files are scanned for signs of hidden code (very long
lines, long encoded strings, text built from character codes, `load`/`eval`)
and for calls that reach outside a sandbox (internet, files, other programs,
console commands). Findings never block publishing; they open a
`Script check` issue for a maintainer to look at. World scripts already run
in a sandbox ([world-scripts.md](world-scripts.md#how-scripts-run)); the
check matters most for server scripts sold later.

A script that steals data, damages files or attacks servers is taken down
without waiting, and the creator's payouts are held while it is checked.
