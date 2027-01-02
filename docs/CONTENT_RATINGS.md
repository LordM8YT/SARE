# Age ratings and content discovery

SARE is a platform for players and creators across age groups. A game's
recommended age is information for players and parents, not a reason to bury
the game or make it undiscoverable by default.

## Product rule

**Age-rated games remain discoverable. Access controls and personal filters
are separate from visibility.**

A PEGI 16 game may appear normally in Discover, search, creator pages and
community links. It must carry a clear age label and must not be launched by
an account that is not permitted to access it. A user or parent may choose to
hide age bands from their own recommendations, but SARE must not globally
suppress a game merely because it is intended for older players.

## Rating scale

The intended age bands mirror PEGI's familiar categories:

| Label | Recommended minimum age |
| --- | ---: |
| PEGI 3 | 3 |
| PEGI 7 | 7 |
| PEGI 12 | 12 |
| PEGI 16 | 16 |
| PEGI 18 | 18 |

The PEGI name, logo and rating marks must only be presented as an official
PEGI classification when the title has actually received that classification.
Until then, the implementation should use clearly identified **SARE age
ratings aligned with PEGI age bands**, not imply PEGI approval.

## Content descriptors

Creators must declare applicable content descriptors independently of the
age band:

- Violence
- Fear / horror
- Bad language
- Sex / nudity
- Drugs / alcohol / tobacco
- Gambling
- Discrimination
- User interaction (chat, voice, user-generated content)
- In-game purchases

Descriptors explain *why* a rating was selected. They do not replace the
age band.

## Discover and player controls

- Show the age label on every game card and the game's detail page.
- Keep age-rated games in normal search results and creator pages.
- Provide age-band filters as an optional player preference, not a global
  ranking penalty or default hiding rule.
- Let parents configure permitted age bands for a supervised account.
- Enforce access restrictions at launch/join time as well as in Discover;
  hiding a card alone is not an access control.
- Do not rely on a creator-entered birth date or a client-only setting as
  proof of age for restricted content.
- Make a missing or invalid rating visible as **Not yet rated**; do not
  silently treat it as suitable for everyone.

## Creator declarations and moderation

- Require an age band and content descriptors before public publishing.
- Explain the rating criteria with examples in Studio.
- Allow users to report an inaccurate rating or missing descriptor.
- Route uncertain or disputed cases to human review.
- Permit immediate action on clearly illegal or dangerous content under the
  platform rules; age rating is not a way to legitimise prohibited material.
- Keep an audit trail of rating changes and moderation decisions.
- Repeated deliberate under-rating can lead to publishing restrictions.

A creator declaration is not an official PEGI certificate. SARE must provide
a correction and review process, and should investigate a formal rating
provider or classification workflow before claiming official PEGI status.

## Implementation order

1. Extend the content manifest and signed publish request with a validated
   age band and descriptor list. Keep fields optional when reading older
   worlds so existing content remains compatible, but mark unrated public
   content as **Not yet rated**.
2. Add the rating and descriptors to both the Studio publish dialog and the
   public catalog. The directory must validate and preserve the signed values.
3. Display the label and descriptors on Discover cards and detail pages.
4. Add player filters and parental controls; filters must not alter public
   visibility.
5. Add reliable age assurance and enforce access at launch/join for restricted
   bands. Use the provider-neutral, privacy-preserving design in
   [AGE_ASSURANCE.md](AGE_ASSURANCE.md). Do not ship a fake age gate based only
   on a local preference.
6. Add reporting, review queues, audit history and repeat-offender handling.

This is a platform feature, not only a Discover badge: the manifest, Studio,
directory, catalog, client, server join path and moderation process must agree.
