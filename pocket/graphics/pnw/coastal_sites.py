"""Mapped landing sites, public services and marina berths in the regional world."""
from functools import lru_cache
import json
import math
from pathlib import Path
from pnw.terrain import location

CRAFT={'yacht':36,'sailboat':37,'jet-ski':38,'speedboat':56}


@lru_cache(maxsize=1)
def sites():
    path=Path(__file__).resolve().parents[1]/'assets/seattle/coastal-sites.json'
    return [(kind,name,*location('sound',lat,lon),
             [(*location('sound',v,u),yaw) for u,v,yaw in slips])
            for kind,name,lat,lon,slips in json.loads(path.read_text())]


def nearest(kind,x,z):
    return min((row for row in sites() if row[0]==kind),
               key=lambda row:math.hypot(x-row[2],z-row[3]))


def navigation(site,x,z):
    _,name,u,v,_=site
    return f'{name} · {math.hypot(u-x,v-z)/1852:.1f} NM · {math.degrees(math.atan2(u-x,v-z))%360:03.0f}°'


def actors(x,z,age,ground,layers):
    result=[]
    for kind,_,u,v,slips in sites():
        if abs(x-u)>1500 or abs(z-v)>1500:continue
        if kind=='helipad':
            top=max([ground(u,v)]+[layer.roof_height(u,v) for layer in layers if layer])
            result.append((35,u,top+.05,v,0.,0.,0))
        for i,(a,b,yaw) in enumerate(slips):
            height=ground(a,b)+.10+.065*math.sin(age*1.4+i)
            variant=(i+round(u))%6
            result.append((36 if variant<2 else 37 if variant<4 else 56 if variant==4 else 38,
                           a,height,b,yaw,math.sin(age*.8+i)*1.4,i))
    result.sort(key=lambda row:math.hypot(row[1]-x,row[3]-z))
    return result[:24]
