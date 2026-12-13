"""Local police response and alternating traffic around a blocked road."""
from bisect import bisect_left
from collections import defaultdict
import math


def sample(route,at):
    i=min(bisect_left(route[1],at),len(route[0])-1)
    x,z,dx,dz,start,lanes,deck=route[0][i]
    return x+(at-start)*dx,z+(at-start)*dz,math.atan2(dx,dz),lanes,deck


def opposite_lane(network,by_cell,direction,at):
    """Accept only the reverse path on the same undivided pavement for the full diversion."""
    from pnw.traffic import road_connections
    route=network[direction]
    if at<60 or at+60>route[1][-1]:return None
    x,z,h,lanes,deck=sample(route,at)
    if lanes or deck not in (-1,None):return None
    for i,end in enumerate(route[1]):
        if at-45<end<at+40 and road_connections(direction,route,network,i,by_cell)[0]:return None
    cell=math.floor(x/256),math.floor(z/256)
    for other in by_cell.get(cell,()):
        if other==direction:continue
        reverse=network[other]
        for i in reverse[2][cell]:
            u,v,dx,dz,start,lanes,d=reverse[0][i]
            rel=(x-u)*dx+(z-v)*dz
            station=start+rel
            if lanes or d!=deck or not start-.1<=station<=reverse[1][i]+.1:continue
            if station<60 or station+60>reverse[1][-1]:continue
            for dist in (-55,-30,-15,0,15,30,55):
                a,b,heading,count,level=sample(route,at+dist)
                c,e,back,n,k=sample(reverse,station-dist)
                if count or n or level!=deck or k!=deck or math.hypot(a-c,b-e)>.3 or math.cos(heading-back)>-.98:break
            else:return other,station
    return None


def shoulder_path(route,at,ground,walls):
    """Inspect the outer lane, verge and reentry on a continuous ground-level road."""
    from pnw.road_recovery import verge_clear
    from pnw.regional_roads import nearby
    from pnw.vehicle_impact import Body
    if not walls or at<60. or at+52.>route[1][-1]:return False
    _,_,heading,lanes,_=sample(route,at)
    if lanes<1:return False
    first=bisect_left(route[1],at-52.)
    last=bisect_left(route[1],at+46.)
    if any(span[5]!=lanes or span[6] not in (None,-1) for span in route[0][first:last+1]):return False
    for delta in range(-52,47,2):
        x,z,h,_,_=sample(route,at+delta)
        if math.cos(h-heading)<.97:return False
        across=(lanes-1)*1.8+shoulder_offset(delta)
        nx,nz=math.cos(h),-math.sin(h)
        px,pz=x+across*nx,z+across*nz
        seen=False
        for ax,az,dx,dz,l2,width in nearby(px,pz,2.):
            if not l2:continue
            t=max(0.,min(1.,((px-ax)*dx+(pz-az)*dz)/l2))
            if math.hypot(px-ax-t*dx,pz-az-t*dz)>width+1.5:continue
            if abs(dx*nx+dz*nz)>.15*math.sqrt(l2):return False
            if abs((ax-x)*nx+(az-z)*nz)>1.:return False
            seen=True
        # A shoulder must remain directly alongside mapped pavement.
        if not seen:return False
        probe=Body(px,pz,h,0,0,0,1500.,3.,1.25,elevation=ground(px,pz))
        if abs(ground(x,z)-probe.elevation)>.6 or not verge_clear(probe,ground,walls):return False
    return True


def shoulder_offset(dist):
    return 3.6*max(0.,min(1.,(dist+48.)/18.,(40.-dist)/18.))


