"""Hand-placed layout of SARE RP Oslo, in reference-map pixels.

Every position here is a pixel on Patrick's reference map (1402 x 1122 px,
x to the right, y down). `make_oslo.py` turns pixels into metres:
1 px = PX metres, the map centre is the world origin, north is up.
Change a road or a district by moving its pixels, then rebuild.
"""

PX = 6.44                       # metres per reference pixel (the map's 1500 m bar is 233 px)
SIZE = (1402, 1122)             # reference size in px

# Main roads drawn as real road ribbons, on top of the streets painted in the
# ground. kind: 'motorway' (22 m), 'main' (14 m).
ROADS = {
    # E6 / Ring 3: the big arc north of the centre, then south past Alna to Ski
    'E6': ('motorway', [(565, 0), (600, 30), (680, 75), (760, 100), (850, 112), (900, 150), (930, 200),
                        (970, 235), (1050, 250), (1120, 262), (1160, 290), (1180, 345), (1195, 420),
                        (1215, 490), (1225, 560), (1240, 640), (1290, 705), (1330, 770), (1350, 860),
                        (1380, 920), (1402, 945)]),
    'E6 Lillestrøm': ('motorway', [(1160, 290), (1220, 252), (1300, 226), (1402, 206)]),
    # E18: from Drammen in the west, along the harbour, under Bjørvika, to the east
    'E18': ('motorway', [(0, 330), (40, 352), (65, 400), (80, 460), (120, 500), (200, 490), (262, 500),
                         (330, 520), (380, 550), (430, 580), (500, 608), (580, 628), (660, 640), (750, 650),
                         (830, 662), (900, 682), (960, 702), (1000, 722), (1060, 745), (1150, 745),
                         (1230, 722), (1290, 705)]),
    # Ring 3 west: Smestad to Majorstuen
    'Ring 3': ('main', [(0, 290), (100, 296), (200, 291), (300, 276), (360, 266), (400, 284), (455, 300)]),
    # Ring 2: Majorstuen round St. Hanshaugen and down through Grønland to Bjørvika
    'Ring 2': ('main', [(455, 300), (530, 270), (610, 245), (700, 228), (800, 224), (880, 234), (955, 258),
                        (1000, 305), (1022, 375), (1030, 455), (1018, 535), (990, 605), (945, 655),
                        (910, 700)]),
    # Vestre Aker road from the north down to Majorstuen
    'Sørkedalsveien': ('main', [(560, 0), (570, 70), (560, 130), (520, 186), (490, 232), (470, 280),
                                (455, 300)]),
    # City arterial west of the centre, Majorstuen to the harbour
    'Ring 1 vest': ('main', [(455, 300), (560, 322), (630, 350), (672, 400), (668, 480), (660, 560),
                             (652, 640)]),
    # Karl Johan and the parallel street, Slottet to Oslo S
    'Karl Johan': ('main', [(620, 520), (700, 512), (760, 525), (820, 538), (860, 548)]),
    'Grønland': ('main', [(860, 548), (930, 552), (1000, 565), (1100, 600), (1225, 628)]),
    # Trondheimsveien: Oslo S north-east through Grünerløkka
    'Trondheimsveien': ('main', [(860, 548), (880, 470), (905, 390), (925, 320), (955, 258)]),
    # Bygdøy road, from Skøyen over the bridge to the museums
    'Bygdøy allé': ('main', [(330, 520), (325, 560), (312, 605), (290, 650), (258, 700), (210, 735),
                             (140, 760), (80, 775)]),
    # Round Ekeberg and south along the fjord
    'Ekebergveien': ('main', [(1000, 722), (1008, 800), (1035, 875), (1100, 930), (1200, 958), (1290, 945),
                              (1340, 880)]),
    'Mosseveien': ('main', [(990, 760), (985, 850), (995, 950), (1020, 1050), (1040, 1122)]),
    # North-east: Grefsen and Nordberg
    'Grefsenveien': ('main', [(955, 258), (965, 200), (990, 150), (1030, 100), (1050, 0)]),
    'Kirkeveien': ('main', [(455, 300), (430, 360), (410, 430), (400, 480), (330, 520)]),
}

# Districts: label position (px) and the kind of buildings around it. Each
# built-up pixel takes the nearest district.
#   centre   4-8 floors, close together       highrise  tall towers
#   city     4-6 floor blocks                 villa     houses with gardens
#   industry big low sheds                    mixed     offices and blocks
DISTRICTS = [
    ('Vestre Aker', (418, 113), 'villa'), ('Nordberg', (772, 141), 'villa'), ('Grefsen', (1028, 181), 'villa'),
    ('Smestad', (208, 254), 'villa'), ('Majorstuen', (534, 330), 'city'), ('St. Hanshaugen', (775, 338), 'city'),
    ('Grünerløkka', (940, 378), 'city'), ('Frogner', (310, 398), 'city'), ('Tøyen', (1064, 443), 'city'),
    ('Alna Industri', (1313, 450), 'industry'), ('Skøyen', (315, 520), 'mixed'), ('Sentrum', (735, 581), 'centre'),
    ('Oslo S', (863, 559), 'centre'), ('Grønland', (992, 612), 'city'), ('Aker Brygge', (552, 690), 'centre'),
    ('Bjørvika', (840, 726), 'highrise'), ('Gamle Oslo', (1088, 702), 'city'), ('Bygdøy', (200, 723), 'villa'),
    ('Ekeberg', (1183, 836), 'villa'),
]

