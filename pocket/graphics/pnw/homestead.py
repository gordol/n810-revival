"""Local timber supply, shared work orders and walkable cabin foundations."""
from dataclasses import dataclass
import math

from pnw.world_edits import Edit

# Each list entry consumes one pair of milled planks, in construction order.
PARTS=('stone footings','floor joists & decking','corner posts','back wall',
       'west wall','east wall','open doorway','gable trusses','west roof',
       'east roof','bunk & stove','joinery bench')
PIT=2
FLOOR=PIT+2
ROOF=PIT+10
SHOP=PIT+len(PARTS)
CUT=-2
STUMP=0


@dataclass
class Yard:
    angle:float
    trees:list
    stage:int=0
    logs:int=0
    boards:int=0
    load:int=0

    def valid(self,day):
        return (type(self.angle) in (int,float) and abs(self.angle)<=math.pi
                and type(self.trees)==list and len(self.trees)==3
                and all(type(t)==int and CUT<=t<=day for t in self.trees)
                and all(type(i)==int and 0<=i<=limit for i,limit in
                        ((self.stage,SHOP),(self.logs,12),(self.boards,48),(self.load,3)))
                and (not self.load or (self.trees[self.load-1] in (-1,0) and self.logs<12)))

    def grove(self,p):
        return Edit('camp',*p.frame.point(0,-4),self.angle)

    def location(self,p,i,reach=7.):
        return self.grove(p).point((i-1)*2.4,reach)

    def task(self,b):
        if self.load:return 'unload'
        if self.stage<PIT:return 'dig'
        if self.boards>=2 and self.stage<SHOP:return 'build'
        if self.logs and self.boards<=44:return 'mill'
        if self.stage==SHOP:return ''
        for i,t in enumerate(self.trees):
            if t<0:return f'load{i}'
            if t and b.day-t>=3:return f'cut{i}'
        return ''

    def station(self,p,task):
        if task.startswith(('load','cut','tree')):
            return self.location(p,int(task[-1]),5.6)
        if task in ('mill','unload'):return p.frame.point(-1.,-2.85)
        return p.frame.point(0,-2.45)


def lay_out(v,p):
    from pnw.fieldcraft import walkable,clearing,Site
    # The trees fall toward the staging area. Check both the trees and
    # the route back to the sawbuck before allocating any stock.
    for turn in (0,.54,-.54,1.,-1.):
        y=Yard(math.remainder(p.yaw+math.pi+turn,math.tau),[v.career.fieldbook.day]*3)
        start=p.frame.point(0,-4)
        if not clearing(v,Site(p.area,*y.location(p,1),y.angle)):continue
        if any(s.area==p.area and s.distance(y.location(p,1))<8 for s in v.career.fieldbook.sites if s is not p):continue
        if all(walkable(v,start,y.location(p,i)) and
               walkable(v,y.location(p,i),y.station(p,'mill')) for i in range(3)):
            return y


def local(v):
    from pnw.fieldcraft import region
    b=v.career.fieldbook
    area=region(v)
    for p in b.sites:
        if p.area!=area:continue
        if p.yard and math.dist(v.camera[:2],p.yard.location(p,1))<5:return p
    return b.nearby(v,7)


def carrying(v):
    from pnw.fieldcraft import region
    return any(p.yard and p.yard.load and p.area==region(v) for p in v.career.fieldbook.sites)


def duty(task):
    if task.startswith('cut'):return 11
    if task.startswith('load'):return 15
    if task.startswith('join '):return 14
    return {'dig':12,'fill':12,'mill':13,'build':14}.get(task,6)


