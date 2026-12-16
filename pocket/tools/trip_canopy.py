"""Cache ESA WorldCover samples along a road trip during preparation."""
import math

from pnw.canopy import prepare_blocks
from pnw.street_map import coordinates
from pnw.terrain import offline
from pnw.worldcover import BLOCKS_PER_DEGREE


def route_blocks(points):
    blocks = set()
    # Include the scenery around each leg, including long routing segments.
    for start, end in zip(points, points[1:]):
        steps = max(1, math.ceil(math.dist(start, end) / 1024))
        for k in range(steps + 1):
            x, z = (a + (b - a) * k / steps for a, b in zip(start, end))
            south, west = coordinates(x - 1536, z - 1536)
            north, east = coordinates(x + 1536, z + 1536)
            columns = range(math.floor(west * BLOCKS_PER_DEGREE), math.ceil(east * BLOCKS_PER_DEGREE))
            rows = range(math.floor(south * BLOCKS_PER_DEGREE), math.ceil(north * BLOCKS_PER_DEGREE))
            blocks.update((i, j) for i in columns for j in rows)
    return blocks


def prepare_canopy(points):
    if offline():
        return
    prepare_blocks(route_blocks(points))
