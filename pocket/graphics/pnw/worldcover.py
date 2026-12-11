"""Offline tree-cover samples from the ESA WorldCover 2021 map (class 10)."""
from functools import lru_cache
import math

from data_paths import rainier_cache
from pnw.street_map import coordinates
from pnw.terrain import location

BLOCKS_PER_DEGREE = 8
PIXELS = 256


def directory():
    return rainier_cache()/'worldcover-2021-v200'


def filename(i,j):
    return f'{i}_{j}.u8'


@lru_cache(maxsize=16)
def raster(folder,i,j):
    try:
        data=(folder/filename(i,j)).read_bytes()
    except FileNotFoundError:
        return b''
    return data if len(data)==PIXELS**2 else b''


@lru_cache(maxsize=256)
def trees(folder,tx,tz):
    """Sample the canopy inside one scene cell without fetching any data."""
    south,west=coordinates(tx*512,tz*512)
    north,east=coordinates((tx+1)*512,(tz+1)*512)
    density=BLOCKS_PER_DEGREE*PIXELS
    points=[]
    for j in range(math.floor(south*BLOCKS_PER_DEGREE), math.ceil(north*BLOCKS_PER_DEGREE)):
        for i in range(math.floor(west*BLOCKS_PER_DEGREE), math.ceil(east*BLOCKS_PER_DEGREE)):
            data=raster(folder,i,j)
            if not data:continue
            for y in range(max(j*PIXELS, math.ceil(south*density-.5)),
                           min((j+1)*PIXELS, math.ceil(north*density-.5))):
                row=(PIXELS-1-y%PIXELS)*PIXELS
                for x in range(max(i*PIXELS, math.ceil(west*density-.5)),
                               min((i+1)*PIXELS, math.ceil(east*density-.5))):
                    if data[row+x%PIXELS]==10:
                        u,v=location('sound',(y+.5)/density,(x+.5)/density)
                        points.append((round(u),round(v)))
    return points


def cover_and_bank(folder, lat, lon):
    """Read land cover and identify land within one sample of water or wetland."""
    scale = BLOCKS_PER_DEGREE*PIXELS
    col, row = math.floor(lon*scale), math.floor(lat*scale)
    def read(x,y):
        data = raster(folder,x//PIXELS,y//PIXELS)
        return data[(PIXELS-1-y%PIXELS)*PIXELS+x%PIXELS] if data else 0
    cover = read(col,row)
    bank = cover == 90 or cover in (10,20,30) and any(
        read(col+dx,row+dy) in (80,90) for dx,dy in
        ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,-1),(-1,1),(1,1)))
    return cover,bank
