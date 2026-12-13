"""Sparse, profile-owned scenery. Neither the survey nor its caches are edited."""
from array import array
from base64 import b85decode,b85encode
from dataclasses import dataclass,replace
import math
import struct

# Append only. Coordinates are signed decimetres in the regional projection.
KINDS=('lot','bench','planter','fence','fir','lamp','arcade','repair','sofa','table','shelf','bed')
RECORD=struct.Struct('<BBiihQ')
LIMIT=256
STAGES=('deed','grade','utilities','foundation','walls','roof','finish')
COSTS=(8500,800,1500,2300,3200,2500,1800)
PRICES=dict(bench=95,planter=40,fence=65,fir=75,lamp=150,arcade=750,sofa=380,table=130,shelf=110,bed=420)
FINISHES=('cedar','sage','blue','brick')
COLORS=((.58,.33,.18),(.37,.51,.39),(.23,.39,.49),(.53,.265,.17))


@dataclass(frozen=True)
class Edit:
    kind:str
    x:float
    z:float
    yaw:float
    stage:int=0
    key:int=0

    def distance(self,x,z):
        return math.hypot(self.x-x,self.z-z)

    def local(self,x,z):
        s,c=math.sin(self.yaw),math.cos(self.yaw)
        return c*(x-self.x)-s*(z-self.z),s*(x-self.x)+c*(z-self.z)

    def point(self,u,v):
        s,c=math.sin(self.yaw),math.cos(self.yaw)
        return self.x+c*u+s*v,self.z-s*u+c*v


def encode(items):
    # Keep wallet and purchases in one atomic profile update. No executable
    # deserialization, external paths or unbounded decompression.
    data=b''.join(RECORD.pack(KINDS.index(o.kind),o.stage,round(o.x*10),round(o.z*10),
                              round((o.yaw if abs(o.yaw)<=3.1416 else math.remainder(o.yaw,math.tau))*10000),o.key) for o in items)
    return 'W1'+b85encode(data).decode('ascii')


def decode(value):
    if not isinstance(value,str) or not value.startswith('W1') or len(value)>2+LIMIT*25:
        raise ValueError('Invalid world edits')
    data=b85decode(value[2:])
    if len(data)%RECORD.size:raise ValueError('Partial edit')
    items=[]
    for i,n,x,z,yaw,key in RECORD.iter_unpack(data):
        if i>=len(KINDS) or abs(yaw)>31416 or max(abs(x),abs(z))>300000000:
            raise ValueError('Invalid location')
        if n>(6 if i==0 else 1 if KINDS[i]=='repair' else 0) or (i==0 and key>=len(COLORS)):
            raise ValueError('Invalid build stage')
        items.append(Edit(KINDS[i],x/10,z/10,yaw/10000,n,key))
    if encode(items)!=value:raise ValueError('Noncanonical edits')
    return items


def closest(items,x,z,kinds,radius):
    return min((o for o in items if o.kind in kinds and o.distance(x,z)<=radius),
               key=lambda o:o.distance(x,z),default=None)


