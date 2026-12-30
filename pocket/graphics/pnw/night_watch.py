"""An optional overnight trip on the mapped Ohanapecosh reach."""
from dataclasses import dataclass
import math

from pnw.river_camp import CAMP,SUPPLIES,RING
from pnw.river_explore import OTTER_POOL
from pnw.river_walk import BUSHES,FOX

BANK=(8.,8.)
HEARTH=(CAMP[0]-2.2,CAMP[1]+5.)
OTTER='north_american_river_otter'
# Leave the bank and the game trail clear. The animal, not this waypoint,
# must be in frame when the native visibility query accepts a photograph.
HIDES={'fox':('Fox clearing',(FOX[0],FOX[1]-12.)),
       OTTER:('Otter bank',(OTTER_POOL[0]-8.8,OTTER_POOL[1]))}
BITS={'fox':1,OTTER:2}
FIELD_LOGS={1:9,2:10,3:11}


@dataclass
class Watch:
    warmth:float=88.
    hydration:float=78.
    energy:float=76.
    wet:float=0.
    fuel:float=0.
    cooking:float=0.
    water:int=0
    wood:int=2
    restocked:int=0
    berries:int=0
    snacks:int=0
    supper:int=0
    photos:int=0
    trout:int=0
    catch:int=0
    supplies:int=0
    built:int=0

    def __post_init__(self):
        for n in (self.warmth,self.hydration,self.energy,self.wet,self.fuel,self.cooking):
            if type(n) not in (float,int) or not 0<=n<=100:raise ValueError('Invalid watch conditions')
        for n,limit in ((self.water,3),(self.wood,3),(self.restocked,1),(self.berries,7),(self.snacks,2),(self.supper,1),
                        (self.photos,3),(self.trout,1),(self.catch,1),(self.supplies,7),(self.built,1)):
            if type(n)!=int or not 0<=n<=limit:raise ValueError('Invalid watch inventory')
        self.still=0.

    def resume(self,v):
        if self.catch or self.trout:
            v.fishing.kept_brook=True
            v.fishing.brook_available=bool(self.catch)
        v.supplies=self.supplies
        v.tent=v.camp_built=bool(self.built)
        v.trail.picked.update(p for i,p in enumerate(BUSHES) if self.berries&(1<<i))

    def target(self,stage):
        return {2:'fox',3:OTTER}.get(stage)

    def at_hide(self,v,stage):
        key=self.target(stage)
        return bool(key and math.dist(v.camera[:2],HIDES[key][1])<=5)

    def at_camp(self,v):
        return v.camp_built and v.tent and math.dist(v.camera[:2],CAMP)<6

    @property
    def pace(self):
        return .58+.42*min(1.,min(self.energy,self.hydration,self.warmth)/35.)

    def light(self,daylight,stage):
        if stage>=2:return .58
        if self.supper:return .19
        if not self.cooking:return daylight
        t=self.cooking/6.
        return .19+(daylight-.19)*t*t*(3.-2.*t)

    def condition(self):
        return f'Warmth {self.warmth:.0f} · Dry {100-self.wet:.0f} · Water {self.hydration:.0f} · Energy {self.energy:.0f}'

    def hint(self,v,stage):
        if v.regional:return 'Explore · Return to Ohanapecosh'
        if not self.built or not v.tent:return 'Expeditions · gather supplies and build camp'
        if self.cooking:return f'Supper on the stove · {math.ceil(self.cooking)}s'
        if self.fuel:return f'Campfire · {math.ceil(self.fuel)}s · douse before leaving'
        if min(self.warmth,self.energy)<20:return 'Cold or tired · return to camp for shelter'
        if not self.water and not self.supper:return 'Expeditions · filter water at the trout bank'
        if self.hydration<25 and (self.supper or self.water>1):return 'Drink from your flask' if self.water else 'Refill at the trout bank'
        if v.fishing.brook_available and not self.supper:return 'Camp · cook your catch'
        if not self.berries and not self.supper:return 'Gather berries or catch a brook trout'
        if not self.supper:return 'Camp · cook berry porridge'
        if stage==1:return 'Expeditions · choose a dusk patrol'
        if stage==4:return 'Return to camp · turn in or stay out'
        key=self.target(stage)
        if key:
            name,point=HIDES[key]
            if math.dist(v.camera[:2],point)>5:return f'{name} · {math.dist(v.camera[:2],point):.0f} m · Expeditions'
            if self.still<2:return 'Stand still · let the wildlife settle'
            return 'Camera · photograph the '+('fox' if key=='fox' else 'river otter')
        return 'Walk to base camp'

    def tick(self,v,j,step,elapsed):
        if v.regional or v.radio_ride:
            self.still=self.fuel=0.
            return
        dt=min(.5,max(0.,elapsed))
        distance=step if 0<=step<5 else 0.
        shelter=self.at_camp(v)
        if self.supplies!=v.supplies or self.built!=int(v.camp_built) or self.catch!=v.fishing.brook_available:
            self.catch=int(v.fishing.brook_available)
            self.supplies=v.supplies
            self.built=int(v.camp_built)
            v.career.save(v)
        if shelter and j.stage==0:j.progress(v,'Camp ready · fill a flask at the trout bank')
        if step>.015:self.still=0.
        else:self.still+=dt
        rain={2:.44,5:1.25,6:.32}.get(v.weather,0.)
        if not shelter:
            if self.cooking:
                self.water=min(3,self.water+1)
                v.photo_hint='Cooking interrupted · return to the stove'
                v.hint_until=v.age+3
            self.fuel=self.cooking=0.
        self.fuel=max(0.,self.fuel-dt*(1.+rain*.6))
        dry=3. if self.fuel else 1. if shelter else .10
        self.wet=min(100.,max(0.,self.wet+dt*((0. if shelter else rain)-dry)))
        chill=.035+.002*self.wet+.12*(v.season==2 or v.weather==6)+.05*(j.stage>=2)
        heat=2.4 if self.fuel else .61 if shelter else .04*distance/max(.01,dt)
        self.warmth=min(100.,max(0.,self.warmth+dt*(heat-chill)))
        self.energy=max(0.,self.energy-.041*dt-distance*(.14 if distance>3*dt else .085))
        self.hydration=max(0.,self.hydration-.056*dt-distance*.12)
        if self.cooking:
            self.cooking=max(0.,self.cooking-dt)
            if not self.cooking:
                self.supper=1
                if self.trout:
                    self.catch=0
                    v.fishing.brook_available=False
                meal='Brook trout' if self.trout else 'Hot porridge'
                self.energy=self.warmth=100.
                self.hydration=min(100.,self.hydration+22)
                from pnw.field_trips import SUPPER
                v.career.circle.remember(SUPPER)
                j.progress(v,meal+' · choose your watch at camp',stage=j.stage)

    def photo(self,v,j,key):
        if key!=self.target(j.stage) or v.regional:return
        if not self.at_hide(v,j.stage) or self.still<2:
            v.photo_hint='Photo saved · hold still at the lookout for 2s'
            return
        self.photos|=BITS[key]
        j.progress(v,'Survey photo saved · return to camp',stage=4)

    def actions(self,v,j):
        if v.regional:return
        p=v.camera[:2]
        home=self.at_camp(v)
        if not v.camp_built:
            for i,(name,x,z) in enumerate(SUPPLIES):
                if v.supplies&(1<<i):continue
                if math.dist(p,(x,z))<4.5:yield 'Gather '+name,'collect',i
                else:yield 'Walk to '+name,'walk',(x,z)
                break
            else:
                if math.dist(p,CAMP)<6:yield 'Build camp','collect',None
                else:yield 'Walk to camp','walk',HEARTH
            return
        if not home:
            if math.dist(p,CAMP)<6:yield 'Pitch tent','pitch',None
            else:yield 'Walk to camp','walk',HEARTH
        if self.cooking:return
        pantry=v.career.household
        if pantry.count('Trail mix') and self.energy<95:
            yield 'Eat trail mix from supplies','mix',None
        if home and self.fuel:yield 'Douse the campfire','douse',None
        if self.water and self.hydration<90 and (self.supper or self.water>1):
            yield f'Drink · {self.water} in flask','drink',None
        if home:
            if not self.fuel and self.wood:yield f'Light campfire · {self.wood} logs','fire',None
            if self.wood<3 and pantry.count('Dry firewood'):
                yield 'Unpack dry firewood','unpack',None
            if self.water and v.fishing.brook_available and not self.supper:
                yield 'Cook brook trout · field stove','cook',1
            if self.water and self.berries and not self.supper:
                yield 'Cook berry porridge · field stove','cook',None
            if not self.fuel:
                yield 'Rest and dry off in tent','rest',None
                if self.supper and j.stage in (1,4):
                    if self.photos:yield 'Sleep until dawn · file photos','file',None
                    for key,(name,_) in HIDES.items():
                        if not self.photos&BITS[key]:yield 'Watch · '+name,'watch',key
        if self.fuel:return
        key=self.target(j.stage)
        if key:
            name,point=HIDES[key]
            yield 'Walk to '+name,'walk',point
            if home:yield 'Change patrol','change',None
        if self.water<3:
            if math.dist(p,BANK)<=2.5:yield 'Filter water · fill flask','filter',None
            else:yield 'Walk to trout bank','walk',BANK
        for i,point in enumerate(BUSHES):
            if self.berries&(1<<i):continue
            if math.dist(p,point)<2.5:yield 'Gather berries','pick',i
            else:yield 'Walk to berries','walk',point
            break
        if self.snacks:yield 'Eat trail berries','eat',None
        if self.wood<3 and not self.restocked:
            pile=SUPPLIES[-1][1:]
            if math.dist(p,pile)<2:yield 'Collect a split log','wood',None
            else:yield 'Walk to wood pile','walk',pile

    def select(self,v,j,action,arg):
        # Recheck range and inventory even when a menu was left open.
        row=next((row for row in self.actions(v,j) if row[1:]==(action,arg)),None)
        if not row:return
        note=row[0]
        if action=='walk':
            from pnw.field_trips import guide
            hazards=((*CAMP,2.1),(*RING,1.25),(CAMP[0]+1.7,CAMP[1]+2.,1.42))
            obstacles=tuple(o for o in hazards if self.built and math.dist(v.camera[:2],o[:2])>=o[2])
            guide(v,note[8:],arg,obstacles)
            return
        if action=='collect':
            v.camp_action(arg)
            self.supplies,self.built=v.supplies,int(v.camp_built)
            note=v.photo_hint
        elif action=='pitch':v.tent=True
        elif action=='filter':self.water=3
        elif action=='drink':
            self.water-=1
            self.hydration=min(100.,self.hydration+50)
        elif action=='pick':
            if self.berries:self.snacks+=1
            self.berries|=1<<arg
            v.trail.picked.add(BUSHES[arg])
        elif action=='wood':
            self.wood+=1
            self.restocked=1
        elif action=='fire':
            self.wood-=1
            self.fuel=75.
        elif action=='douse':self.fuel=0.
        elif action=='rest':
            self.energy=min(100.,self.energy+45)
            self.wet=max(0.,self.wet-35.)
            self.warmth=min(100.,self.warmth+25.)
            self.hydration=max(0.,self.hydration-10.)
        elif action in ('unpack','mix'):
            from pnw.domestic import INDEX
            v.career.household.stock[INDEX['Dry firewood' if action=='unpack' else 'Trail mix']]-=1
            if action=='unpack':self.wood+=1
            else:self.energy=min(100.,self.energy+35)
        elif action=='cook':
            self.catch=int(v.fishing.brook_available)
            self.trout=int(bool(arg))
            self.cooking=6.
            self.water-=1
        elif action=='eat':
            self.snacks-=1
            self.energy=min(100.,self.energy+22)
        elif action=='watch':
            j.progress(v,HIDES[arg][0]+' · approach quietly',stage=2 if arg=='fox' else 3)
            return
        elif action=='change':
            j.progress(v,'Back at camp',stage=4 if self.photos else 1)
            return
        elif action=='file':
            from pnw.field_trips import HIKE,ROWAN
            from pnw.professions import Labor
            ending=FIELD_LOGS[self.photos]
            note='Dawn · '+('Both photos filed' if self.photos==3 else 'Photo filed')
            if not j.ends&(1<<ending):
                pay=Labor('19-1023.00',90*self.photos.bit_count()).quote(v).pay
                v.wallet+=pay
                note+=f' · +${pay}'
            club=v.career.circle
            if club.guest is not None:club.remember(HIKE)
            elif self.photos==3:
                club.memories[ROWAN]|=HIKE
                club.propose(v,ROWAN,0)
                note+=' · Rowan invites you hiking'
            v.stamina=1.
            j.progress(v,note,ending)
            return
        j.progress(v,note,stage=j.stage)
