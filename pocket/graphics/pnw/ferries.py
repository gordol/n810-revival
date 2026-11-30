"""Offline Puget Sound ferry sailings and passenger deck coordinates."""
import json
import math
from functools import cached_property, lru_cache
from dataclasses import dataclass
from pathlib import Path

from pnw.terrain import location

DOCK_TIME = 15.
PORTS = {'colman':'Colman Dock', 'bainbridge':'Bainbridge Island', 'bremerton':'Bremerton',
         'fauntleroy':'Fauntleroy', 'vashon':'Vashon Island', 'southworth':'Southworth',
         'defiance':'Point Defiance', 'tahlequah':'Tahlequah', 'pier50':'Pier 50', 'bremerton-fast-dock':'Bremerton Fast Ferry Dock'}
# Endpoints follow the order of the shipped OSM route shapes.
@dataclass(frozen=True)
class Sailing:
    label: str
    ports: tuple
    fast: bool
    path: tuple

    @property
    def hull(self):
        if self.fast:return 4                  # Passenger catamaran
        if 'tahlequah' in self.ports:return 2  # Kwa-di Tabil
        if 'bremerton' in self.ports:return 1  # Jumbo
        if 'vashon' in self.ports:return 3     # Issaquah
        return 0                              # Jumbo Mark II

    @property
    def half_length(self):
        return (70.23,67.08,41.73,49.98,19.5)[self.hull]

    def actor(self,x,z,heading):
        return (8,x,0.,z,math.degrees(heading),self.half_length,self.hull)

    @cached_property
    def legs(self):
        return tuple((a,b,math.dist(a,b)) for a,b in zip(self.path,self.path[1:]) if a!=b)

    @cached_property
    def crossing(self):
        return sum(d for _,_,d in self.legs)/self.speed

    @property
    def speed(self):
        return 65. if self.fast else 45.

    def accepts(self,ride):
        return ride is None or not self.fast or ride.kind=='bicycle'

    def dock(self,time):
        phase=time%(2*(self.crossing+DOCK_TIME))
        half=self.crossing+DOCK_TIME
        if phase<DOCK_TIME:return 0
        if half<=phase<half+DOCK_TIME:return 1
        return None

    def wake(self,time):
        half=self.crossing+DOCK_TIME
        phase=time%(2*half)
        elapsed=phase%half-DOCK_TIME
        strength=max(0.,min(1.,elapsed/self.maneuver_time,(self.crossing-elapsed)/self.maneuver_time))
        return -strength if phase>=half and not self.fast else strength

    @property
    def maneuver_time(self):
        return min(18.,self.crossing*.15)

    def pose(self,time):
        half=self.crossing+DOCK_TIME
        phase=time%(2*half)
        reverse=phase>=half
        seconds=max(0.,phase%half-DOCK_TIME)
        # Integrate the same acceleration profile used for wake and engine load.
        ramp=self.maneuver_time
        if seconds<ramp:integral=seconds**2/(2*ramp)
        elif seconds>self.crossing-ramp:integral=self.crossing-ramp-(self.crossing-seconds)**2/(2*ramp)
        else:integral=seconds-ramp*.5
        fraction=min(1.,max(0.,integral/(self.crossing-ramp)))
        distance=(1.-fraction if reverse else fraction)*self.crossing*self.speed
        for a,b,length in self.legs:
            if distance<=length:break
            if b==self.path[-1]:
                distance=length
                break
            distance-=length
        fraction=distance/length
        heading=math.atan2(b[0]-a[0],b[1]-a[1])
        if self.fast:
            # Turn the passenger vessel during its layover. The double-ended
            # car ferry backs out on its return trip without rotating the deck.
            turn=min(1.,(phase%half)/DOCK_TIME)
            heading+=math.pi*(turn if reverse else turn-1)
        return (a[0]+(b[0]-a[0])*fraction,a[1]+(b[1]-a[1])*fraction,
                heading,.015,2.3)

    def landside(self,end):
        # Follow the final approach inland beyond the tip of the boarding slip.
        x,z=self.path[-1 if end else 0]
        a,b,_=self.legs[-1 if end else 0]
        yaw=math.atan2(b[0]-a[0],b[1]-a[1])+(0 if end else math.pi)
        return x+45*math.sin(yaw),z+45*math.cos(yaw),yaw,0.

    def road_exit(self,end):
        from pnw.seattle_places import nearby_driving_segments
        x,z,yaw,pitch=self.landside(end)
        candidates=[]
        slip=self.path[-1 if end else 0]
        for ax,az,dx,dz,length2,_ in nearby_driving_segments(math.floor(x/32),math.floor(z/32),4,False):
            if not length2:continue
            fraction=max(0.,min(1.,((x-ax)*dx+(z-az)*dz)/length2))
            px,pz=ax+dx*fraction,az+dz*fraction
            if (px-slip[0])*math.sin(yaw)+(pz-slip[1])*math.cos(yaw)<0:continue
            heading=math.atan2(dx,dz)
            if math.cos(heading-yaw)<0:heading+=math.pi
            distance=math.hypot(x-px,z-pz)
            if distance<=120.:candidates.append((distance,px,pz,heading))
        if not candidates:return x,z,yaw,pitch
        _,x,z,yaw=min(candidates)
        return x,z,yaw,pitch

    def deck_position(self,previous,current,position):
        dx,dz=position[0]-previous[0],position[1]-previous[1]
        s,c=math.sin(previous[2]),math.cos(previous[2])
        across=dx*c-dz*s
        along=dx*s+dz*c
        # Clear promenade bounded by the hull and the passenger cabin.
        if self.fast:
            across=max(-3.6,min(3.6,across))
            along=max(-13.,min(13.,along))
            if along>-4.6 and abs(across)>.82:
                # Stay outside the aft bulkhead when approaching beside the
                # door; once inside, the paired seat rows bound the aisle.
                if along< -3.5:along=-4.6
                else:across=math.copysign(.82,across)
        else:
            across=max(-6.6,min(6.6,across))
            along=max(-32.,min(32.,along))
        s,c=math.sin(current[2]),math.cos(current[2])
        return current[0]+across*c+along*s,current[1]-across*s+along*c