def site_clear(view,obj):
    from pnw import carriageways,inland_water,regional_scenery
    lot=obj.kind=='lot'
    r=6. if lot else 1.45
    x,z=obj.x,obj.z
    for o in view.career.edits:
        if o.kind=='lot' and not lot and o.distance(x,z)<7.5:
            if o.stage!=6 or obj.kind in ('fir','lamp','fence'):return False
            u,v=o.local(x,z)
            # Reserve an aisle from the entry. Keep the rotated prop inside the walls.
            if not (1.4<abs(u)<2.45 and abs(v)<1.55):return False
            continue
        if o.distance(x,z)<r+(6 if o.kind=='lot' else 1.45):return False
    path=view.neighborhood.scenery_path
    ring=[obj.point(u,v) for u,v in ((-r,-r),(r,-r),(r,r),(-r,r))]
    if any(carriageways.overlaps(ring,road) for road in carriageways.footprints(ring,path)):return False
    west,east,south,north=view.movement_bounds()
    base=view.terrain_height(x,z)
    layers=(view.street_walls,view.nearby_walls)
    for u in range(-6,7,2) if lot else (-1,0,1):
        for v in range(-6,7,2) if lot else (-1,0,1):
            a,b=obj.point(u,v)
            if not (west<a<east and south<b<north) or inland_water.wet(a,b):return False
            y=view.terrain_height(a,b)
            if not math.isfinite(y) or abs(y-base)>(.55 if lot else .32):return False
            if any(w and (w.contact(a,b,y+.8,1.5) or w.roof_height(a,b)>y+1.5) for w in layers):return False
            if regional_scenery.inside_building(path,view.neighborhood.optic_revision,a,b):return False
    if any(math.hypot(car.x-x,car.z-z)<r+3 for car in view.parked_cars):return False
    # Construction uses a square footprint, not the longer car clearance probe.
    from itertools import chain
    bodies=chain(view.traffic.bodies.values(),view.traffic.wrecks.values())
    return all(abs(b.elevation-base)>2 or math.hypot(b.x-x,b.z-z)>r+b.length for b in bodies)


def build(view,command):
    career=view.career
    items=career.edits
    x,z,yaw=view.camera[:3]
    def commit(o,new,price,message):
        cost=0 if career.open_mode else price
        if cost>view.wallet:return f'Need ${cost:,} · wallet ${view.wallet:,}'
        if o is None:
            if len(items)>=LIMIT:return 'World edit limit reached'
            items.append(new)
        elif new is None:items.remove(o)
        else:items[items.index(o)]=new
        view.wallet-=cost
        career.edition+=1
        career.save(view)
        return message+(f'  -${cost:,}' if cost else '')
    if command=='buy lot' or command.startswith('place '):
        kind='lot' if command=='buy lot' else command[6:]
        if kind!='lot' and kind not in PRICES:return 'Unknown decoration'
        if kind=='lot' and command!='buy lot':return 'Use buy lot'
        interior=inside(items,x,z)
        d=10 if kind=='lot' else (2. if interior else 3.5)
        o=Edit(kind,round(x+d*math.sin(yaw),1),round(z+d*math.cos(yaw),1),yaw)
        if not site_clear(view,o):
            if interior:return 'Face an empty side of your room · keep the entry clear'
            return 'Need clear, level land ahead · avoid roads and water'
        return commit(None,o,PRICES.get(kind,COSTS[0]),'Lot purchased · build next' if kind=='lot' else 'Placed '+kind)
    if command=='remove':
        o=closest(items,x,z,PRICES,5)
        return commit(o,None,0,'Removed '+o.kind) if o else 'No decoration within 5 m'
    if command=='rebuild':
        o=closest(items,x,z,('repair',),14)
        if not o:return 'No damaged frontage within 14 m'
        if not o.stage:return commit(o,replace(o,stage=1),300,'Scaffold up · rebuild again to finish')
        return commit(o,None,450,'Repaired · original facade restored')
    o=closest(items,x,z,('lot',),16)
    if not o:return 'Move within 16 m of your lot'
    if command.startswith('paint '):
        tone=command[6:]
        if tone not in FINISHES or o.stage<4:return 'Finish the walls first, then choose a siding'
        if FINISHES[o.key]==tone:return 'Already '+tone
        return commit(o,replace(o,key=FINISHES.index(tone)),200,'New siding · '+tone)
    if command=='inspect':
        next_step='' if o.stage==6 else f' · next {STAGES[o.stage+1]} ${0 if career.open_mode else COSTS[o.stage+1]:,}'
        return f'Your lot · {STAGES[o.stage]}{next_step}'
    if command!='build next':return 'Unknown build action'
    if o.stage==6:return 'House complete · try paint or place'
    if o.distance(x,z)<6:return 'Stand outside the foundation first'
    if any(o.distance(car.x,car.z)<8 for car in view.parked_cars):return 'Move vehicles off the lot first'
    step=o.stage+1
    return commit(o,replace(o,stage=step),COSTS[step],STAGES[step].title()+' complete')


