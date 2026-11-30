"""Use the same georeferenced 32 m land/water mask as the regional renderer."""
from functools import lru_cache
import math
from pathlib import Path
import zlib


@lru_cache(maxsize=1)
def mask():
    return zlib.decompress((Path(__file__).resolve().parents[1]/'assets/seattle/water.mask.zlib').read_bytes())


def wet(x,z):
    i,j=math.floor((x+65536)/32),math.floor((z+49152)/32)
    return 0<=i<4096 and 0<=j<4096 and bool(mask()[j*4096+i])
