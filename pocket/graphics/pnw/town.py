"""Public POIs and neighborhood statistics. All positions use Sound world metres."""
from collections import defaultdict
from functools import lru_cache
import json
import math
import os
from pathlib import Path

from pnw.terrain import location


@lru_cache(maxsize=1)
def extension():
    path=os.getenv('POCKET_TOWN_PACK')
    return json.loads(Path(path).read_text()) if path else {}


@lru_cache(maxsize=1)
def geography():
    base=Path(__file__).resolve().parents[1]/'assets/sound-towns.json'
    return json.loads(base.read_text()),extension()


@lru_cache(maxsize=1)
def catalog():
    from pnw.seattle_places import repair_shops
    offices={('garage',name,*point) for name,point in repair_shops()}
    districts={}
    for data in geography():
        for kind,name,lat,lon in data.get('sites',()):
            if kind in ('garage','dealer','driver','dmv'):offices.add((kind,name,*location('sound',lat,lon)))
        for name,lat,lon,metrics in data.get('districts',()):
            districts[name,lat,lon]=metrics
    index=defaultdict(list)
    for (name,lat,lon),metrics in districts.items():
        x,z=location('sound',lat,lon)
        for i in range(math.floor(x/1024)-2,math.floor(x/1024)+3):
            for j in range(math.floor(z/1024)-2,math.floor(z/1024)+3):
                index[i,j].append((x,z,name,metrics))
    return sorted(offices),index


@lru_cache(maxsize=1)
def cells():
    return {(i,j):counts for data in geography() for i,j,counts in data.get('cells',())}


@lru_cache(maxsize=1)
def decorations():
    # Optional local accents, bounded in size and evaluated once per building.
    index=defaultdict(list)
    for data in geography():
        for lat,lon,radius,settings in data.get('decorations',()):
            if not 0<radius<=1800:continue
            x,z=location('sound',lat,lon)
            for i in range(math.floor((x-radius)/512),math.floor((x+radius)/512)+1):
                for j in range(math.floor((z-radius)/512),math.floor((z+radius)/512)+1):
                    index[i,j].append((x,z,radius,settings))
    return index


@lru_cache(maxsize=1)
def recipes():
    return {key:recipe for data in geography() for key,recipe in data.get('features',{}).items()}


def accent(x,z,source=None):
    if source and source in recipes():return recipes()[source]
    for u,v,r,settings in reversed(decorations().get((math.floor(x/512),math.floor(z/512)),())):
        if math.hypot(u-x,v-z)<=r:return settings
    return {}


@lru_cache(maxsize=8192)
def block(i,j):
    x,z=(i+.5)*64,(j+.5)*64
    nearby=catalog()[1].get((i//16,j//16),())
    best=min(nearby,key=lambda item:math.hypot(item[0]-x,item[1]-z),default=None)
    if best and math.dist(best[:2],(x,z))<1800:return best[2:]
    return '',{}


def district(x,z):
    return block(math.floor(x/64),math.floor(z/64))


@lru_cache(maxsize=1)
def service_cells():
    index=defaultdict(list)
    for record in catalog()[0]:
        _,_,x,z=record
        index[math.floor(x/512),math.floor(z/512)].append(record)
    return index


def nearby(x,z,radius):
    index=service_cells()
    for i in range(math.floor((x-radius)/512),math.floor((x+radius)/512)+1):
        for j in range(math.floor((z-radius)/512),math.floor((z+radius)/512)+1):
            yield from index.get((i,j),())


def nearest(kind,here,limit=150000,exclude=None):
    return min(((name,x,z) for role,name,x,z in catalog()[0] if role==kind
                and math.dist(here,(x,z))<=limit and (not exclude or math.dist(exclude,(x,z))>80)),
               key=lambda site:math.dist(site[1:],here),default=None)


def curb(site):
    from pnw.seattle_places import service_frontage
    return service_frontage(site[1:])[0]


def present(view,site):
    if not site:return False
    car=view.road
    if car:
        if abs(car.speed)>=.8 or getattr(car.bridge_roads,'deck',None) not in (None,-1):return False
        here=car.x,car.z
    elif view.on_city_foot() and view.camera and not view.scout:
        here=view.camera[:2]
    else:return False
    if math.dist(here,site[1:])>300:return False
    if not car:
        room=getattr(getattr(view,'neighborhood',None),'room',None)
        if room and room.name==site[0] and room.contains(*here):return True
    return min(math.dist(here,p) for p in (site[1:],curb(site)))<=(24 if car else 12)


@lru_cache(maxsize=4096)
def character(i,j):
    """Infer likely finishes from surveyed neighboring uses and construction dates."""
    _,district_counts=block(i,j)
    cell=cells().get((i//8,j//8),{})
    # Blend direct observations with a weaker prior from the wider district.
    counts={key:value/9 for key,value in district_counts.items()}
    for key,value in cell.items():counts[key]=counts.get(key,0)+value*2
    n=max(1,counts.get('buildings',0))
    era=max(('historic','mid','new'),key=lambda k:counts.get(k,0))
    if counts.get(era,0)<2:era=''
    busy=counts.get('nightlife',0)+counts.get('shops',0)
    if counts.get('towers',0)>max(2,n*.04):style='urban'
    elif counts.get('industry',0)>n*.08:style='works'
    elif busy>=14 or counts.get('brick',0)>n*.02:style='main'
    elif counts.get('flats',0)>n*.09:style='courtyard'
    elif counts.get('trees',0)>n*.12 or counts.get('parks',0)>2:style='garden'
    else:style='residential' if counts else ''
    # Roof evidence is only used for untagged houses. Avoid extrapolating one roof.
    shapes=('hipped','gabled','skillion','gambrel')
    roof=max(shapes,key=lambda k:counts.get(k,0))
    if counts.get(roof,0)<4:roof=''
    garden=min(1.,(counts.get('trees',0)+counts.get('parks',0)*12)/(n+12))
    # Where survey dates are scarce, let the observed housing mix influence
    # whether an unclassified home gets a wide porch or a shallow roof.
    detached=counts.get('houses',0)/(n+8)
    low=counts.get('low',0)/(sum(counts.get(k,0) for k in ('low','flats','towers'))+6)
    return style,era,roof,garden,detached,low


def local(x,z):
    return character(math.floor(x/64),math.floor(z/64))