def rows(v):
    from pnw.fieldcraft import SPADE,HATCHET,SAW,SHELTER,available
    if not available(v):return
    b=v.career.fieldbook
    p=local(v)
    if b.crew:
        yield 'Stop work · return any load to the stump','cancel'
        return
    if b.camp:return
    if carrying(v):
        if not p or not p.yard or not p.yard.load:
            yield 'Return timber to stump','drop'
            return
        if p.distance(v.camera)<6:yield 'Unload at sawbuck','unload'
        else:yield 'Walk to sawbuck','back'
        return
    if not p:return
    if not p.yard:
        if p.flags&SHELTER and b.tools&SPADE and b.tools&HATCHET:
            yield 'Plant woodlot · three firs','start'
        return
    y=p.yard
    at_site=p.distance(v.camera)<6
    if at_site:
        if y.logs and y.boards<=44:yield 'Saw log · '+('4' if b.tools&SAW else '2')+' planks','mill'
        if y.stage<PIT:
            yield ('Dig foundation · take down lean-to' if not y.stage else 'Deepen cut to 70 cm'),'dig'
        if 0<y.stage<=PIT:yield 'Backfill excavation','fill'
        if PIT<=y.stage<SHOP and y.boards>=2:yield 'Build '+PARTS[y.stage-PIT]+' · 2 planks','build'
        u,d=p.frame.local(*v.camera[:2])
        inside=abs(u)<1.4 and abs(d)<1.22
        if inside:yield 'Walk out to yard','back'
        if y.stage==SHOP and y.boards>=2 and inside:
            for item in ('Shelf','Table','Planter','Bench'):
                if v.career.household.count(item)<99:yield 'Join '+item+' · 2 planks','join '+item
        if v.career.circle.guest is not None and not y.load and y.task(b):
            yield 'Ask friend to work the site','help'
        if not inside and y.stage:
            yield ('Walk into cabin' if y.stage>=FLOOR else 'Step into excavation'),'enter'
    else:yield 'Walk to sawbuck','back'
    for i,t in enumerate(y.trees):
        near=math.dist(v.camera[:2],y.location(p,i))<=2.55
        if not near:
            if t<=0 or b.day-t>=3:yield f'Walk to fir {i+1}',f'tree{i}'
        elif t==STUMP:yield f'Replant fir {i+1}',f'plant{i}'
        elif t<0 and y.logs<12:yield f'Shoulder log · fir {i+1}',f'load{i}'
        elif t>0 and b.day-t>=3:yield f'Fell fir {i+1}',f'cut{i}'


def place(v,target,yaw,pitch):
    from pnw.fieldcraft import direct
    v.career.fieldbook.look=(yaw,pitch)
    return direct(v,target,'Work site')


def select(v,action):
    from pnw.domestic import INDEX
    if action not in (key for _,key in rows(v)):return 'Check position and materials'
    b=v.career.fieldbook
    p=local(v)
    if action=='cancel':
        b.crew=None
        return 'Shift ended'
    if action=='drop':
        from pnw.fieldcraft import region
        y=next(s.yard for s in b.sites if s.area==region(v) and s.yard and s.yard.load)
        y.trees[y.load-1]-=1
        y.load=0
        changed(v)
        return 'Load returned'
    y=p.yard
    if action=='start':
        y=lay_out(v,p)
        if not y:return 'No safe haul route · try an open clearing'
        p.yard=y
        note='Firs planted · mature after three field nights'
    elif action.startswith('tree'):return place(v,y.station(p,action),y.angle,.1)
    elif action=='back':
        if y.load:return place(v,y.station(p,'unload'),p.yaw-math.pi/2,.5)
        return place(v,p.frame.point(0,-4),p.yaw,.23)
    elif action=='enter':return place(v,p.frame.point(0,0),p.yaw,.36 if y.stage>=FLOOR else .85)
    elif action=='help':
        b.crew=Shift(p)
        return 'Crew started · stay nearby'
    elif action.startswith('plant'):
        y.trees[int(action[-1])]=b.day
        note='Fir replanted'
    elif action.startswith('join '):
        y.boards-=2
        v.career.household.stock[INDEX[action[5:]]]+=1
        b.craft+=1
        note='Finished '+action[5:]+' · packed for home'
    elif action=='fill':
        y.stage-=1
        note='Soil replaced'
    elif action.startswith('load'):
        y.load=int(action[-1])+1
        y.trees[y.load-1]+=1
        note='Carrying log · walk to sawbuck'
    else:
        note=work(b,p,action)
    b.stroke=None
    if duty(action)>10:
        a,c=work_target(p,action)
        b.stroke=duty(action),v.age+1.35,math.atan2(a-v.camera[0],c-v.camera[1])
    changed(v)
    return note


