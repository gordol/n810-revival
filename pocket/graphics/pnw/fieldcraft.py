"""Portable camp sites, shared tools and a three-day field survey.

Sites use the current terrain's local metres. Only the location, construction
stages and dates are saved. Growth is evaluated on visits, never per tree tick.
"""
from dataclasses import astuple,dataclass
import math

from pnw import kitchen_garden
from pnw.homestead import Yard,carrying,ROOF,Shift
from pnw.world_edits import Edit,closest,site_clear

HATCHET,SPADE,SAW=1,2,4
SHELTER,BED,RACK,STUMP=1,2,4,8
NAMES=('deer','raccoon','squirrel')
SIGNS=('split hoofprints','five-toed prints','paired paw prints')
CLUES=('browsed shoots','disturbed stones','stripped cones')
MAX_SITES=32


def region(v):
    if not v.regional:return 'valley'
    if v.outing=='terrain-pack':return v.world[0].map_key
    if v.outing is None:return 'rainier'
    return 'hoh' if v.outing=='hoh' else 'sound'


def available(v):
    if not v.camera or not v.world or v.party or v.radio_ride or v.travel_job:return False
    if v.regional and v.outing not in (None,'terrain-pack','hoh'):
        from pnw.sandbox import outside
        return bool(outside(v))
    return not (v.climb or v.bike or v.ski or v.glider or v.road)


@dataclass
class Site:
    area:str
    x:float
    z:float
    yaw:float
    flags:int=0
    sow:int=0
    planted:int=0
    gathered:int=0
    stacked:int=0
    yard:Yard|None=None
    plot:kitchen_garden.Plot|None=None

    @property
    def frame(self):
        return Edit('camp',self.x,self.z,self.yaw)

    def distance(self,p):
        return math.hypot(p[0]-self.x,p[1]-self.z)


def bounded(value,limit):
    return type(value)==int and 0<=value<=limit


def valid(p,day):
    return ((p.yard is None or p.yard.valid(day)) and type(p.area)==str and 0<len(p.area)<=128 and
            all(type(a) in (int,float) and abs(a)<30000000 for a in (p.x,p.z)) and
            type(p.yaw) in (int,float) and abs(p.yaw)<=math.pi and bounded(p.flags,15) and
            (p.plot is None or (p.plot.valid() and p.flags&BED and not (p.sow and p.plot.crop))) and
            all(bounded(a,day) for a in (p.sow,p.planted,p.gathered,p.stacked)))


def dry(v,x,z):
    west,east,south,north=v.movement_bounds()
    if not (west<x<east and south<z<north):return False
    if not v.regional:
        from pnw.river_walk import channel
        if channel().water_height(x,z) is not None:return False
    elif region(v)=='sound':
        from pnw.inland_water import wet
        if wet(x,z):return False
    y=v.terrain_height(x,z)
    if not math.isfinite(y):return False
    if v.regional and v.outing in ('hoh','terrain-pack') and y<=0:return False
    if v.regional and v.outing=='terrain-pack':
        from pnw.worldcover import cover_and_bank,directory
        field=v.world[0]
        west,south,east,north=map(float,field.map_key.split(':')[1].split(','))
        lat=(south+north)*.5+z*(north-south)/(field.nz*field.dz)
        lon=(west+east)*.5+x*(east-west)/(field.nx*field.dx)
        if cover_and_bank(directory(),lat,lon)[0]==80:return False
    return not any(w and w.contact(x,z,y+.8,.45) for w in v.wall_layers)


def walkable(v,a,b):
    # Never steer a shortcut through a stream, a wall or a cliff.
    n=max(1,math.ceil(math.dist(a,b)/.7))
    y=v.terrain_height(*a)
    for i in range(1,n+1):
        x=a[0]+(b[0]-a[0])*i/n
        z=a[1]+(b[1]-a[1])*i/n
        if not dry(v,x,z):return False
        h=v.terrain_height(x,z)
        if abs(h-y)>.49:return False
        y=h
    return True


