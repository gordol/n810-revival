"""Assignments on live roads and walking paths. No separate simulation clock."""
from bisect import bisect_right
from pnw.professions import Labor
import math

from pnw import house_jobs,block_jobs
from pnw.street_games import interpolate,obstructed
from pnw.street_jobs import mayhem_mode,callout

GEAR={'Motion sensor':1200,'Night vision':2800,'Scout drone':4800}
RUNS={'Title courier':('dealer','dmv','garage'),'Dealer transfer':('garage','dealer','dealer')}
LABOR={**house_jobs.LABOR,'Title courier':Labor('43-5021.00',45),'Dealer transfer':Labor('53-3033.00',60),
       'Courier escort':Labor('33-9032.00',60),'Police convoy':Labor('33-3051.00',90),
       'Lost operator':Labor('33-2011.00',120),'Hold the line':Labor('33-9032.00',60),
       'Relay recovery':Labor('49-2022.00',90)}
PAY={name:job.pay for name,job in LABOR.items()}
PAY.update({'Crew convoy':7200,'Blackout':6800})  # Mayhem prizes
CONVOYS=('Courier escort','Police convoy','Crew convoy')
RED=('Crew convoy','Blackout')


def path_near(view):
    """Find a continuous 60 m section, reachable from the current block."""
    here=view.camera[:2]
    routes=getattr(view.neighborhood,'foot_routes',())
    if hasattr(routes,'nearby'):routes=routes.nearby(*here)
    best=None
    for _,line,ends,*_ in routes:
        if not ends or ends[-1]<60:continue
        for i,(a,b) in enumerate(zip(line,line[1:])):
            length=ends[i+1]-ends[i]
            if length<.1:continue
            t=max(0.,min(1.,sum((p-u)*(v-u) for p,u,v in zip(here,a,b))/length**2))
            distance=math.dist(here,interpolate(a,b,t))
            if distance<180 and (not best or distance<best[0]):
                base=max(0.,min(ends[-1]-60,ends[i]+t*length-30))
                best=distance,line,ends,base
    return best


def formation(view):
    car=view.road
    if not car:return []
    nearby=[]
    level=view.walk_height(car.x,car.z)
    for key,b in view.traffic.bodies.items():
        dx,dz=b.x-car.x,b.z-car.z
        along=dx*math.sin(car.heading)+dz*math.cos(car.heading)
        across=dx*math.cos(car.heading)-dz*math.sin(car.heading)
        if (5<along<95 and abs(across)<7 and math.cos(car.heading-b.heading)>.8
                and abs(b.elevation-level)<2.7 and math.hypot(b.vx,b.vz)>1):
            nearby.append((along,key))
    return [key for _,key in sorted(nearby)[:2]]


def offers(view):
    from pnw import neighbors
    result={}
    e=neighbors.inside(view)
    if e and e.wings and not view.neighborhood.downstairs and view.career.household.order<0:
        request=neighbors.offer(view,e)
        if request:result[request.label()+' · '+request.name]='Neighbor meal'
    for route in block_jobs.offers(view):result[route.label()]=route
    for name,pay in PAY.items():
        if name in LABOR:pay=LABOR[name].quote(view).pay
        if name in RED and not mayhem_mode():continue
        result[f'{name}   +${pay}']=name
    if mayhem_mode():
        doors=sorted(getattr(view.neighborhood,'doors',()),key=lambda d:math.dist(view.camera[:2],(d.x,d.z)))
        bank=next((callout(d) for d in doors if d.kind=='bank' and callout(d).available(view)),None)
        if bank:result[f'Vault heist   +${bank.pay}   {bank.name}']=bank
    return result


def blackout_sites(hood,here):
    # The bulb may hang over the roadway in any direction. Keep the actual
    # bulb for lighting and count a post and its fixture as one objective.
    sites={p:p for p in getattr(hood,'utility_sites',())}
    for x,_,z,_ in getattr(hood,'lamps',()):
        bulb=x,z
        if bulb in getattr(hood,'solar_lamps',()):continue
        pole=next((p for p in sites if math.dist(bulb,p)<=1.2),bulb)
        sites[pole]=bulb
    return sorted(sites,key=lambda p:(math.dist(p,here),p)),sites


