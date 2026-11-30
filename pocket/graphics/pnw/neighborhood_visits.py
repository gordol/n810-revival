"""Small neighborhood scenes placed in the shared Sound coordinate system."""
from functools import lru_cache
import math

# OSM places from the regional scenery pack, plus public outdoor arrival points.
VISITS={
    'uw':('UW Quad',47.65732,-122.30780),
    'agua':('Agua Verde Paddle Club',47.651532,-122.314446),
    'ballard-troll':('Frankie Feetsplinters',47.668523,-122.392556),
    'lincoln-troll':('Bruun Idun at Lincoln Park',47.531112,-122.399945),
    'fremont-troll':('Fremont Troll',47.651048,-122.347234),
    'locks':('Ballard Locks',47.66471,-122.39763),
    'drawbridge':('Ballard Bridge',47.6591,-122.3763),
    'alki':('Alki Beach promenade',47.5792,-122.4102),
    'taproom':('Holy Mountain taproom',47.679898,-122.355549),
    'gameday':('Seahawks game day plaza',47.59778,-122.33211),
    'oyster-saloon':('Hama Hama Oyster Saloon',47.542571,-123.040671),
    'golf':('Jefferson Park practice golf',47.57070,-122.3070),
}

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
                    for row in (-1,1):
                        for n in range(-4,5):
                            yield actor(45,n*7,row*(7+abs(n)*.35),n*57,season)
                if site.endswith('troll'):
                    yield actor(46,0,0,180,0,int(site=='fremont-troll'))
                if site=='taproom':
                    for n in range(3):yield actor(47,1.1*n,0)
                if site=='drawbridge':yield actor(52,0,0,3)
                if site=='oyster-saloon':
                    for n in range(3):
                        yield actor(51,n*2.8,0,n*83)
                        yield actor(55,n*5-4,8,n*4)
                if site=='locks':
                    for side in (-1,1):yield actor(48,side*3.3,0,side*18)
                count={'uw':9,'gameday':32 if game_day else 3,'alki':5,'agua':3,'taproom':2}.get(site,0)
                for n in range(count):
                    phase=age*.19+n*2.4
                    a,b=(n%6-2.5)*2.7+2*math.sin(phase),(n//6-2)*3.1+3*math.cos(phase)
                    yield actor(0,a,b,math.degrees(math.atan2(2*math.cos(phase),-3*math.sin(phase))),(age*2+n)%6.28,identity(site,n))