def work_target(p,task):
    if task.startswith(('load','cut')):return p.yard.location(p,int(task[-1]))
    if task=='water':return p.frame.point(1.84,-1.53)
    if task in ('mill','unload'):return p.frame.point(-1.88,-3.04)
    if task.startswith('join '):return p.frame.point(.85,.68)
    return p.x,p.z


def changed(v):
    v.career.fieldbook.revision+=1
    v.career.save(v)


def work(b,p,task):
    from pnw.fieldcraft import SAW
    y=p.yard
    if task=='dig':
        y.stage+=1
        return f'Excavated {35*y.stage} cm'
    if task=='build':
        y.boards-=2
        y.stage+=1
        b.craft+=1
        return PARTS[y.stage-PIT-1].capitalize()+' complete'
    if task=='mill':
        y.logs-=1
        y.boards+=4 if b.tools&SAW else 2
        b.craft+=1
        return f'{y.boards} planks ready'
    if task=='unload':
        y.load=0
        y.logs+=1
        return f'{y.logs} logs at sawbuck'
    if task.startswith('cut'):
        y.trees[int(task[-1])]=CUT
        return 'Fir down · two lengths to haul'
    raise ValueError(task)


@dataclass
class Shift:
    """A carried length stays reserved on the stump until delivered.

    Leaving or reloading cancels only the uncommitted leg. Stock, work and
    felled trees are durable after every completed operation.
    """
    site:object
    carry:int=-1
    timer:float=0.
    task:str=''
    pose:tuple=()
    garden:bool=False

    @property
    def duty(self):
        if self.carry>=0:return 17 if self.timer else 10
        if not self.timer:return 6
        return 16 if self.garden else duty(self.task)

    def step(self,v,elapsed):
        from pnw.fieldcraft import available,region
        b=v.career.fieldbook
        club=v.career.circle
        p=self.site
        y=p.yard
        if (club.guest is None or not available(v) or p.area!=region(v)
                or p.distance(v.camera)>25 or p not in b.sites):
            b.crew=None
            return
        if club.last is None:return
        if self.garden:self.task='water'
        else:self.task='unload' if self.carry>=0 else y.task(b)
        if not self.task:
            b.crew=None
            v.photo_hint='Shift finished · '+('workshop ready' if y.stage==SHOP else 'wait for timber')
            v.hint_until=v.age+4
            return
        start=club.last
        dest=p.frame.point(1.,-1.8) if self.garden else y.station(p,self.task)
        # Approach broadside to set the length on the two crossed trestles.
        if self.task=='unload':dest=p.frame.point(-1.88,-3.98)
        # Pass beside the player instead of crossing through the camera.
        x,z=v.camera[:2]
        if math.dist(dest,(x,z))<1.:
            if self.task=='unload':dest=p.frame.point(-1.88,-2.58)
            elif self.task=='mill':dest=p.frame.point(-1.88,-4.)
            elif self.garden:dest=p.frame.point(1.84,-2.77)
            elif self.task.startswith(('cut','load')):
                dest=y.location(p,int(self.task[-1]),8.1)
            else:dest=p.frame.point(1.05,-2.25)
        ax,az=start[0]-x,start[1]-z
        dx,dz=dest[0]-start[0],dest[1]-start[1]
        t=min(1.,max(0.,-(ax*dx+az*dz)/max(.01,dx*dx+dz*dz)))
        if .01<t<.99 and math.hypot(ax+dx*t,az+dz*t)<1. and math.hypot(ax,az)>.01:
            side=1 if ax*dz-az*dx>=0 else -1
            length=math.hypot(dx,dz)
            dest=(x+side*dz*1.24/length,z-side*dx*1.24/length)
        dist=math.dist(start,dest)
        dt=max(0.,min(.2,elapsed))
        if dist>.04:
            delta=min(dist,dt*(1.32 if self.carry>=0 else 1.85))
            club.last=tuple(a+(z-a)*delta/dist for a,z in zip(start,dest))
            club.phase=(club.phase+delta*8)%12
            face=dest
            phase=club.phase
        else:
            face=work_target(p,self.task)
            self.timer+=dt
            phase=14.36-.31*math.cos(self.timer*8)
            if self.timer>=(2.2 if self.task.startswith('cut') else 1.25):
                if self.garden:
                    p.plot.wet=1
                    b.crew=None
                    v.photo_hint='Garden watered'
                    v.hint_until=v.age+2
                    changed(v)
                    return
                if self.task.startswith('load'):
                    self.carry=int(self.task[-1])
                else:
                    if self.carry>=0:
                        y.trees[self.carry]+=1
                        self.carry=-1
                    v.photo_hint=work(b,p,self.task)
                    v.hint_until=v.age+2
                    changed(v)
                self.timer=0.
        x,z=club.last
        self.pose=(x,z,math.atan2(face[0]-start[0],face[1]-start[1]),phase)