def start(view,name,client=None):
    if isinstance(name,block_jobs.Round):
        if view.career.target or view.sale or view.food_order or view.work_order or view.career.household.order>=0:
            return 'Finish your current job first'
        if not view.on_city_foot():return 'Start the round on foot'
        if not name.available(view):return 'Dispatch closed'
        m=Mission(name.name,view.camera[:2],name.quote(view).pay)
        m.route=name
        name.update(m,view)
        view.career.mission=m
        return ''
    if name=='Neighbor meal':
        from pnw import neighbors
        return neighbors.start(view)
    if name not in PAY or (name in RED and not mayhem_mode()):return 'Mission unavailable'
    if view.career.target or view.sale or view.food_order or view.work_order or view.career.household.order>=0:
        return 'Finish your current job first'
    if name in house_jobs.PAY:
        if not view.on_city_foot():return 'Continue on foot near houses'
        entry=house_jobs.nearby(view)
        if not entry:return 'Walk closer to a house with a full floor plan'
        mission=Mission(name,view.camera[:2])
        mission.house=house_jobs.HouseJob(mission,entry,client)
    elif name in RUNS:
        from pnw import town
        if not view.road or not view.road.has_cabin:return 'Enter a car first'
        start=view.road.x,view.road.z
        mission=Mission(name,start)
        mission.car=view.road
        mission.damage=view.road.damage
        for role in RUNS[name]:
            site=town.nearest(role,start,40000,exclude=start if mission.stops else None)
            if not site:return 'Need more mapped vehicle services nearby'
            start=site[1:]
            mission.stops.append((site[0],*town.curb(site)))
        mission.target=mission.stops[0]
        mission.title='Park at stop 1/3'
    elif name in CONVOYS:
        if not view.road or not view.road.has_car_camera:return 'Enter a car first'
        mission=Mission(name,(view.road.x,view.road.z))
        view.traffic.formation=[]
        mission.damage=view.road.damage
        mission.car=view.road
        mission.follow(view,0.)
    elif name=='Blackout':
        if view.time_mode!=2:return 'Choose Night under Time of day'
        from pnw import block_power
        lamps,bulbs=blackout_sites(view.neighborhood,view.camera[:2])
        if len(lamps)<3:return 'Find three street lights or poles'
        if not block_power.can_trip(view,lamps[2]):return 'Dispatch full or power already out'
        mission=Mission(name,view.camera[:2])
        mission.lamps=lamps[:3]
        mission.bulbs={p:bulbs[p] for p in mission.lamps}
        mission.target=('Grid prop 1/3',*lamps[0])
    else:
        path=path_near(view)
        if not path:return 'Move closer to a longer footpath'
        mission=Mission(name,view.camera[:2])
        mission.path=path
        mission.target=(name,*mission.point(mission.station()))
    if name in LABOR:mission.pay=LABOR[name].quote(view).pay
    view.career.mission=mission
    return ''