def clearing(v,site):
    o=site.frame
    if site.area=='sound' and not site_clear(v,o):return False
    if site.area=='valley':
        from pnw.river_camp import CAMP
        if site.distance(CAMP)<7:return False
    if site.area=='hoh':
        from pnw.rainier_habitat import rain_trees
        if any(site.distance((x,z))<3.3 for x,z,h in rain_trees()):return False
    level=v.terrain_height(o.x,o.z)
    for i in range(-2,3):
        for j in range(-2,3):
            p=o.point(1.25*i,1.25*j)
            if not dry(v,*p) or abs(v.terrain_height(*p)-level)>.46:return False
    return True


def scout(v):
    """Yield to the render loop between groups of short slope probes."""
    x,z,yaw=v.camera[:3]
    for radius in range(4,305,10):
        for k in range(24):
            if not k%4:yield
            angle=math.remainder(yaw+k*math.pi/12,math.tau)
            p=Site(region(v),x+radius*math.sin(angle),z+radius*math.cos(angle),angle)
            if not clearing(v,p):continue
            target=p.frame.point(0,-4)
            if walkable(v,(x,z),target):
                v.career.fieldbook.scout_yaw=angle
                return [target]
    return []


def direct(v,target,label):
    if math.dist(v.camera[:2],target)>100 or not walkable(v,v.camera[:2],target):
        return 'No clear approach · walk around the obstruction'
    v.path_search=None
    v.path_name=label
    v.path_steps=[target]
    v.destination=target
    v.trail.guiding=v.trail.free_look=v.cruise=False
    return label