def source_key(ring):
    # The high two bits distinguish the OSM namespaces. Legacy packs omit IDs.
    source=getattr(ring,'source',None)
    if not source:return 0
    kind,_,number=source.partition('/')
    prefix={'node':1,'way':2,'relation':3}.get(kind)
    if prefix and number.isdecimal() and 0<int(number)<1<<62:return prefix<<62|int(number)
    return 0


def impact(view,position):
    """Associate hard street impacts with a surveyed facade. Skip roadside objects."""
    hood=view.neighborhood
    if not hood or not position or len(view.career.edits)>=LIMIT:return
    x,z=position
    if closest(view.career.edits,x,z,('repair',),5):return
    mark=frontage(hood,x,z,view.road.x,view.road.z)
    if mark and not closest(view.career.edits,mark.x,mark.z,('repair',),5):
        view.career.edits.append(mark)
        view.career.edition+=1
        view.photo_hint='Frontage damaged · rebuild nearby on foot'
        view.hint_until=view.age+4
        view.career.save(view)


def frontage(hood,x,z,viewer_x,viewer_z,key=0):
    from pnw.regional_scenery import nearby_outlines
    best=5 if key else 1.5
    mark=None
    for _,_,_,_,ring in nearby_outlines(hood.scenery_path,hood.optic_revision,math.floor(x/64),math.floor(z/64)):
        if key and source_key(ring)!=key:continue
        for (a,b),(c,d) in zip(ring,ring[1:]+ring[:1]):
            dx,dz=c-a,d-b
            length=math.hypot(dx,dz)
            if length<3:continue
            t=max(1.4,min(length-1.4,((x-a)*dx+(z-b)*dz)/length))
            u,v=a+dx*t/length,b+dz*t/length
            gap=math.hypot(u-x,v-z)
            if gap>=best:continue
            best=gap
            yaw=math.atan2(-dz,dx)
            if (viewer_x-u)*dz-(viewer_z-v)*dx<0:yaw+=math.pi
            mark=Edit('repair',u,v,yaw,key=source_key(ring))
    return mark


def inside(items,x,z):
    for o in items:
        if o.kind!='lot' or o.stage<4 or abs(o.x-x)>6 or abs(o.z-z)>6:continue
        u,v=o.local(x,z)
        if abs(u)<=4.2 and abs(v)<=3.3:return o


def floor(lots,ground,x,z):
    for o in lots:
        if abs(o.x-x)>7 or abs(o.z-z)>7:continue
        u,v=o.local(x,z)
        u=abs(u)
        if u<=5 and abs(v)<=5:
            slab=o.stage>=3 and u<=4 and abs(v)<=3
            step=o.stage>=6 and u<1.25 and -4.1<v<-3
            return ground(o.x,o.z)+(.4 if slab or step else .2)