class Mission:
    def __init__(self,name,origin,pay=None):
        self.name=name
        self.origin=origin
        self.guide=None
        self.at_equipment=False
        self.target=None
        self.pay=PAY[name] if pay is None else pay
        self.dinner=None
        self.route=None
        self.progress=self.lost=self.hold=0.
        self.stage=0
        self.elapsed=0.
        self.down=set()
        self.incoming=[]
        self.stops=[]
        self.started=False
        self.partner=12.
        self.cover=12.
        self.path=None
        self.house=None
        self.title={'Lost operator':'Meet the operator','Hold the line':'Reach the command post',
                     'Relay recovery':'Face the relay','Blackout':'Face each marked prop'}.get(name,'Join the convoy')

    def point(self,at):
        _,line,ends,base=self.path
        at+=base
        i=min(len(line)-2,bisect_right(ends,at)-1)
        return interpolate(line[i],line[i+1],(at-ends[i])/max(.001,ends[i+1]-ends[i]))

    def station(self):
        if self.name=='Lost operator':return self.progress
        if self.name=='Relay recovery':return (0,30,60)[self.stage]
        return 30

    def finish(self,v,won):
        if v.career.mission is not self:return
        if not won and self.route:self.route.abandoned()
        v.career.mission=None
        v.traffic.formation=[]
        if won:
            v.wallet+=self.pay
            v.career.save(v)
        v.photo_hint=self.name+(' · +$'+str(self.pay) if won else ' · assignment lost')
        v.hint_until=v.age+5

    def follow(self,v,dt):
        if v.road is not self.car or self.car.damage>self.damage+.1:return self.finish(v,False)
        if not v.traffic.formation:
            count=1 if self.name=='Courier escort' else 2
            self.target=(self.name,self.car.x,self.car.z)
            self.title='Follow moving traffic to join'
            self.elapsed-=dt
            if self.elapsed>0:return
            self.elapsed=.5
            keys=formation(v)
            if len(keys)<count:return
            v.traffic.formation=keys[:count]
            self.origin=self.car.x,self.car.z
        group=[v.traffic.bodies.get(k) for k in v.traffic.formation]
        if not group or not all(group):return self.finish(v,False)
        car=self.car
        lead=group[0]
        self.target=(self.name,lead.x,lead.z)
        gaps=[math.hypot(b.x-car.x,b.z-car.z) for b in group]
        distance=math.dist(self.origin,(car.x,car.z))
        self.origin=car.x,car.z
        level=v.walk_height(car.x,car.z)
        if min(gaps)<5 or max(gaps)>110 or any(abs(b.elevation-level)>3 for b in group):
            self.lost+=dt
            self.title=f'Regroup · {max(0,12-int(self.lost))} s'
            if self.lost>=12:self.finish(v,False)
            return
        self.lost=0.
        # Credit only distance driven together, never a teleport or a stationary lead.
        self.progress+=min(distance,dt*max(0,car.speed),dt*math.hypot(lead.vx,lead.vz))
        goal=250 if len(group)==1 else 500
        self.title=f'Escort {int(self.progress)}/{goal} m'
        if max(gaps)>85:self.title+=f' · Close gap ({max(gaps):.0f} m)'
        elif min(gaps)<10:self.title+=' · Give space'
        if self.name=='Crew convoy' and self.progress>=goal/2 and not self.started:
            self.started=True
            car.alert_patrol(theft=True)
        if self.progress>=goal:self.finish(v,True)

    def update(self,v,dt):
        if v.career.mission is not self:return
        if self.route:return self.route.update(self,v)
        if self.dinner:return self.dinner.update(self,v)
        if self.house:return self.house.update(self,v,dt)
        if self.stops:
            car=v.road
            if self.name=='Dealer transfer' and (car is not self.car or car.damage>self.damage+.05):
                return self.finish(v,False)
            parked=(car and abs(car.speed)<.8 and getattr(car.bridge_roads,'deck',None) in (None,-1)
                    and math.dist((car.x,car.z),self.target[1:])<15)
            self.hold=self.hold+dt if parked else 0.
            if self.hold>=2:
                self.stage+=1
                if self.stage==len(self.stops):return self.finish(v,True)
                self.target=self.stops[self.stage]
                self.hold=0.
            self.title=f'Park {self.stage+1}/3 · {self.hold:.1f}/2 s'
            return
        if self.name in CONVOYS:return self.follow(v,dt)
        x,z,yaw=v.camera[:3]
        foot=v.on_city_foot()
        here=x,z
        near=math.dist(here,self.target[1:])
        if self.name=='Hold the line':
            if not self.started:
                if foot and near<5:self.started=True
                else:return
            self.elapsed+=dt
            self.partner+=max(-2*dt,min(2*dt,self.cover-self.partner))
            while self.stage<4 and self.elapsed>=self.stage*7:
                self.incoming.append((self.stage,60. if self.stage%2 else 0.))
                self.stage+=1
            active=[]
            for index,at in self.incoming:
                at+=dt*(2 if at<30 else -2)
                if abs(at-self.partner)<2:continue
                if foot and math.dist(here,self.point(at))<3:continue
                if abs(at-30)<1.5:return self.finish(v,False)
                active.append((index,at))
            self.incoming=active
            if not active and self.stage==4:return self.finish(v,True)
            if active:
                at=min(active,key=lambda item:abs(item[1]-30))[1]
                self.target=('Runner',*self.point(at))
                self.title=f'Intercept · wave {self.stage}/4'
            else:
                self.target=('Command post',*self.point(30))
                self.title='Regroup'
        elif self.name=='Lost operator':
            if foot and near<6:
                self.started=True
                self.progress=min(60.,self.progress+dt*1.65)
                self.target=('Operator',*self.point(self.progress))
                self.title=f'Escort · {int(60-self.progress)} m left'
                if self.progress>=60:self.finish(v,True)
            elif self.started:self.title='Operator waiting · stay within 6 m'
        else:
            target=self.target[1:]
            angle=math.atan2(target[0]-x,target[1]-z)
            walls=tuple(w for w in (v.street_walls,v.nearby_walls) if w)
            if v.scout:
                aimed=self.name=='Relay recovery' and v.scout.scanning(v,target,walls)
                prompt='Scan relay' if self.name=='Relay recovery' else 'Recall scout'
            else:
                aimed=(foot and near<14 and (near<2 or math.cos(angle-yaw)>.91)
                       and not obstructed(here,target,near,v.walk_height,walls))
                prompt='Aim on foot'
            self.hold=self.hold+dt if aimed else 0.
            self.title=f'{prompt} · {self.hold:.1f}/2 s'
            if self.hold<2:return
            if self.name=='Blackout':
                if not mayhem_mode() or v.time_mode!=2:return self.finish(v,False)
                self.down.add(self.bulbs[target])
            self.stage+=1
            self.hold=0.
            if self.stage==3:
                if self.name=='Blackout':
                    from pnw import block_power
                    if not block_power.can_trip(v,target):
                        self.finish(v,False)
                        v.photo_hint='Blackout cancelled · dispatch full or power already out'
                        return
                    block_power.trip(v,*target,cause='damage')
                return self.finish(v,True)
            if self.name=='Blackout':self.target=(f'Grid prop {self.stage+1}/3',*self.lamps[self.stage])
            else:self.target=(f'Relay {self.stage+1}/3',*self.point(self.station()))

    def actors(self,x,z,ground,room=None):
        from pnw.market_life import shopper
        if self.route:yield from self.route.props(self.stage,x,z,ground,room)
        if not self.path:return
        if self.name=='Lost operator':people=[(0,self.progress)]
        elif self.name=='Hold the line':people=[*self.incoming,(4,self.partner)]
        else:return
        for index,at in people:
            u,v=self.point(at)
            if math.hypot(x-u,z-v)>110:continue
            a,b=self.point(at+(-.5 if index%2 else .5))
            moving=self.name=='Hold the line' or self.title.startswith('Escort')
            if index==4:moving=abs(at-self.cover)>.05
            yield (0,u,ground(u,v),v,math.degrees(math.atan2(a-u,b-v)),
                   (at*8)%12 if moving else 12.5,shopper(self.name,index))