class Fieldbook:
    def __init__(self,record=None):
        self.crew=None
        self.stroke=None
        self.look=None
        self.day=1
        self.awards=0
        self.wood=self.tools=self.craft=self.growing=self.tracking=0
        self.sites=[]
        self.base=-1
        self.nights=self.proof=self.meal=self.surveys=self.restorations=0
        self.friend=-1
        self.bearing=0.
        self.still=0.
        self.subject=None
        self.alerts={}
        self.key=self.tile=None
        self.revision=0
        self.scout_yaw=0.
        if record is None:return
        try:
            (self.day,self.wood,self.tools,self.craft,self.growing,self.tracking,rows,self.base,
             self.nights,self.proof,self.meal,self.surveys,self.restorations,self.friend,self.bearing,self.awards)=record
            if not isinstance(rows,list) or len(rows)>MAX_SITES:raise ValueError
            for row in rows:
                if not isinstance(row,list) or len(row) not in (9,10,11):raise ValueError
                y=Yard(*row[9]) if len(row)>=10 and row[9] is not None else None
                plot=kitchen_garden.Plot(*row[10]) if len(row)==11 and row[10] is not None else None
                self.sites.append(Site(*row[:9],y,plot))
            if len(self.sites)!=len(rows):raise ValueError
        except (TypeError,ValueError):
            raise ValueError('Invalid fieldbook') from None
        if not (bounded(self.day,1000000) and self.day>=1 and bounded(self.wood,30)
                and bounded(self.tools,7) and bounded(self.proof,5) and bounded(self.awards,7) and bounded(self.nights,2)
                and bounded(self.meal,1) and bounded(self.surveys,7) and bounded(self.restorations,7)
                and all(bounded(n,1000000) for n in (self.craft,self.growing,self.tracking))
                and type(self.friend)==int and -1<=self.friend<=1
                and type(self.bearing) in (int,float) and abs(self.bearing)<=math.pi
                and all(valid(p,self.day) for p in self.sites)
                and type(self.base)==int and -1<=self.base<len(rows)
                and (self.base==-1 or self.sites[self.base].flags&SHELTER)):
            raise ValueError('Invalid camp progress')

    def record(self):
        return [self.day,self.wood,self.tools,self.craft,self.growing,self.tracking,
                [list(astuple(p)) for p in self.sites],self.base,self.nights,self.proof,
                self.meal,self.surveys,self.restorations,self.friend,self.bearing,self.awards]

    @property
    def camp(self):
        return self.sites[self.base] if self.base>=0 else None

    def nearby(self,v,radius=6):
        area=region(v)
        return min((p for p in self.sites if p.area==area and p.distance(v.camera)<=radius),
                   key=lambda p:p.distance(v.camera),default=None)

    def species(self):
        return (int(self.camp.x*7+self.camp.z*13)+self.day)%3

    def point(self,d):
        x,z=self.camp.frame.point(0,-4)
        return x+d*math.sin(self.bearing),z+d*math.cos(self.bearing)

    def target(self):
        return self.point((9,20,30)[self.proof]) if self.proof<3 else self.point(0)

    def find_trail(self,v):
        # Choose a new continuous transect each day, with room for the animal.
        for turn in (0,.45,-.45,.92,-.92,1.35,-1.35):
            self.bearing=math.remainder(self.camp.yaw+math.pi+turn+.17*(self.day%3-1),math.tau)
            if not walkable(v,self.point(0),self.point(42)):continue
            x,z=self.point(40)
            if all(walkable(v,(x,z),(x+i,z+j)) for i in (-4,0,4) for j in (-4,0,4)):return True
        return False

    def hint(self,v):
        if not self.camp:return ''
        if region(v)!=self.camp.area:return 'Return to '+self.camp.area.split(':')[0]+' · field camp'
        goal=self.target()
        d=math.dist(v.camera[:2],goal)
        label=('Prints','Feeding sign','Watch '+NAMES[self.species()],'Camp','Camp','Camp duties')[self.proof]
        if d<2.5:
            if self.proof==2:label='Face wildlife quietly · %.1fs'%max(0.,self.dwell-self.still)
            elif self.proof<2:label='Inspect sign · Fieldcraft'
            elif self.proof==5:label='Tend camp · no safe wildlife trail'
            else:label='Sleep at camp' if self.meal else 'Make supper · Fieldcraft'
        else:
            angle=math.atan2(goal[0]-v.camera[0],goal[1]-v.camera[1])
            label+=f' · {d:.0f} m · {math.degrees(angle)%360:03.0f}°'
        return f'Day {self.nights+1}/3 · '+label

    @property
    def dwell(self):
        return max(1.25,2.-.15*self.tracking)

    def visible(self,v):
        if not self.subject or not v.frame_camera:return False
        from pnw.river_explore import sighting
        origin=v.world[1]
        return bool(sighting(v.frame_camera[0],.5,.5,v.frame_camera[1],[self.subject],
                             lambda x,z:v.terrain_height(x,z)-origin.y,
                             zoom=v.zoom if v.binoculars else 1.))

    def tick(self,v,step,elapsed):
        if not self.camp or self.proof!=2 or self.camp.area!=region(v):
            self.still=0.
            return
        x,z,yaw=v.camera[:3]
        tx,tz=self.point(40)
        if (step>.015 or not available(v) or math.dist((x,z),self.target())>2.5
                or abs(math.remainder(math.atan2(tx-x,tz-z)-yaw,math.tau))>.6 or not self.visible(v)):
            self.still=0.
            return
        self.still+=max(0.,min(.3,elapsed))
        if self.still>=self.dwell:
            self.proof=3
            self.tracking+=1
            v.photo_hint=NAMES[self.species()].title()+' logged · return to camp'
            v.hint_until=v.age+5
            v.career.save(v)

    def rows(self,v):
        if not available(v):return
        p=self.nearby(v)
        c=self.camp
        h=v.career.household
        if c and c.area==region(v):
            if self.proof<3:
                if math.dist(self.target(),v.camera[:2])>2.5:
                    yield 'Follow trail · '+self.hint(v).split(' · ',1)[1],'follow'
                elif self.proof<2:
                    label=(SIGNS if self.proof==0 else CLUES)[self.species()]
                    yield 'Inspect '+label,'inspect'
            if c!=p:yield f'Walk back to camp · {c.distance(v.camera):.0f} m','return'
            else:
                if self.proof in (3,4):
                    if not self.meal:
                        yield 'Cook trail supper · 1 packed ration','cook'
                        for item in ('Tomato','Trail mix','Eggs','Berries'):
                            if h.count(item):yield 'Share '+item+' · pantry','food '+item
                    else:yield 'Sleep until morning · '+('finish trip' if self.nights==2 else 'next day'),'sleep'
                if self.proof<3 or self.proof==5:
                    yield ('Tend nursery instead of tracking today' if p.flags&BED
                           else 'Repair shelter for the day'),'tend'
        if self.crew or carrying(v):return
        if p and v.career.circle.guest is None:
            yield 'Invite Rowan · camp together','rowan'
            yield 'Invite Jules · camp together','jules'
        if not p:
            if len(self.sites)<MAX_SITES:yield 'Mark a clearing · 4 m ahead','mark'
            if region(v)!='sound':yield 'Scout for level ground','scout'
            nearest=self.nearby(v,math.inf)
            if nearest and nearest!=c:
                bearing=math.atan2(nearest.x-v.camera[0],nearest.z-v.camera[1])
                yield f'Return to clearing · {nearest.distance(v.camera):.0f} m · {math.degrees(bearing)%360:03.0f}°','nearest'
        else:
            if p.gathered!=self.day and self.wood<30:yield 'Gather fallen poles & cordage','gather'
            if self.wood>=2:
                if not self.tools&HATCHET:yield 'Make stone hatchet · 2 poles','axe'
                if not self.tools&SPADE:yield 'Carve digging stick · 2 poles','dig'
                if self.craft>=3 and not self.tools&SAW:yield 'Build frame saw · 2 poles','saw'
            if not p.flags&SHELTER:
                if self.tools&HATCHET and self.wood>=4:yield 'Build cedar lean-to · 4 poles','shelter'
            elif not c and self.day<999997:
                if not v.career.journal.trip and not (p.yard and 0<p.yard.stage<ROOF):yield 'Begin three-day trip','begin'
                yield 'Rest overnight · advance one day','rest'
            if self.tools&SPADE and not p.flags&BED:yield 'Dig a garden bed','bed'
            if p.flags&BED:
                if not p.sow:
                    if not p.plot or not p.plot.crop:yield 'Plant tomatoes · Seed & feed or saved seed','sow'
                    yield from kitchen_garden.rows(v,p)
                elif self.day-p.sow>=2 and h.count('Tomato')<=96:yield 'Harvest tomatoes','harvest'
                if not p.planted:yield 'Plant a sapling','plant'
                elif self.day-p.planted>=3 and self.tools&HATCHET and self.wood<=22:
                    yield 'Fell managed tree · leave stump','cut'
            if self.tools&HATCHET and not p.flags&RACK and self.wood>=2:yield 'Build drying rack · 2 poles','rack'
            if p.flags&RACK:
                if p.stacked and self.day>p.stacked and h.count('Dry firewood')<=96:yield 'Bundle dry firewood','bundle'
                if not p.stacked and self.wood>=2:yield 'Split and stack wood · 2 poles','stack'
            if p!=c:yield ('Dismantle cabin & woodlot' if p.yard else 'Dismantle clearing'),'remove'
        if region(v)=='sound' and self.tools&HATCHET and self.wood<=22:
            if closest(v.career.edits,*v.camera[:2],('fir',),4):yield 'Fell your planted fir','fir'
        if self.tools&SAW and self.wood>=4:
            for item in ('Bench','Planter','Shelf'):
                if h.count(item)<99:yield 'Make '+item.lower()+' for home · 4 poles',item.lower()
        if c:yield 'End trip · keep camp','stop'

    def select(self,v,action):
        if action not in (a for _,a in self.rows(v)):return 'Check your position and supplies'
        from pnw.domestic import INDEX
        from pnw.field_trips import CAMPING,SUPPER,HIKE,NEIGHBORS
        career=v.career
        club=career.circle
        h=career.household
        p=self.nearby(v)
        note='Fieldbook updated'
        if action=='scout':
            v.path_name='Scout clearing'
            v.path_origin=v.camera[:2]
            v.path_steps=[]
            v.destination=None
            v.path_search=scout(v)
            v.trail.guiding=v.trail.free_look=v.cruise=False
            return 'Scouting dry ground'
        if action=='mark':
            x,z,yaw=v.camera[:3]
            p=Site(region(v),round(x+4*math.sin(yaw),2),round(z+4*math.cos(yaw),2),math.remainder(yaw,math.tau))
            if any(s.area==p.area and (s.distance((p.x,p.z))<9 or
                       (s.yard and math.dist((p.x,p.z),s.yard.location(s,1))<8)) for s in self.sites) or not clearing(v,p):
                return 'Face clear, level ground · avoid water and structures'
            self.sites.append(p)
            note='Clearing marked · gather poles here'
        elif action in ('nearest','return','follow'):
            if action=='nearest':target=self.nearby(v,math.inf).frame.point(0,-4)
            elif action=='return':target=self.point(0)
            else:target=self.target()
            # Far camps survive a relaunch. Recheck a short leg each time
            # rather than blocking on a whole valley's worth of height probes.
            x,z=v.camera[:2]
            distance=math.dist((x,z),target)
            if distance>100:
                target=(x+(target[0]-x)*90/distance,z+(target[1]-z)*90/distance)
                return direct(v,target,'Approach clearing')
            return direct(v,target,'Field trail' if action=='follow' else 'Field camp')
        elif action=='inspect':
            note=(SIGNS if self.proof==0 else CLUES)[self.species()]+' · '+NAMES[self.species()]
            self.proof+=1
            self.still=0.
        elif action in ('rowan','jules'):
            note=club.invite(int(action=='jules'))
            if self.camp:self.friend=club.guest
        elif action=='gather':
            p.gathered=self.day
            self.wood=min(30,self.wood+(12 if club.guest is not None else 10))
            note=f'{self.wood} poles · craft tools or build'
        elif action in ('axe','dig','saw','shelter','rack','bench','planter','shelf'):
            self.wood-=4 if action in ('shelter','bench','planter','shelf') else 2
            self.craft+=1
            if action=='shelter':
                p.flags|=SHELTER
                club.remember(CAMPING)
                note='Shelter ready · rest or start a trip'
            elif action=='rack':p.flags|=RACK
            elif action in ('bench','planter','shelf'):
                h.stock[INDEX[action.title()]]+=1
                note=action.title()+' packed · place it at home'
            else:
                self.tools|={'axe':HATCHET,'dig':SPADE,'saw':SAW}[action]
                note='Tool made · craft skill '+str(self.craft)
        elif action=='bed':
            p.flags|=BED
            self.growing+=1
            note='Bed dug · ready for planting'
        elif action=='plant':
            p.planted=self.day
            p.flags&=~STUMP
            note='Sapling planted · matures in three days'
        elif action=='inspect_bed':
            return 'Ready to pick' if p.plot.growth==kitchen_garden.CROPS[p.plot.crop][2] else 'Rest overnight to grow'
        elif action=='irrigate':
            self.crew=Shift(p,garden=True)
            return 'Friend tending garden'
        elif action=='water':
            p.plot.wet=1
            x,z=p.frame.point(1.84,-1.53)
            self.stroke=(16,v.age+1.4,math.atan2(x-v.camera[0],z-v.camera[1]))
            note='Bed watered until morning'
        elif action=='pick':
            bed=p.plot
            key,label,_=kitchen_garden.CROPS[bed.crop]
            h.stock[INDEX[key]]+=bed.amount
            note=f'{bed.amount} {label} added to the kitchen'
            self.growing+=1
            p.plot=kitchen_garden.Plot(0,previous=bed.crop)
        elif action=='sow' or action.startswith('seed'):
            if h.count('Seed & feed'):h.stock[INDEX['Seed & feed']]-=1
            elif self.growing<2:return 'Bring Seed & feed or learn nursery care'
            if action=='sow':
                p.sow=self.day
                p.plot=None
                note='Sown · harvest in two days'
            else:
                p.plot=kitchen_garden.Plot(int(action[-1]),previous=p.plot.previous if p.plot else 0)
                note='Sown · water before resting or wait for rain'
        elif action=='harvest':
            p.sow=0
            h.stock[INDEX['Tomato']]+=3
            self.growing+=1
            note='Three tomatoes added to the kitchen'
        elif action=='tend':
            if p.flags&BED:
                self.growing+=1
                note='Nursery shift complete · seed saved'
            else:
                self.craft+=1
                note='Shelter roof patched'
            self.proof=4
        elif action in ('cut','fir'):
            if action=='cut':
                p.planted=0
                p.flags|=STUMP
            else:
                career.edits.remove(closest(career.edits,*v.camera[:2],('fir',),4))
                career.edition+=1
            amount=8 if self.tools&SAW else 5
            self.wood+=amount
            self.craft+=1
            note=f'+{amount} poles · replant to renew'
        elif action=='stack':
            self.wood-=2
            p.stacked=self.day
            note='Wood stacked · dry tomorrow'
        elif action=='bundle':
            p.stacked=0
            h.stock[INDEX['Dry firewood']]+=3
            note='Three bundles in your pack'
        elif action=='remove':
            if self.base>self.sites.index(p):self.base-=1
            self.sites.remove(p)
            note='Clearing removed'
        elif action=='begin':
            self.base=self.sites.index(p)
            self.friend=club.guest if club.guest is not None else -1
            self.proof=self.nights=self.meal=0
            self.new_day(v)
            note='Three rations packed · follow tracks or tend the nursery'
        elif action=='cook' or action.startswith('food '):
            if action!='cook':h.stock[INDEX[action[5:]]]-=1
            self.meal=1
            club.remember(SUPPER)
            note='Supper with '+NEIGHBORS[club.guest] if club.guest is not None else 'Supper at dusk'
        elif action in ('sleep','rest'):
            for site in self.sites:
                if site.plot:site.plot.overnight(site.area==region(v) and v.weather in (2,5))
            self.day+=1
            v.stamina=1.
            note=f'Morning · field day {self.day}'
            if action=='sleep':
                if self.proof==3:self.surveys|=1<<self.nights
                else:self.restorations|=1<<self.nights
                self.nights+=1
                self.meal=0
                if self.nights==3:
                    club.remember(HIKE)
                    ending=0 if self.surveys==7 else 1 if self.restorations==7 else 2
                    self.awards|=1<<ending
                    note=('Wildlife survey','Camp stewardship','Mixed field trip')[ending]+' complete'
                    if club.guest is not None:note+=' · '+NEIGHBORS[club.guest]
                    self.end()
                else:self.new_day(v)
        elif action=='stop':
            self.end()
            note='Trip ended · shelter kept'
        if action not in ('gather','axe','saw','dig','rowan','jules','bench','shelf','planter','inspect'):
            self.revision+=1
        career.save(v)
        return note

    def new_day(self,v):
        self.proof=0
        self.still=0.
        self.subject=None
        self.alerts.clear()
        if not self.find_trail(v):
            self.proof=5  # A blocked trail still requires a shift at camp.

    def end(self):
        self.base=self.friend=-1
        self.nights=self.proof=self.surveys=self.restorations=self.meal=0
        self.subject=None
        self.alerts.clear()
