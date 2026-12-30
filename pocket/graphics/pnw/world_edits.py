"""Sparse, profile-owned scenery. Neither the survey nor its caches are edited."""
from array import array
from base64 import b85decode,b85encode
from dataclasses import dataclass,replace
import math
import struct
import time

# Append only. Coordinates are signed decimetres in the regional projection.
KINDS=('lot','bench','planter','fence','fir','lamp','arcade','repair','sofa','table','shelf','bed','carport','garage','path','hedge','camp','pump')
RECORD=struct.Struct('<BBiih8s')
EXTENDED=struct.Struct('<BBiih11s')
LIMIT=256
STAGES=('deed','grade','utilities','foundation','walls','roof','finish')
COSTS=(8500,800,1500,2300,3200,2500,1800)
PRICES=dict(bench=95,planter=40,fence=65,fir=75,lamp=150,arcade=750,sofa=380,table=130,shelf=110,bed=420,carport=1400,garage=5800,path=45,hedge=65)
OUTBUILDINGS=('carport','garage')
# Low two bits hold the siding color. Existing W1 lots retain their appearance.
VERTICAL,HEARTH,PORCH,ROOMS,SPENT,FARM=4,8,16,32,64,128
FIRE_RING=(-1.77,-1.36)
CAMP_TABLE=(1.72,-1.28)
CROP_MASK=0xffffffff00
CROP_TIME=180  # Real seconds, including time away from the game.
UPGRADES={'siding':(VERTICAL,350),'fireplace':(HEARTH,0),'porch':(PORCH,550),'rooms':(ROOMS,900)}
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
    items=tuple(items)
    extended=any(o.key>>64 for o in items)
    record=EXTENDED if extended else RECORD
    data=b''.join(record.pack(KINDS.index(o.kind),o.stage,round(o.x*10),round(o.z*10),
                              round((o.yaw if abs(o.yaw)<=3.1416 else math.remainder(o.yaw,math.tau))*10000),
                              o.key.to_bytes(11 if extended else 8,'little')) for o in items)
    return ('W2' if extended else 'W1')+b85encode(data).decode('ascii')


def decode(value):
    if not isinstance(value,str) or not value.startswith(('W1','W2')):raise ValueError('Invalid world edits')
    record=EXTENDED if value.startswith('W2') else RECORD
    if len(value)>2+(LIMIT*record.size*5+3)//4:
        raise ValueError('Invalid world edits')
    from pnw.decor import valid_finishes
    data=b85decode(value[2:])
    if len(data)%record.size:raise ValueError('Partial edit')
    items=[]
    for i,n,x,z,yaw,raw in record.iter_unpack(data):
        key=int.from_bytes(raw,'little')
        if i and key>>64:raise ValueError('Invalid object key')
        if i>=len(KINDS) or abs(yaw)>31416 or max(abs(x),abs(z))>300000000:
            raise ValueError('Invalid location')
        if i==0 and (not valid_finishes(key) or key&CROP_MASK and not key&FARM):
            raise ValueError('Invalid lot finish')
        if n>(6 if i==0 else 1 if KINDS[i]=='repair' else 0):
            raise ValueError('Invalid build stage')
        items.append(Edit(KINDS[i],x/10,z/10,yaw/10000,n,key))
    if encode(items)!=value:raise ValueError('Noncanonical edits')
    return items


def closest(items,x,z,kinds,radius):
    return min((o for o in items if o.kind in kinds and o.distance(x,z)<=radius),
               key=lambda o:o.distance(x,z),default=None)


def clearance(kind):
    if kind=='lot':return 6.
    if kind in OUTBUILDINGS:return 4.
    return 2.5 if kind=='camp' else 1.45


