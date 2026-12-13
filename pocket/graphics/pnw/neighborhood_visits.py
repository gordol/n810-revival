"""Small neighborhood scenes placed in the shared Sound coordinate system."""
from functools import lru_cache
import math

from pnw.town_walk import TOWNS
from pnw import sound_landmarks,town

# OSM places from the regional scenery pack, plus public outdoor arrival points.
VISITS={
    **sound_landmarks.VISITS,
    'uw':('UW Quad',47.65732,-122.30780),
    'agua':('Agua Verde Paddle Club',47.651532,-122.314446),
    'ballard-troll':('Frankie Feetsplinters',47.668523,-122.392556),
    'lincoln-troll':('Bruun Idun at Lincoln Park',47.531112,-122.399945),
    'fremont-troll':('Fremont Troll',47.651048,-122.347234),
    'locks':('Ballard Locks',47.66582,-122.39710),
    'drawbridge':('Ballard Bridge',47.6591,-122.3763),
    'alki':('Alki Beach promenade',47.5792,-122.4102),
    'taproom':('Holy Mountain taproom',47.679898,-122.355549),
    'gameday':('Seahawks game day plaza',47.59778,-122.33211),
    'oyster-saloon':('Hama Hama Oyster Saloon',47.542571,-123.040671),
    'golf':('Jefferson Park practice golf',47.57070,-122.3070),
}

VISITS.update({key: (area.name, area.latitude, area.longitude) for key, area in TOWNS.items()})

for key,(name,lat,lon) in town.extension().get('visits',{}).items():
    VISITS['local-'+key]=(name,lat,lon)

@lru_cache(maxsize=1)
def lock_leaves():
    from pnw.terrain import location
    # Hinge coordinates, measured leaf lengths and closed bearings from OSM.
    pairs=((47.666126,-122.398340,13.62,85.0),(47.665915,-122.398461,14.51,-44.5),
           (47.665769,-122.396912,14.02,85.9),(47.665546,-122.397043,15.47,-45.4),
           (47.665501,-122.397189,4.71,82.4),(47.665424,-122.397232,5.56,-45.3),
           (47.665566,-122.397806,5.27,-45.1),(47.665645,-122.397761,5.17,86.5),
           (47.665131,-122.395319,14.26,-45.7),(47.665340,-122.395204,13.30,84.6))
    return tuple((*location('sound',lat,lon),length,yaw) for lat,lon,length,yaw in pairs)

@lru_cache(maxsize=1)
def cells():
    from pnw.terrain import location
    result={}
    for site,(_,lat,lon) in VISITS.items():
        x,z=location('sound',lat,lon)
        result.setdefault((math.floor(x/256),math.floor(z/256)),[]).append((site,x,z))
    return result

@lru_cache(maxsize=256)
def identity(site,index):
    from pnw.market_life import shopper
    return shopper(site,index)

def actors(x,z,age,season,ground,game_day=False):
    cx,cz=math.floor(x/256),math.floor(z/256)
    for i in range(cx-1,cx+2):
        for j in range(cz-1,cz+2):
            for site,u,v in cells().get((i,j),()):
                if math.hypot(x-u,z-v)>135:continue
                def actor(kind,dx,dz,angle=0,phase=0,flags=0):
                    return kind,u+dx,ground(u+dx,v+dz),v+dz,angle,phase,flags
                if site=='uw':
                    from pnw.quad import TREES
                    for n,(tx,tz) in enumerate(TREES):
                        px,pz=tx/10,tz/10
                        yield 45,px,ground(px,pz)-.12,pz,n*137,season,0
                if site in ('ballard-troll','lincoln-troll'):
                    yield actor(46,0,0,180)
                if site=='taproom':
                    for n in range(3):yield actor(47,1.1*n,0)
                if site=='drawbridge':yield actor(52,0,0,3)
                if site=='oyster-saloon':
                    for n in range(3):
                        yield actor(51,n*2.8,0,n*83)
                        yield actor(55,n*5-4,8,n*4)
                if site=='locks':
                    for index,(hx,hz,length,yaw) in enumerate(lock_leaves()):
                        phase=(age/120+index//2*.5)%1
                        opening=max(0.,min(1.,min(phase-.1,.45-phase)*12))
                        yaw+=(1 if yaw>0 else -1)*60*opening
                        yield 48,hx,ground(hx,hz),hz,yaw,length,0
                # Everyday walkers use the region's mapped pedestrian paths.
                if site=='gameday' and game_day:
                    for n in range(32):
                        yield actor(0,(n%8-3.5)*1.4,(n//8-2)*1.6,15+n%4*20,12.5,identity(site,n))