@lru_cache(maxsize=1)
def shapes():
    path=Path(__file__).resolve().parents[1]/'assets/seattle/ferry-routes.json'
    return json.loads(path.read_text())

def service(key,label,first,last,fast=False):
    return Sailing(label,(first,last),fast,tuple(location('sound',*p) for p in shapes()[key]))

SERVICES={key:service(key,*args) for key,args in {
    'ferry':('Bainbridge ferry','colman','bainbridge'),
    'bremerton-ferry':('Bremerton car ferry','colman','bremerton'),
    'vashon-ferry':('Fauntleroy – Vashon car ferry','fauntleroy','vashon'),
    'tahlequah-ferry':('Point Defiance – Tahlequah car ferry','defiance','tahlequah'),
    'southworth-vashon':('Southworth – Vashon car ferry','southworth','vashon'),
    'bremerton-fast':('Bremerton Fast Ferry','pier50','bremerton-fast-dock',True),
    'vashon-water-taxi':('Vashon Water Taxi','pier50','vashon',True)}.items()}

STARTS={'colman-car':('sports-car','bremerton-ferry'), 'pier50-bicycle':('bicycle','bremerton-fast')}
TERMINAL_OUTINGS={'Drive at Colman Dock':'colman-car','Cycle at Pier 50':'pier50-bicycle'}

def nearby(position,ride):
    for key,sailing in SERVICES.items():
        if sailing.accepts(ride):
            for end in (0,1):
                if math.dist(position,sailing.landside(end)[:2])<145:
                    yield key,end