def site_clear(view,obj):
    from pnw import carriageways,inland_water,regional_scenery
    lot=obj.kind=='lot'
    r=clearance(obj.kind)
    x,z=obj.x,obj.z
    sites=getattr(getattr(view.career,'fieldbook',None),'sites',())
    if any(p.area=='sound' and (p.distance((x,z))<r+3 or
           (p.yard and math.dist((x,z),p.yard.location(p,1))<r+3)) for p in sites):return False
    for o in view.career.edits:
        if o.kind=='lot' and not lot and obj.kind in ('path','hedge','fence','lamp','planter') and o.stage==6:
            u,v=o.local(x,z)
            # Treat the grade as a square, so a path can meet the edge.
            if max(abs(u),abs(v))>=6.36:continue
        if o.kind=='lot' and not lot and o.distance(x,z)<7.5:
            if o.stage!=6 or obj.kind not in ('bed','table','sofa','shelf','arcade','bench','planter'):return False
            u,v=o.local(x,z)
            # Reserve an aisle from the entry. Keep the rotated prop inside the walls.
            if o.key&ROOMS or not (1.4<abs(u)<2.45 and -.95<v<.58):return False
            continue
        if obj.kind==o.kind and obj.kind in ('path','hedge','fence'):
            if o.distance(x,z)<{'path':2.67,'hedge':2.3,'fence':2.0}[obj.kind]:return False
            continue
        if o.distance(x,z)<r+clearance(o.kind):return False
    path=view.neighborhood.scenery_path
    ring=[obj.point(u,v) for u,v in ((-r,-r),(r,-r),(r,r),(-r,r))]
    if any(carriageways.overlaps(ring,road) for road in carriageways.footprints(ring,path)):return False
    west,east,south,north=view.movement_bounds()
    base=view.terrain_height(x,z)
    layers=(view.street_walls,view.nearby_walls)
    samples=range(-int(r),int(r)+1,2) if r>=4 else (-1,0,1)
    if obj.kind=='camp':samples=(-2.4,-1.2,0,1.2,2.4)
    for u in samples:
        for v in samples:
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
        from pnw.domestic import INDEX
        goods=INDEX.get(new.kind.title()) if o is None else None
        prepaid=goods is not None and career.household.stock[goods]
        cost=0 if career.open_mode or prepaid else price
        if cost>view.wallet:return f'Need ${cost:,} · wallet ${view.wallet:,}'
        if o is None:
            if len(items)>=LIMIT:return 'World edit limit reached'
            if prepaid:career.household.stock[goods]-=1
            items.append(new)
        elif new is None:items.remove(o)
        else:items[items.index(o)]=new
        view.wallet-=cost
        career.edition+=1
        career.save(view)
        return message+(f'  -${cost:,}' if cost else '')
    if command in ('pitch camp','pack camp','campfire'):
        tent=closest(items,x,z,('camp',),math.inf)
        if command!='pitch camp':
            if not tent or tent.distance(x,z)>6:return 'Walk up to your tent'
            if command=='campfire':
                lit=tent.key&HEARTH
                if not lit and not career.open_mode:
                    from pnw.domestic import INDEX
                    if not career.household.count('Dry firewood'):return 'Buy dry firewood · Outdoor supplies'
                    career.household.stock[INDEX['Dry firewood']]-=1
                return commit(tent,replace(tent,key=tent.key^HEARTH),0,'Fire out' if lit else 'Campfire lit')
            if tent.key&HEARTH:return 'Put out the campfire before packing'
            return commit(tent,None,0,'Tent packed')
        if tent:return 'Pack your first tent before moving'
        from pnw.field_trips import ROWAN,CAMPING
        if career.circle.guest!=ROWAN and not career.open_mode and not career.household.count('Tent'):return 'Buy a tent · Outdoor supplies'
        tent=Edit('camp',round(x+3*math.sin(yaw),1),round(z+3*math.cos(yaw),1),yaw)
        if len(items)>=LIMIT:return 'World edit limit reached'
        if not site_clear(view,tent):return 'Face a clear, level spot off the road'
        career.circle.remember(CAMPING)
        return commit(None,tent,0,'Camp ready · E for the camp kitchen')
    if command=='buy lot' or command.startswith('place '):
        kind='lot' if command=='buy lot' else command[6:]
        if kind!='lot' and kind not in PRICES:return 'Unknown decoration'
        if kind=='lot' and command!='buy lot':return 'Use buy lot'
        interior=inside(items,x,z)
        d=10 if kind=='lot' else 6. if kind in OUTBUILDINGS else (2. if interior else 3.5)
        o=Edit(kind,round(x+d*math.sin(yaw),1),round(z+d*math.cos(yaw),1),yaw)
        if not site_clear(view,o):
            if interior:return 'Face an empty side of your room · keep the entry clear'
            return 'Need clear, level land ahead · avoid roads and water'
        return commit(None,o,PRICES.get(kind,COSTS[0]),'Lot purchased · build next' if kind=='lot' else 'Placed '+kind)
    if command=='remove':
        o=closest(items,x,z,PRICES,5)
        return commit(o,None,0,'Removed '+o.kind) if o else 'No decoration within 5 m'
    if command=='rebuild':
        o=closest(items,x,z,('repair','pump'),14)
        if o and o.kind=='pump':return commit(o,None,180,'Fuel dispenser repaired')
        if not o:return 'No damaged frontage within 14 m'
        if not o.stage:return commit(o,replace(o,stage=1),300,'Scaffold up · rebuild again to finish')
        return commit(o,None,450,'Repaired · original facade restored')
    o=closest(items,x,z,('lot',),16)
    if not o:return 'Move within 16 m of your lot'
    if command=='garden':
        from pnw.domestic import INDEX
        if o.stage!=6 or inside(items,x,z)!=o:return 'Visit your finished home'
        if not o.key&FARM:
            return commit(o,replace(o,key=o.key|FARM),650,'Greenhouse, chicken coop and goat pen ready')
        # The upper bytes record when this plot is ready. No per-frame farm ticks.
        now=int(time.time())
        ready=(o.key&CROP_MASK)>>8
        stock=career.household.stock
        if not ready:
            if not stock[INDEX['Seed & feed']]:return 'Buy Seed & feed · Outdoor supplies'
            stock[INDEX['Seed & feed']]-=1
            return commit(o,replace(o,key=o.key|((now+CROP_TIME)<<8)),0,'Watered & fed · ready in 3 minutes')
        if now<ready:return f'Growing · {ready-now} seconds left'
        book=getattr(career,'fieldbook',None)
        tomatoes=4 if book and book.growing>=2 else 3
        harvest=(('Tomato',tomatoes),('Milk',1),('Eggs',2))
        if any(stock[INDEX[k]]+n>99 for k,n in harvest):return 'Make space in your pantry'
        for k,n in harvest:stock[INDEX[k]]+=n
        if book:book.growing+=1
        return commit(o,replace(o,key=o.key&~CROP_MASK),0,f'Harvested {tomatoes} tomatoes, milk and 2 eggs')
    if command in UPGRADES:
        if o.stage!=6:return 'Finish the house first'
        flag,cost=UPGRADES[command]
        if flag==HEARTH and inside(items,x,z)!=o:return 'Step inside to tend the fire'
        on=not o.key&flag
        key=o.key^flag
        if flag==ROOMS and on:
            if any(p.kind in PRICES and inside((o,),p.x,p.z) for p in items):
                return 'Remove indoor furniture before remodeling'
            u,v=o.local(x,z)
            if abs(u)>.8 and -3.1<v<.3:return 'Stand in the hallway to remodel'
        if flag==HEARTH:
            if not on:key|=SPENT
            elif key&SPENT and not career.open_mode:
                from pnw.domestic import INDEX
                wood=INDEX['Dry firewood']
                if not career.household.stock[wood]:return 'Buy dry firewood · Outdoor supplies'
                career.household.stock[wood]-=1
        label={'rooms':('Open plan','Bedroom and bath fitted'),'siding':('Lap siding','Board and batten'),'fireplace':('Fire out','Fire lit'),
               'porch':('Porch removed','Porch extended')}[command][on]
        return commit(o,replace(o,key=key),0 if flag in (PORCH,ROOMS) and not on else cost,label)
    if command.startswith('paint '):
        tone=command[6:]
        if tone not in FINISHES or o.stage<4:return 'Finish the walls first, then choose a siding'
        if FINISHES[o.key&3]==tone:return 'Already '+tone
        return commit(o,replace(o,key=(o.key&~3)|FINISHES.index(tone)),200,'New siding · '+tone)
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
    """Identify the struck dispenser before looking for a nearby building wall."""
    hood=view.neighborhood
    if not hood or not position or len(view.career.edits)>=LIMIT:return
    x,z=position
    from pnw import block_power
    from pnw.street_jobs import mayhem_mode
    if block_power.damage(view,position):
        view.photo_hint='Power out · local crew dispatched'
        view.hint_until=view.age+4
        return
    if mayhem_mode() and (any(e.kind=='bank' and math.dist(position,block_power.relay(e))<.64
                              for e in getattr(hood,'doors',())) or
                          any(min(math.hypot(x-u,z-v),math.hypot(x-u+1.15,z-v))<.35
                              for u,_,v,h in getattr(hood,'lamps',()) if abs(h)>5.5 and (u,v) not in getattr(hood,'solar_lamps',()))):
        block_power.trip(view,x,z)
        view.photo_hint='Local blackout · 120 s'
        view.hint_until=view.age+4
        return
    for site in getattr(hood,'counters',()):
        for a,b in getattr(site,'pumps',()):
            if math.hypot(x-a,z-b)>1.08:continue
            if closest(view.career.edits,a,b,('pump',),.25):return
            view.career.edits.append(Edit('pump',a,b,0.))
            view.career.edition+=1
            view.photo_hint='Dispenser out of service · rebuild on foot'
            view.hint_until=view.age+4
            view.career.save(view)
            return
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