class PoliceControl:
    """One responding unit in the active traffic window."""
    def __init__(self):
        self.route=None
        self.next_scan=0.
        self.waiting=None
        self.borrowers=set()
        self.reverse=None
        self.shoulder=False
        self.shoulder_walls=()
        self.shoulder_check=0.
        self.arrived=False
        self.cruiser=None
        self.junction=None
        self.phase='normal'

    def dispatch(self,traffic,direction,lane,at,age,lane_height):
        from pnw.traffic import road_connections
        self.route,self.lane,self.at=direction,lane,at
        route=traffic.network[direction]
        x,z,h,_,deck=sample(route,at)
        self.level=lane_height(x,z,h,deck) if lane_height else 0.
        self.reverse=opposite_lane(traffic.network,traffic.by_cell,direction,at)
        self.car_at=max(0.,at-125.)
        self.parking=max(0.,at-(65. if lane==0 and not self.reverse and deck in (None,-1) else 17.))
        self.last_demand=age
        for i,end in enumerate(route[1]):
            if at-4<=end<=at+32 and road_connections(direction,route,traffic.network,i,traffic.by_cell)[0]:
                self.junction=sample(route,end)[:3]
                self.reverse=None
                break

    def scan(self,traffic,closures,crashes,driver=None,driver_height=None):
        groups=defaultdict(list)
        for key,(at,speed,_) in traffic.cars.items():
            if speed<.7:groups[key[0],traffic.lanes.get(key,key[1])].append(at)
        wrecks={index:body for entries in crashes.values() for _,index,body in entries}
        best=None
        for road_lane in groups.keys()|closures.keys():
            direction,lane=road_lane
            if direction not in traffic.network:continue
            if self.route is not None and direction!=self.route:continue
            stopped=sorted(groups.get(road_lane,()))
            blocks=sorted(closures.get(road_lane,()))
            for head in blocks+stopped:
                queue=bisect_left(stopped,head+.5)-bisect_left(stopped,head-95.)
                crashed=[body for at,_,body in crashes.get(road_lane,()) if abs(at-head)<1.]
                obstacles=max((sum(math.hypot(b.x-c.x,b.z-c.z)<42 and abs(b.elevation-c.elevation)<2.7
                                   for b in wrecks.values()) for c in crashed),default=0)
                # The player is absent from traffic.cars. Count a stopped
                # driver behind a wreck on this road, including a solo trip.
                if (crashed and not queue and driver and abs(driver.speed)<.7
                        and math.cos(driver.heading-sample(traffic.network[direction],head)[2])>.7):
                    sn,cs=math.sin(driver.heading),math.cos(driver.heading)
                    for body in crashed:
                        if driver_height is not None and abs(body.elevation-driver_height)>=2.7:continue
                        dx,dz=body.x-driver.x,body.z-driver.z
                        if 0.<dx*sn+dz*cs<55. and abs(dx*cs-dz*sn)<2.3:
                            queue=1
                            break
                needs_response=obstacles>=2 or bool(crashed and queue)
                if queue<5 and not needs_response:continue
                score=(needs_response,queue,obstacles,head in blocks,head)
                if best is None or score>best[0]:
                    nearby=[at for at,_,_ in crashes.get(road_lane,()) if abs(at-head)<42.]
                    center=(min(nearby)+max(nearby))/2 if obstacles>=2 and nearby else head
                    best=score,direction,lane,center
        return best

    def update(self,traffic,age,dt,closures,crashes,driver,driver_height,lane_height):
        if self.route is not None and self.route not in traffic.network:self.__init__()
        if self.reverse and self.reverse[0] not in traffic.network:
            self.reverse=None
            self.borrowers.clear()
        scan_due=age>=self.next_scan
        if scan_due:
            self.next_scan=age+1.
            choice=self.scan(traffic,closures,crashes,driver,driver_height)
            if self.route is None:
                if not choice:self.waiting=None
                else:
                    score,direction,lane,at=choice
                    if not self.waiting or self.waiting[:2]!=(direction,lane) or abs(self.waiting[2]-at)>65:
                        self.waiting=(direction,lane,at,age)
                    if score[0] or age-self.waiting[3]>=25.:
                        self.dispatch(traffic,direction,lane,at,age,lane_height)
            elif ((choice and choice[1]==self.route and abs(choice[3]-self.at)<95) or
                  any(abs(p-self.at)<35 for p in closures.get((self.route,self.lane),()))):
                self.last_demand=age
        if self.route is None:return
        if getattr(self.cruiser,'displaced',False):
            car=self.cruiser
            car.coast(dt)
            if lane_height:car.elevation=lane_height(car.x,car.z,car.heading,car.deck)
        blocked=any(abs(station-self.at)<35. for station in closures.get((self.route,self.lane),()))
        if self.reverse and not self.borrowers and not blocked:
            # A queue at a busy junction can clear in its own lane. Holding
            # its first driver to drain the oncoming lane can block the exit.
            self.reverse=None
            if self.arrived:self.phase='directing'
        elif scan_due and blocked and not (self.reverse or self.junction or self.shoulder) and self.phase!='leaving':
            self.reverse=opposite_lane(traffic.network,traffic.by_cell,self.route,self.at)
            if self.reverse and self.arrived:self.phase,self.since='drain opposing',age
        if self.phase=='leaving':
            self.car_at+=dt*12.
            if self.car_at>=min(self.parking+90.,traffic.network[self.route][1][-1]):
                self.__init__()
                self.next_scan=age+2.
            return
        self.car_at=min(self.parking,self.car_at+dt*12.)
        if self.car_at>=self.parking and not self.arrived:
            self.arrived=True
            self.phase='drain opposing' if self.reverse else 'directing'
            self.since=age
        if not self.arrived:return
        self.borrowers.intersection_update(traffic.cars)
        if age-self.last_demand>12. and not self.borrowers:
            self.arrived=False
            self.phase='leaving'
            return
        if not self.reverse:return
        other,mid=self.reverse
        # Close admission first; the last vehicle already in the section owns
        # the lane until its rear bumper clears the exit.
        if self.phase=='drain opposing':
            from pnw.traffic import half_length
            occupied=any(k[0]==other and abs(at-mid)<50.+half_length(k[0]+k[2])
                         for k,(at,_,_) in traffic.cars.items())
            occupied|=any(abs(at-mid)<53. for at in closures.get((other,0),()))
            if driver:
                route=traffic.network[self.route]
                x,z,h,_,_=sample(route,self.at)
                dx,dz=driver.x-x,driver.z-z
                occupied|=(abs(dx*math.sin(h)+dz*math.cos(h))<55 and abs(dx*math.cos(h)-dz*math.sin(h))<4
                           and math.cos(driver.heading-h)<-.5 and (driver_height is None or abs(driver_height-self.level)<2.7))
            if not occupied:self.phase,self.since='bypass',age
        elif self.phase=='bypass' and age-self.since>=14.:self.phase='drain bypass'
        elif self.phase=='drain bypass' and not self.borrowers:self.phase,self.since='opposing',age
        elif self.phase=='opposing' and age-self.since>=12.:self.phase='drain opposing'

    def check_shoulder(self,traffic,age,closures,crashes,roads,walls):
        if self.shoulder and self.shoulder_walls!=tuple(walls):
            self.shoulder=False
            self.shoulder_check=age
        if (not self.arrived or self.reverse or self.junction or self.lane!=0 or not roads
                or self.shoulder or age<max(self.since+8.,self.shoulder_check)):return
        self.shoulder_check=age+3.
        if not any(abs(p-self.at)<35 for p,_,_ in crashes.get((self.route,0),())):return
        route=traffic.network[self.route]
        _,_,_,count,_=sample(route,self.at)
        if count>1 and not any(abs(p-self.at)<45 for p in closures.get((self.route,1),())):
            if not any(k[0]==self.route and traffic.lanes.get(k,k[1])==1 and speed<1. and
                       self.at-45.<station<self.at+15. for k,(station,speed,_) in traffic.cars.items()):return
        self.shoulder=shoulder_path(route,self.at,roads.live_height,walls)
        if self.shoulder:self.shoulder_walls=tuple(walls)

    def position_cruiser(self,traffic,height):
        if self.route is None or getattr(self.cruiser,"displaced",False):return
        from pnw.vehicle_impact import Body
        x,z,h,lanes,deck=sample(traffic.network[self.route],self.car_at)
        y=height(x,z,h,deck) if height else 0.
        offset=4.6+max(0,lanes-1)*1.8
        self.cruiser=Body(x+offset*math.cos(h),z-offset*math.sin(h),h,
                          0.,0.,0.,1800.,2.33,.98,elevation=y)
        self.cruiser.deck=deck

    def open_lane(self,direction,lane,at,count,closures,occupied,key,length,speed):
        """Point a queued driver into a usable adjacent through lane."""
        if not self.arrived or direction!=self.route or lane!=self.lane or count<2:return None
        if not -150.<at-self.at<5.:return None
        choices=[]
        for other in (lane-1,lane+1):
            if not 0<=other<count:continue
            if any(at-5.<p<self.at+18. for p in closures.get((direction,other),())):continue
            front,pace,rear,rear_pace=occupied.gaps(key,other,at,length)
            if front<=max(9.,speed*1.1):continue
            if rear<=max(8.,rear_pace*1.2+(rear_pace-speed)*1.5):
                occupied.request_gap(direction,other,at,length,speed)
                continue
            choices.append((min(front,150.),pace,-other,other))
        return max(choices)[-1] if choices else None

    def movement(self,key,at,length,lane=0):
        """Return a virtual stop bar and a lateral target for a borrowing driver."""
        bar=math.inf
        if self.arrived and self.shoulder and key[0]==self.route and lane==0:
            offset=shoulder_offset(at-self.at)
            if offset:return bar,1.8+offset
        if not self.arrived or not self.reverse:return bar,None
        other,mid=self.reverse
        if key[0]==other and self.phase!='opposing' and at<=mid-53.:
            return mid-53.-at-length,None
        if key[0]!=self.route:return bar,None
        dist=at-self.at
        if dist>40.:
            self.borrowers.discard(key)
        elif dist>=-48. and (key in self.borrowers or self.phase=='bypass'):
            self.borrowers.add(key)
            across=max(0.,min(1.,(dist+48.)/18.,(40.-dist)/18.))
            return bar,1.8-3.6*across
        elif self.phase!='bypass' and dist<=0.:
            bar=max(0.,-48.-dist-length)
        return bar,None

    def actors(self,traffic,age,lane_height):
        if self.route is None:return []
        route=traffic.network[self.route]
        def pose(kind,at,across,turn,action,paint):
            x,z,h,lanes,deck=sample(route,max(0.,min(route[1][-1],at)))
            y=lane_height(x,z,h,deck) if lane_height else 0.
            offset=across+(max(1,lanes)-1)*1.8
            return (kind,x+offset*math.cos(h),y+.04,z-offset*math.sin(h),math.degrees(h)+turn,action,paint)
        car=self.cruiser
        poses=[(9,car.x,car.elevation+.04,car.z,math.degrees(car.heading),age%1,0)]
        if self.arrived:
            waving=self.phase=='bypass' or self.phase=='directing'
            if self.junction:waving=(age-self.since)%20<13.
            poses.append(pose(67,self.parking+4.,3.4,180.,float(waving),0))
            for i in range(6):
                station=self.at-36.+4.*i
                poses.append(pose(65,station,2.9-.39*i-3.6*self.lane,0.,0.,0))
                if i%2==0:poses.append(pose(66,station-.9,2.9-.39*i-3.6*self.lane,0.,age,0))
            if self.reverse:
                for i in range(3):
                    poses.append(pose(65,self.at+40.+4*i,-3.4,0.,0.,0))
                poses.append(pose(66,self.at+54.,-3.4,0.,age,0))
                poses.append(pose(67,self.at+48.,-3.4,0.,float(self.phase=='opposing'),0))
        return poses
