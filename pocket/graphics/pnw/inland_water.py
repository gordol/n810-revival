"""Use the same georeferenced 32 m land/water mask as the regional renderer."""
from functools import lru_cache
import math
from pathlib import Path
import zlib


@lru_cache(maxsize=1)
def mask():
    return zlib.decompress((Path(__file__).resolve().parents[1]/'assets/seattle/water.mask.zlib').read_bytes())


def water_class(x,z):
    i,j=math.floor((x+65536)/32),math.floor((z+49152)/32)
    return mask()[j*4096+i] if 0<=i<4096 and 0<=j<4096 else 0


def wet(x,z):
    return bool(water_class(x,z))


def shore_stop(start,end,has_support):
    """Return the last land position on a movement across unsupported water."""
    if start==end or wet(*start) and not has_support(*start):return None
    steps=max(1,math.ceil(math.dist(start,end)/5))
    previous=start
    for i in range(1,steps+1):
        t=i/steps
        point=tuple(a+(b-a)*t for a,b in zip(start,end))
        if wet(*point) and not has_support(*point):return previous
        previous=point
    return None


def shore_banks(height,quad):
    """Close the exposed side where the level sea cuts a sloping DEM."""
    from PIL import Image,ImageChops
    import re
    sea=Image.frombytes('L',(4096,4096),mask()).point(lambda n:255 if n==255 else 0)
    for di,dj in ((1,0),(0,1)):
        edges=ImageChops.difference(sea,ImageChops.offset(sea,di,dj)).tobytes()
        for match in re.finditer(b'\xff',edges):
            j,i=divmod(match.start(),4096)
            if (di and not i) or (dj and not j):continue
            x,z=i*32-65536,j*32-49152
            u,v=x+dj*32,z+di*32
            # The bottom remains at sea level as survey tiles move the lip.
            quad(((x,-.3,z),(u,-.3,v),(u,height(u,v),v),(x,height(x,z),z)),
                 (.27,.31,.23),(.193,.193,.194,.194))