def open_doors(items,x,z):
    result=[]
    for o in items:
        if o.kind not in ('lot','garage') or o.distance(x,z)>9:continue
        u,v=o.local(x,z)
        if o.kind=='garage':
            if abs(u)<2.8 and abs(v+3.15)<5:result.append(o)
        elif abs(u)<2.1 and abs(v+3)<2.45:result.append(o)
    return tuple(result)


def draw(o,ground,face,opened=True,meal=None):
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
    def turn(u,v,rx,rz,profile,color,mat=0.):
        # Revolve a radius/height profile around a vertical axis.
        last=None
        for radius,y in profile:
            ring=[point(u+radius*rx*math.cos(i*math.pi/6),v+radius*rz*math.sin(i*math.pi/6),y) for i in range(12)]
            if last:
                for i in range(12):quad(last[i-1],last[i],ring[i],ring[i-1],color,mat)
            last=ring
    wood=(.46,.27,.13)
    cream=(.9,.83,.68)
    dark=(.14,.18,.19)
    gold=(.96,.58,.12)
    glass=(.22,.36,.43)
    stone=(.52,.51,.47)
    if o.kind=='camp':
        # Arched flysheet with a dark inset entry and contrasting pole sleeves.
        def arc(i,k):
            angle=i*math.pi/12
            return point(math.cos(angle)*1.18*(1-.12*abs(k)),k,.08+math.sin(angle)*(1.4-.21*k*k))
        for j in range(12):
            for k in range(-4,4):
                a,b=k*.28,(k+1)*.28
                quad(arc(j,a),arc(j+1,a),arc(j+1,b),arc(j,b),gold if j in (1,10) else (.12,.45,.47))
            for end in (-1.12,1.12):
                face((point(0,end,.08),arc(j,end),arc(j+1,end)),dark if end<0 and 2<=j<=9 else gold,0.)
        box(0,0,.02,2.06,2.22,.1,dark)
        from pnw.kitchen import campsite
        campsite(o,lambda u,v:ground(*o.point(u,v))-base,box,turn,point,quad,meal)
        return
    if o.kind=='pump':
        for h in (.74,1.42):
            box(0,0,h,1.39,1.01,.12,(1.,.39,.04),.247)
    elif o.kind=='repair':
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
        for u in (-.62,.62):box(u,-.8,1.05,.08,.78,.14,gold)
        box(0,-.89,.98,1.16,.61,.07,(.09,.15,.24))
    elif o.kind=='path':
        for j in (-1,0,1):box(0,.92*j,-.22,1.55,.904,.29,(.58,.56,.51),.260)
    elif o.kind=='hedge':
        for j in range(-3,4):
            box(.33*j,0,-.25,.39,.61,1.25+.06*(j%3),(.12,.29+.03*(j%3),.115))
    elif o.kind in OUTBUILDINGS:
        box(0,0,-.38,4.88,6.6,.47,stone)
        box(0,0,3.,5.12,6.92,.23,dark)
        for side in (-1,1):
            for v in (-3.,3.):box(side*2.24,v,.05,.21,.23,3.,wood)
            box(side*2.46,0,2.83,.14,6.83,.28,cream)
            if o.kind=='garage':box(side*2.24,0,.09,.16,6.38,2.9,COLORS[1],.284)
        if o.kind=='garage':
            box(0,3.18,.09,4.56,.15,2.9,COLORS[1],.284)
            box(0,-3.13,2.64,4.62,.18,.36,cream)
            if not opened:
                for j in range(8):box(0,-3.13,.09+.32*j,4.32,.11,.31,cream if j!=6 else glass)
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
        siding=COLORS[o.key&3]
        # Wall panels stop at the openings. Glazing is submitted after the opaque shell.
        complete=o.stage==6
        from pnw import decor
        if complete:finish=decor.surfaces(o,point,quad,o.key&ROOMS)
        for end in (-1,1):
            for front in (True,False):
                span=4 if front else 2.88
                mat=(.285 if front else .286) if o.key&VERTICAL else .284
                def wall(u,y,width,height,tone,depth=.16,material=mat):
                    if front:box(u,end*2.93,y,width,depth,height,tone,material)
                    else:box(end*3.92,u,y,depth,width,height,tone,material)
                    if complete and material==mat:
                        plaster=(.8,.76,.65) if front else (.64,.69,.62)
                        def lining(a,h):
                            return point(a,end*2.84,h) if front else point(end*3.83,a,h)
                        l,r=u-width/2,u+width/2
                        quad(lining(l,y),lining(r,y),lining(r,y+height),lining(l,y+height),plaster)
                        d=end*(2.83 if front else 3.82)
                        b,t=max(.41,y),min(3.43,y+height)
                        if not o.key&ROOMS:finish(0,l,r,b,t,d,not front,feature=front and end>0)
                        elif front:
                            room=0 if end>0 else 1 if u<0 else 2
                            if room and l<1.24 and r> -1.24:
                                finish(0,max(l,-1.24),min(r,1.24),b,t,d)
                                if u<0:r=min(r,-1.24)
                                else:l=max(l,1.24)
                            if l<r:finish(room,l,r,b,t,d,feature=end>0 or room==1)
                        else:
                            if l<-.12:finish(1 if end<0 else 2,l,min(r,-.12),b,t,d,True)
                            if r>-.12:finish(0,max(l,-.12),r,b,t,d,True)
                for side in (-1,1):
                    mid=side*(2.54 if front else 1.47)
                    u=abs(mid)
                    start=1 if front and end==-1 else 0
                    left,right=u-.78,u+.78
                    wall(side*(left+start)/2,.38,left-start,3.12,siding)
                    wall(side*(span+right)/2,.38,span-right,3.12,siding)
                    wall(mid,.38,1.56,.89,siding)
                    wall(mid,2.65,1.56,.85,siding)
                    if not complete:continue
                    for offset in (-.78,0,.78):wall(mid+offset,1.23,.07,1.46,cream,.23,0.)
                    for y in (1.22,2.22,2.63):wall(mid,y,1.65,.07,cream,.24,0.)
                    def pane(x,h):
                        return point(x,end*2.93,h) if front else point(end*3.92,x,h)
                    quad(pane(mid-.78,1.27),pane(mid+.78,1.27),pane(mid+.78,2.65),pane(mid-.78,2.65),glass,.298)
        box(0,-2.93,2.85,2.,.16,.65,siding,.284)
        if o.stage<5:return
        for side in (-1,1):
            face((point(-4,side*3,3.48),point(4,side*3,3.48),point(0,side*3,5.7)),siding,.284)
            quad(point(side*4.5,-3.45,3.23),point(side*4.5,3.45,3.23),
                 point(0,3.45,5.7),point(0,-3.45,5.7),dark,.001)
        if not complete:return
        # Split sliding entry. Retract into the jambs on approach from either side.
        for side in (-1,1):
            if not opened:
                box(side*.5,-2.94,.4,.987,.15,2.45,wood)
                for y in (.61,1.57):
                    box(side*.5,-2.94,y,.71,.185,.83,(.29,.155,.065))
                    box(side*.5,-2.94,y+.045,.63,.194,.74,wood)
                box(side*.14,-2.94,1.43,.07,.36,.27,gold)
            for j in range(15):
                t=j/14
                box(side*(.1+4.35*t),-3.51,5.49-2.4*t,.102,.088,.14,
                    ((1.,.38,.16),(.94,.89,.5),(.21,.8,.65),(.98,.2,.17))[j%4],.291)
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
        if o.key&FARM:
            # Compact structures fit inside the graded rear yard.
            from pnw.roadside_places import farm_detail
            for u in (-4.65,-1.65):
                for v in (3.23,4.81):box(u,v,.19,.09,.09,1.88,cream)
                quad(point(u,3.23,.26),point(u,4.81,.26),point(u,4.81,2.),point(u,3.23,2.),glass,.298)
            for v in (3.23,4.81):
                box(-3.15,v,1.97,3.13,.1,.12,cream)
                box(-3.15,v,.21,3.08,.11,.3,wood)
                quad(point(-4.65,v,.51),point(-1.65,v,.51),point(-1.65,v,2.),point(-4.65,v,2.),glass,.298)
                quad(point(-4.65,v,2.),point(-1.65,v,2.),point(-1.65,4.02,2.46),point(-4.65,4.02,2.46),glass,.298)
            box(-3.15,4.02,2.4,3.1,.09,.1,cream)
            for j in range(5):
                u=-4.32+.58*j
                turn(u,4.01,.26,.26,((.76,.2),(1.,.62),(0.,.62)),(.56,.22,.12))
                if o.key&CROP_MASK:
                    box(u,4.01,.61,.055,.055,.81,(.15,.36,.13))
                    for k in range(3):
                        side=(-1)**k
                        quad(point(u,4,1.1+k*.13),point(u+.12*side,3.89,1+k*.13),
                             point(u+.3*side,4,1.24+k*.13),point(u+.12*side,4.13,1.1+k*.13),(.18,.46,.17))
                        turn(u+.1*side,4.13,.081,.081,((0.,.81+.2*k),(1.,.89+.2*k),(0.,.97+.2*k)),(.82,.16,.07))
            for u in (-1.25,1.62,4.48):
                for v in (3.29,4.86):box(u,v,.16,.11,.11,1.,wood)
                for y in (.58,1.):box(u,4.07,y,.08,1.56,.08,wood)
            for y in (.58,1.):box(1.62,4.86,y,5.8,.08,.08,wood)
            box(-.54,3.63,.23,1.12,.76,.76,(.57,.19,.13))
            box(-.54,3.63,.99,1.31,.91,.12,dark)
            box(-.54,4.03,.25,.34,.05,.46,dark)
            for u,v,kind in ((.44,4.04,'chickens'),(1.,4.33,'chickens'),(3.,4.,'goats')):
                farm_detail(*o.point(u,v),kind,lambda x,z:base+.2,face)
        if o.key&ROOMS:
            # Leave a through hallway and a full-height opening on either side.
            for side in (-1,1):
                box(2.55*side,-.12,.4,2.68,.13,3.04,cream)
                box(2.55*side,-.04,.41,2.68,.06,.13,wood)
                for v in (-2.55,-.4):
                    box(1.24*side,v,.4,.13,.61,3.04,cream)
                box(1.24*side,-1.47,2.68,.13,1.58,.76,cream)
                for v in (-2.25,-.7):box(1.24*side,v,.4,.2,.08,2.34,wood)
                box(1.24*side,-1.47,2.65,.2,1.64,.09,wood)
            # Fir bed, quilt, reading light and a woven rug.
            box(-2.98,-1.48,.41,1.46,2.15,.33,wood)
            box(-2.98,-2.57,.41,1.5,.12,.83,wood)
            box(-2.98,-1.48,.74,1.46,2.12,.24,cream)
            box(-2.98,-1.14,.98,1.5,1.54,.09,(.16,.42,.44))
            for j in range(4):box(-2.98,-.6-.11*j,1.07,1.5,.05,.01,(.84,.56,.26))
            for u in (-3.34,-2.63):turn(u,-2.22,.33,.24,((.68,.98),(1.,1.06),(.75,1.15),(0,1.18)),cream)
            box(-1.84,-2.47,.41,.56,.56,.54,wood)
            turn(-1.84,-2.47,.18,.18,((1.,.95),(.19,1.03),(.19,1.29)),gold)
            turn(-1.84,-2.47,.21,.21,((1.,1.21),(.58,1.54),(0.,1.54)),cream,.293)
            turn(-1.82,-1.38,.37,.77,((1.,.42),(0.,.42)),(.49,.21,.16))
            # Tile, recessed bath, porcelain basin, vanity mirror and toilet.
            tile=(.56,.69,.69)
            for i in range(6):
                for j in range(6):box(1.52+i*.42,-2.6+j*.435,.41,.414,.429,.03,tile)
            bowl=((.77,.45),(1.,.97),(.88,.98),(.76,.57),(0.,.57))
            turn(3.31,-1.53,.46,1.06,bowl,cream)
            box(3.68,-1.53,.57,.07,.08,.59,dark)
            box(3.56,-1.53,1.13,.28,.08,.05,dark)
            box(2.,-.48,.45,.91,.54,.71,wood)
            turn(2.,-.48,.38,.24,((.43,1.16),(1.,1.35),(.82,1.35),(0.,1.22)),cream)
            box(2.,-.26,1.17,.065,.07,.35,dark)
            box(2.,-.34,1.47,.065,.18,.05,dark)
            box(2.,-.21,1.58,.81,.05,.92,glass)
            box(2.,-2.67,.44,.49,.24,.79,cream)
            turn(2.,-2.33,.26,.32,((.6,.45),(.58,.71),(1.,.87),(.97,.93),(.73,.93),(0.,.66)),cream)
        # Kitchen along the back wall, off the main aisle.
        for j in range(5):
            u=-3.24+j*.84
            box(u,2.41,.4,.82,.76,.9,(.24,.36,.34))
            box(u,2.,.47,.72,.06,.77,(.31,.43,.4))
            box(u,1.953,1.11,.32,.05,.05,gold)
        box(-1.56,2.39,1.3,4.31,.91,.083,cream)
        box(-2.66,2.38,1.39,1.13,.62,.024,stone)
        box(-2.66,2.68,1.39,.07,.09,.34,dark)
        box(-2.66,2.56,1.68,.07,.32,.046,dark)
        box(-.76,2.,.52,.81,.18,.72,dark)
        box(-.76,1.89,.64,.68,.03,.38,glass)
        for u in (-1.,-.54):
            for v in (2.22,2.59):box(u,v,1.39,.32,.28,.04,dark)
        from pnw.kitchen import kitchen
        kitchen(box,turn,point,quad,meal)
        # Slate chimney breast behind the mantel, plus a framed print.
        box(2.57,2.49,3.53,.64,.72,1.22,stone)
        box(2.57,2.69,1.92,1.86,.38,1.54,(.36,.39,.38))
        box(2.57,2.47,2.36,1.1,.09,.75,wood)
        box(2.57,2.41,2.42,.96,.05,.63,(.59,.72,.72))
        for j in range(2):
            u=2.39+j*.32
            face((point(u-.31,2.37,2.43),point(u+.31,2.37,2.43),point(u+.04,2.37,2.94-.18*j)),(.15,.32+.08*j,.32),0.)
        decor.fireplace(box,point,quad,o.key&HEARTH)
        box(2.57,2.5,1.93,2.1,.83,.13,wood)
        for j in range(3):
            u,v,h=2.57,(2.255,2.47,2.55)[j],(.76,.76,.9)[j]
            bark=(.28,.15,.075)
            def log(end,k):
                return point(u+end*.57,v+.084*math.sin(k*math.pi/4),h+.084*math.cos(k*math.pi/4))
            for i in range(8):
                quad(log(-1,i),log(1,i),log(1,i+1),log(-1,i+1),bark)
        if o.key&PORCH:
            box(0,-4.02,.16,7.9,1.92,.17,wood)
            for side in (-1,1):
                box(side*2.56,-4.86,1.21,2.68,.12,.11,cream)
                for i in range(11):box(side*(1.25+i*.26),-4.86,.32,.078,.1,.92,cream)
        for j in range(6):box(0,-4.19-.30*j,.15,1.94,.288,.078,stone,.260)



