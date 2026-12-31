"""The named places of Port Meridian: every building with a job, a shop or a
service. The buildings are in places_civic.py and places_trade.py, walls and
furniture in places_kit.py, textures in places_tex.py. server.py turns the
markers set here into the RP scripts' Lua files."""
import math

import inside
import places_civic as civic
import places_trade as trade
import plan


def build(world):
    for make in (civic.police, civic.hospital, civic.city_hall, civic.bank, civic.fire, trade.garage, trade.dealer,
                 trade.clothes, trade.shop, trade.club, trade.mechanic, trade.courier, trade.taxi, trade.square):
        make(world)
    trade.fuel(world, 'fuel_south', 'Octavo fuel', 'fuel_a', '#d9331f', 'prices_a', True)
    trade.fuel(world, 'fuel_east', 'Mesa Fuel', 'fuel_b', '#1f6a5a', 'prices_b', False)
    inside.build(world)
    pier_spawns(world)


def pier_spawns(world):
    """Four new players start on the pier's first boards, looking out to sea."""
    (x0, y0), (x1, y1), _ = plan.PIER
    length = math.dist((x0, y0), (x1, y1))
    u, v = (x1 - x0) / length, (y1 - y0) / length
    for k in range(4):
        along, side = 32 + 3 * (k // 2), (-1.5, 1.5)[k % 2]
        world.markers[f'spawn.pier_{k + 1}'] = (x0 + u * along - v * side, y0 + v * along + u * side, 6.53,
                                                math.degrees(math.atan2(u, v)) % 360)
