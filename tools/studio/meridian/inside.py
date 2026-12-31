"""Homes that are not in any building: they lie under the ground of Southside, and doors all over town lead to them.
Scripts move people in and out, and give each party a world of its own (a routing bucket), so one set of rooms is the
home behind many doors. The plans are rooms/flat.py, rooms/family.py and rooms/villa.py."""
from places_kit import Site

# The middle of each, under the back gardens between Willow Street and Cypress Street, over the level of the sea.
HOMES = {'flat': (140.0, -390.0), 'family': (160.0, -390.0), 'villa': (185.0, -390.0)}
UP = 1.4                        # their floors; the ground overhead is drawn down to 5.2, and the sea stands at 0


class Hidden(Site):
    def __init__(self, world, key, title, at, turn=0.0):
        self.world, self.key, self.title, self.turn = world, key, title, turn
        self.x, self.y = at
        self.z = UP
        self.group = f'Homes behind doors/{title}'


def build(world):
    for key, at in HOMES.items():
        Hidden(world, key, f'Home {key}', at).rooms(key)