def mesh(items,ground,hood=None,doors=None,plating=None):
    from pnw.regional_scenery import FlightTile,mesh_writer
    from pnw.vehicle_impact import StreetObstacles
    data=array('f')
    panes=array('f')
    opaque,glazing=mesh_writer(data),mesh_writer(panes)
    def face(vertices,color,material):
        if material==.299:
            style,axis,_=color
            for x,y,z in vertices:
                a,b=o.local(x,z)
                u,v=((a,y-base),(b,y-base),(a,b))[axis]
                data.extend((x,y,z,.5+u*.1,.5+v*.1,style/16,material))
            return
        if material==.297:
            for p,uv in zip(vertices,((0,0),(1,0),(1,1),(0,0),(1,1),(0,1))):
                data.extend((*p,*uv,0.,material))
            return
        (glazing if material==.298 else opaque)(vertices,color,material)
    lots=[o for o in items if o.kind=='lot' and o.stage>=1]
    for o in items:
        if hood and o.kind=='repair':
            # Re-project onto the same mapped building after a survey refresh.
            found=frontage(hood,o.x,o.z,*o.point(0,-6),o.key)
            if not found:continue
            o=replace(found,stage=o.stage)
        house=inside(lots,o.x,o.z) if o.kind in PRICES else None
        if o.kind=='lot':base=ground(o.x,o.z)
        meal=plating[1:] if plating and o==plating[0] else None
        draw(o,(lambda x,z:ground(house.x,house.z)+.4) if house else ground,face,doors is None or o in doors,meal)
    data.extend(panes)
    tile=FlightTile(memoryview(data))
    tile.items=items
    tile.entries=[o for o in items if o.kind in ('lot','garage')]
    tile.lots=lots
    tile.obstacles=StreetObstacles(tile,len(tile)//7)
    return tile