@dataclass
class VehicleSlip:
    """Loading bridge from a mapped street approach onto the moored car deck."""
    service: str
    end: int
    shore: tuple
    height: float
    heading: float
    length: float
    unloading: bool

    @classmethod
    def at(cls,key,end,terrain,unloading=False):
        sailing=SERVICES[key]
        x,z,yaw,_=sailing.road_exit(end)
        px,pz=sailing.path[-1 if end else 0]
        distance=math.hypot(px-x,pz-z)
        heading=math.atan2(px-x,pz-z) if distance>1 else yaw+math.pi
        return cls(key,end,(x,z),max(2.3,terrain(x,z)+.1),heading,max(1.,distance)+9.,unloading)

    def position(self,along):
        return (self.shore[0]+along*math.sin(self.heading),
                self.shore[1]+along*math.cos(self.heading))

    def offsets(self,x,z):
        dx,dz=x-self.shore[0],z-self.shore[1]
        s,c=math.sin(self.heading),math.cos(self.heading)
        return dx*s+dz*c,dx*c-dz*s

    def floor(self,x,z):
        along,side=self.offsets(x,z)
        if -2<=along<=self.length+58 and abs(side)<=4.4:
            fraction=max(0.,min(1.,along/self.length))
            return self.height+(2.3-self.height)*fraction
        return None

    def actors(self):
        sailing=SERVICES[self.service]
        px,pz=self.position(self.length+sailing.half_length-12.)
        angle=math.degrees(self.heading)
        return [sailing.actor(px,pz,self.heading),
                (21,self.shore[0],self.height,self.shore[1],angle,self.length,2.3-self.height)]

class CabinWalk:
    """Passenger position and support surface in the car ferry's moving frame."""
    def __init__(self):
        self.x,self.z=-1.5,-11.
        self.level='car'
        self.standing_spot=None

    def nearby_seat(self):
        if self.level!='cabin':return None
        seats=[(x,z,0.) for x in (3.3,5.6) for z in range(-6,16,3)]
        for z in (-7,0,7,14):
            seats.extend([(-4.6,z-1.29,0.),(-4.6,z+1.29,math.pi)])
        seat=min(seats,key=lambda seat:math.hypot(seat[0]-self.x,seat[1]-self.z))
        return seat if math.hypot(seat[0]-self.x,seat[1]-self.z)<2.4 else None

    def toggle_seat(self):
        if self.standing_spot:
            self.x,self.z=self.standing_spot
            self.standing_spot=None
            return
        seat=self.nearby_seat()
        if seat:
            self.standing_spot=self.x,self.z
            self.x,self.z=seat[:2]
            return seat[2]

    @property
    def rise(self):
        if self.level=='stairs':return min(4.1,max(0.,(-14-self.z)*.5125))
        return 4.1 if self.level=='cabin' else 0.

    def move(self,x,z):
        if self.standing_spot:return self.x,self.z
        dx,dz=x-self.x,z-self.z
        steps=max(1,math.ceil(math.hypot(dx,dz)/.20))
        for _ in range(steps):
            self.step(self.x+dx/steps,self.z)
            self.step(self.x,self.z+dz/steps)
        return self.x,self.z

    def step(self,x,z):
        in_stairs=-6.1<x<-3.9 and -22<z<-14
        if self.level=='stairs':
            if not -6.1<x<-3.9:return
            if z<=-22:self.level='cabin'
            elif z>=-14:self.level='car'
        elif in_stairs:
            if self.level=='car' and self.z>=-14 or self.level=='cabin' and self.z<=-22:
                self.level='stairs'
            else:return
        elif self.level=='cabin':
            if abs(x)>7.25 or abs(z)>26.5:return
            # Dining booths to port, individual lounge seats to starboard.
            if any(abs(x+4.6)<1.65 and abs(z-row)<1.98 for row in (-7,0,7,14)):return
            if any(abs(x-col)<.67 and abs(z-row)<.76 for col in (3.3,5.6)
                   for row in (-6,-3,0,3,6,9,12,15)):return
            if x<-2.35 and 18.75<z:return
        self.x,self.z=x,z