def depth(y,u,d):
    # Rounded shovel cuts with a shallow entry ramp on the near side.
    a=math.atan2(d/1.28,u/1.5)
    radius=((u/1.5)**4+(d/1.28)**4)**.25
    rim=.92+.032*math.sin(a*7)+.019*math.sin(a*13+.8)+.012*math.cos(a*23)
    width=.31+.052*math.sin(a*5)+.32*max(0.,-math.sin(a))**12
    t=min(1.,max(0.,(rim-radius)/width))
    return .35*min(y.stage,PIT)*t*t*(3-2*t)


def floor(v,x,z,base):
    from pnw.fieldcraft import region
    area=region(v)
    for p in v.career.fieldbook.sites:
        if not p.yard or not p.yard.stage or p.area!=area or abs(x-p.x)>2 or abs(z-p.z)>2:continue
        u,d=p.frame.local(x,z)
        if p.yard.stage>=FLOOR and abs(u)<=1.51 and abs(d)<=1.29:
            return v.terrain_height(p.x,p.z)+.23
        return base-depth(p.yard,u,d)
    return base


def blocked(v,x,z):
    from pnw.fieldcraft import region
    for p in v.career.fieldbook.sites:
        if not p.yard or p.area!=region(v) or abs(x-p.x)>2 or abs(z-p.z)>2:continue
        u,d=p.frame.local(x,z)
        s=p.yard.stage
        if s>=6 and abs(d-1.16)<.23 and abs(u)<1.68:return True
        if s>=7 and abs(u+1.39)<.23 and abs(d)<1.39:return True
        if s>=8 and abs(u-1.39)<.23 and abs(d)<1.39:return True
        if s>=9 and abs(d+1.16)<.23 and .43<abs(u)<1.67:return True
    return False


def title(v):
    b=v.career.fieldbook
    if b.crew:return 'Crew · '+b.crew.task
    if b.camp:return 'Finish the trip before building'
    p=local(v)
    if carrying(v) and (not p or not p.yard):return 'Return to your sawbuck or release the load'
    if not p or not p.yard:return 'Fieldcraft · build a shelter, hatchet & digging stick'
    y=p.yard
    wait=min((max(0,3+t-b.day) for t in y.trees if t>0),default=0)
    status=f'{y.logs} logs · {y.boards} planks · cabin {y.stage}/{SHOP}'
    if y.load:return 'Carrying timber · '+status
    if wait:return status+f' · rest {wait} nights'
    return status