def draw(o,ground,face):
    """All geometry is regenerated from the small record in local metres."""
    base=ground(o.x,o.z)
    def point(u,v,h):
        x,z=o.point(u,v)
        return x,base+h,z
    def quad(a,b,c,d,color,mat=0.):
        face((a,b,c,a,c,d),color,mat)
    def box(u,v,y,w,d,h,color,mat=0.):
        lo=[point(u+a*w/2,v+b*d/2,y) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
        hi=[(x,t+h,z) for x,t,z in lo]
        quad(*hi,color,mat)
        for i in range(4):
            quad(lo[i-1],lo[i],hi[i],hi[i-1],color,mat)
    wood=(.46,.27,.13)
    cream=(.9,.83,.68)
    dark=(.14,.18,.19)
    gold=(.96,.58,.12)
    glass=(.22,.36,.43)
    stone=(.52,.51,.47)
    if o.kind=='repair':
        box(0,-.135,.08,2.65,.06,2.25,(.12,.11,.10))
        for i in range(6):box(0,-.21,.19+i*.35,2.42,.08,.25,wood)
        if o.stage:
            for u in (-1.3,1.3):box(u,-.54,0,.09,.09,3.5,gold)
            for h in (.25,2.4,3.4):box(0,-.43,h,2.85,.52,.09,stone)
    elif o.kind=='sofa':
        box(0,0,.04,2.2,.91,.33,dark)
        box(0,.39,.2,2.2,.23,.84,(.23,.39,.44))
        for side in (-1,1):
            box(.47*side,-.07,.36,.91,.73,.19,(.31,.51,.55))
            box(side,.0,.32,.22,.93,.38,(.23,.39,.44))
            box(.66*side,.14,.55,.33,.2,.32,cream if side==1 else gold)
    elif o.kind=='table':
        for u in (-.82,.82):
            for v in (-.35,.35):box(u,v,-.1,.11,.11,.86,dark)
        for i in (-1,0,1):box(0,.32*i,.75,1.97,.31,.08,wood)
        box(0,0,.83,.25,.25,.2,cream)
        box(0,0,1.03,.32,.32,.21,(.17,.42,.27))
    elif o.kind=='shelf':
        for u in (-.88,.88):box(u,0,-.07,.11,.44,2.07,wood)
        for row in range(5):
            box(0,0,.08+row*.45,1.8,.44,.07,wood)
            if row<4:
                for i in range(4+row):
                    box(-.68+i*.205,0,.15+row*.45,.17,.36,.25+.04*(i%3),(gold,dark,cream,glass)[(i+row)%4])
    elif o.kind=='bed':
        box(0,0,.02,1.65,2.12,.31,wood)
        box(0,.98,.21,1.65,.13,.83,wood)
        box(0,0,.32,1.6,2.,.23,cream)
        box(0,-.25,.51,1.62,1.54,.1,(.25,.45,.44))
        for u in (-.4,.4):box(u,.71,.55,.64,.34,.13,cream)
    elif o.kind=='bench':
        for u in (-.76,.76):box(u,0,-.24,.14,.56,.72,dark)
        for v in (-.24,0,.24):box(0,v,.46,2.,.21,.09,wood)
        for h in (.67,.9):box(0,.29,h,2.,.09,.18,wood)
    elif o.kind=='fence':
        for u in (-1,1):box(u,0,-.3,.15,.15,1.6,wood)
        for h in (.3,.95):box(0,0,h,2.3,.14,.14,cream)
    elif o.kind=='fir':
        from pnw.habitats import draw_crown,CASCADE
        draw_crown(CASCADE,71,o.x,base,o.z,(False,11.,2.15),True,face)
    elif o.kind=='planter':
        box(0,0,-.3,1.7,.72,.76,wood)
        box(0,0,.46,1.6,.65,.18,(.19,.36,.18))
        for i in range(7):box((i-3)*.21,.15*(-1)**i,.6,.16,.17,.12+(i%3)*.06,(gold,cream,(.76,.15,.18))[i%3])
    elif o.kind=='lamp':
        box(0,0,-.25,.15,.15,3.15,dark)
        box(0,0,2.87,.46,.46,.62,cream,.293)
        box(0,0,3.45,.62,.62,.12,dark)
    elif o.kind=='arcade':
        box(0,0,-.18,1.32,.9,2.36,(.09,.15,.24))
        box(0,-.49,1.09,1.08,.12,.84,(.08,.51,.52))
        box(0,-.48,1.94,1.32,.13,.22,gold,.293)
        box(0,-.57,.96,1.32,.46,.13,dark)
        for u in (-.37,.25,.43):box(u,-.68,1.07,.11,.11,.1,gold)
        for i in range(5):box(.17*(i-2),-.58,1.45+.2*math.cos(i),.12,.07,.11,cream)
    elif o.kind=='lot':
        if o.stage<6:
            for u in (-5,5):
                for v in (-5,5):box(u,v,-.6,.13,.13,1.47,gold)
        if o.stage<1:return
        box(0,0,-.65,10,10,.85,(.43,.34,.23) if o.stage<6 else (.29,.42,.21))
        if o.stage<2:return
        box(4.5,2,-.5,.22,.22,4.6,wood)
        box(4.5,2,.8,.48,.42,.57,stone)
        box(4.5,2,3.7,1.27,.2,.17,dark)
        if o.stage<3:return
        box(0,0,.17,8.,6.,.23,stone)
        if o.stage<4:return
        siding=COLORS[o.key]
        for side in (-1,1):
            box(side*3.92,0,.38,.16,6.,3.12,siding,.284)
            box(side*2.5,-2.93,.38,3.,.16,3.12,siding,.284)
        box(0,2.93,.38,8.,.16,3.12,siding,.284)
        box(0,-2.93,2.85,2.,.16,.65,siding,.284)
        if o.stage<5:return
        for side in (-1,1):
            face((point(-4,side*3,3.48),point(4,side*3,3.48),point(0,side*3,5.7)),siding,.284)
            quad(point(side*4.5,-3.45,3.23),point(side*4.5,3.45,3.23),
                 point(0,3.45,5.7),point(0,-3.45,5.7),dark,.001)
        if o.stage<6:return
        for side in (-1,1):
            for v in (-3.06,3.06):
                u=side*2.54
                box(u,v,1.23,1.65,.13,1.48,cream)
                for du in (-.38,.38):box(u+du,v,1.34,.67,.17,1.25,glass,.296)
            box(side*1.04,-3.08,.4,.13,.21,2.48,cream)
            box(side*3.95,0,3.32,.28,6.8,.17,cream)
        # Fascia follows both roof pitches. The entrance stays open for walking.
        for side in (-1,1):
            for v in (-3.47,3.47):
                quad(point(0,v,5.74),point(4.53*side,v,3.26),
                     point(4.53*side,v,3.06),point(0,v,5.54),cream)
            box(side*1.25,-4,.18,.12,.12,2.57,cream)
            box(side*2.54,-3.25,.95,1.84,.41,.28,wood)
            for i in range(7):
                box(side*2.54+.24*(i-3),-3.24,1.22,.24,.36,.16,(.12,.32,.16))
                box(side*2.54+.24*(i-3),-3.32,1.37,.13,.13,.09,(gold,cream,(.81,.24,.21))[i%3])
            box(side*1.23,-3.13,2.04,.18,.18,.34,cream,.293)
        box(0,-3.65,2.71,3.,1.58,.15,cream)
        quad(point(-1.57,-4.5,2.82),point(1.57,-4.5,2.82),point(1.57,-3.,3.24),point(-1.57,-3.,3.24),dark)
        box(0,-3.15,4.24,1.26,.34,.63,cream)
        for i in range(4):box(0,-3.34,4.33+i*.13,1.04,.055,.085,dark)
        box(0,0,3.44,8.,6.,.08,cream)
        box(0,0,3.36,.71,.71,.08,cream,.293)
        for i in range(15):box(0,-2.8+i*.4,.39,7.8,.392,.018,(.57,.36+.03*(i%3),.22))
        box(0,-3.55,.2,2.5,1.1,.18,wood)
        box(2.9,1.2,3.76,.64,.72,1.68,stone)


def mesh(items,ground,hood=None):
    from pnw.regional_scenery import FlightTile,mesh_writer
    from pnw.vehicle_impact import StreetObstacles
    data=array('f')
    face=mesh_writer(data)
    lots=[o for o in items if o.kind=='lot' and o.stage>=1]
    for o in items:
        if hood and o.kind=='repair':
            # Re-project onto the same mapped building after a survey refresh.
            found=frontage(hood,o.x,o.z,*o.point(0,-6),o.key)
            if not found:continue
            o=replace(found,stage=o.stage)
        house=inside(lots,o.x,o.z) if o.kind in PRICES else None
        draw(o,(lambda x,z:ground(house.x,house.z)+.4) if house else ground,face)
    tile=FlightTile(memoryview(data))
    tile.items=items
    tile.lots=lots
    tile.obstacles=StreetObstacles(tile,len(tile)//7)
    return tile