# Building rules per district kind: (spacing m, footprint m (min, max), height m (min, max))
KINDS = {
    'centre': (24, (14, 22), (14, 28)),
    'highrise': (30, (16, 24), (30, 70)),
    'city': (24, (14, 20), (12, 20)),
    'mixed': (28, (14, 26), (9, 22)),
    'villa': (26, (8, 12), (5, 8)),
    'industry': (48, (24, 44), (7, 12)),
}

# Hills: centre (px), radius (px), height (m). Heights are toned down so cars
# can still climb them; the coast stays at sea level.
HILLS = [
    ('Ekeberg', (1180, 860), 120, 38),
    ('St. Hanshaugen', (765, 385), 40, 12),
    ('Holmenkollen', (90, 90), 230, 70),
    ('Grefsen', (1150, 110), 200, 45),
    ('Vestre Aker', (430, 190), 90, 18),
    ('Nordberg', (760, 60), 120, 25),
    ('Bygdøy', (180, 720), 90, 12),
    ('Ekeberg south', (1250, 1080), 160, 35),
]

# Big recognisable buildings, built as their own simple shapes (greybox for
# now; Meshy models replace them later). Position in px, size in m.
LANDMARKS = [
    ('Operaen', 'opera', (845, 772), (110, 80), 0),
    ('Oslo S', 'station', (855, 615), (90, 140), 0),
    ('Rådhuset', 'city_hall', (690, 660), (70, 40), 0),
    ('Slottet', 'palace', (630, 590), (70, 25), 0),
    ('Vigelandsparken', 'monolith', (440, 395), (8, 8), 0),
    ('Barcode', 'barcode', (800, 690), (150, 30), 0),
    ('Akershus festning', 'fortress', (935, 858), (60, 50), 0),
]

# Side-street grid direction (degrees from east, counter-clockwise in the
# picture) for city districts where the automatic guess looks wrong.
GRID_ANGLES = {'Oslo S': 9}

# How far a district reaches compared with its neighbours (1 = normal).
# Bjørvika's towers stay close to the water.
DISTRICT_REACH = {'Bjørvika': 0.45, 'Aker Brygge': 0.7, 'Oslo S': 0.7}

# --- RP server places -------------------------------------------------------
# Where the SARE RP scripts put their places on this map, in reference px with
# a heading in degrees (0 = north, like the game). `make_oslo.py` moves each
# point to the nearest open dry ground, keeps buildings 12 m away (CLEAR_M for
# whole sites) and writes the Lua files with the ground height:
#   [sare-rp]/sare-rp-map/oslo.lua                  spawn points
#   [sare-rp]/sare_rp_core/shared/locations-oslo.lua bank, shops, garage...
#   [sare-rp]/sare_job_*/config.lua                 each job's block
# Spawns: 8 players round each of these squares.
SPAWN_SQUARES = [
    ('Oslo S', (790, 556)),
    ('Majorstuen', (545, 345)),
    ('Grünerløkka', (935, 402)),
]

# Places of sare_rp_core (keys as in locations.lua). Each site is a centre in
# px and its points as (east, north) metres from the centre plus a heading.
# A list is several points of one key (ATMs round town).
CORE_SITES = [
    ((722, 560), {'bank': ((0, 0), 180)}),                          # Sentrum
    ((742, 524), {'clothes': ((0, 0), 180)}),                       # Karl Johan
    ((915, 420), {'shop_247': ((0, 0), 90)}),                       # Grünerløkka
    ((232, 302), {'shop_gas': ((0, 0), 0)}),                        # Smestad, Ring 3
    ((690, 646), {'city_hall': ((0, 0), 0)}),                       # Rådhuset
    ((300, 540), {'dealer': ((0, 0), 90), 'dealer_delivery': ((-12, -8), 90)}),  # Skøyen
    ((902, 642), {'garage': ((0, 0), 90), 'garage_spawn': ((12, -8), 90)}),      # Bjørvika
]
ATMS = [((760, 543), 0), ((548, 330), 90), ((946, 386), 270), ((995, 628), 0), ((330, 528), 90),
        ((1300, 500), 270)]

# Each job's Config.Locations on this map, as one site.
JOB_SITES = {
    'police': ((978, 598), {  # Grønland police station
        'duty': ((0, 0), 180),
        'armory': ((8, 8), 0),
        'garage': ((-14, -12), 90),
        'cell': ((16, 6), 180),
        'release': ((0, -8), 180),
    }),
    'ems': ((735, 268), {  # Ullevål hospital, north of St. Hanshaugen
        'reception': ((0, 0), 180),
        'duty': ((-10, 8), 0),
        'garage': ((14, -12), 90),
    }),
    'mechanic': ((1290, 470), {  # Alna Industri
        'workshop': ((0, 0), 90),
        'duty': ((10, 8), 270),
        'vehicle': ((-10, -14), 0),
    }),
    'taxi': ((880, 562), {  # rank outside Oslo S
        'depot': ((0, 0), 180),
    }),
    'courier': ((1290, 560), {  # depot at Alna
        'duty': ((0, 0), 0),
        'pickup': ((12, -8), 0),
    }),
}
# Courier parcels go to houses in Frogner, Smestad, Grefsen, Ekeberg and Vestre Aker.
COURIER_DROPOFFS = [((300, 420), 90), ((210, 260), 0), ((1010, 190), 180), ((1150, 840), 270),
                    ((430, 140), 90)]

# Metres kept free of buildings round each site (its points plus this much).
CLEAR_M = 22
