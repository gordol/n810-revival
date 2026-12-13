"""Personal vehicles. A bay follows one car, including when parked outside."""
from dataclasses import asdict,dataclass
from itertools import chain
import math

from pnw import town

from pnw.fleet_meshes import MODELS


PERSONAL={5,10,14,15,17,18,22,23,24,25,61}


def paint_name(car):
    # Match fleet_paint and the default white van in native/market_life.h.
    colors=('Red','Blue','White','Slate','Burgundy','Silver','Gray','Black','Green','Tan')
    return colors[2 if car.actor_kind==5 and not car.paint else car.paint%10]


@dataclass(frozen=True)
class Vehicle:
    kind:str
    actor_kind:int
    paint:int
    tuned:bool
    damage:float
    fuel:float
    fuel_use:bool

    def __post_init__(self):
        if (self.kind not in ('car','sports-car') or type(self.actor_kind)!=int or self.actor_kind not in PERSONAL
                or type(self.paint)!=int or not 0<=self.paint<10
                or type(self.tuned)!=bool or type(self.fuel_use)!=bool
                or any(type(n) not in (int,float) or not 0<=n<=1 for n in (self.damage,self.fuel))):
            raise ValueError('Invalid garage vehicle')

    @property
    def model(self):
        return MODELS[self.actor_kind][1].replace('-',' ').title()

    @classmethod
    def read(cls,car):
        return cls(car.kind,car.actor_kind,car.paint,car.tuned,car.damage,car.fuel,car.fuel_use)

    def apply(self,car):
        for key,value in asdict(self).items():setattr(car,key,value)
        car.speed=car.slip=car.spin=car.steer=0.
        car.rpm,car.gear=850.,1
        car.autopilot=None
        car.cruise=False


def blocked(view,model,car):
    from pnw.traffic import BODY_SIZE
    from pnw.vehicle_impact import Body,contact
    x,z=car.x,car.z
    y=view.walk_height(x,z)
    body=Body(x,z,car.heading,0.,0.,0.,1500.,BODY_SIZE[model][0],1.)
    parked=(other for _,other in view.service_bodies(x,z,body.length))
    if any(abs(other.elevation-y)<2 and contact(body,other)
           for other in chain(parked,view.traffic.bodies.values(),view.traffic.wrecks.values())):
        return True
    return any(w and w.contact(u,v,y+.65,body.radius)
               for u,v in body.discs() for w in (view.street_walls,view.nearby_walls,getattr(view,'edit_walls',None)))


class Bays:
    count=3

    def __init__(self,rows=None,homes=None,order=None):
        if rows is None:rows=[None]*self.count
        if not isinstance(rows,list) or len(rows)!=self.count:raise ValueError
        self.cars=[Vehicle(**row) if row is not None else None for row in rows]
        self.out={}
        self.order=Vehicle(**order) if order is not None else None
        if homes is None:homes=[None]*self.count
        if not isinstance(homes,list) or len(homes)!=self.count:raise ValueError
        self.homes=[]
        for home in homes:
            if home is not None:
                name,x,z=home
                if not isinstance(name,str) or not math.isfinite(x) or not math.isfinite(z):raise ValueError
                home=(name,x,z)
            self.homes.append(home)

    def sync(self,view):
        for i,car in list(self.out.items()):
            self.cars[i]=Vehicle.read(car)
            if car is not view.road and car not in view.parked_cars and car not in (view.arriving_vehicle,view.ferry_vehicle):
                del self.out[i]

    def records(self):
        return [asdict(v) if v else None for v in self.cars]

    def rows(self,view):
        self.sync(view)
        for i,v in enumerate(self.cars):
            if not v:description='Empty'
            else:
                status=('Driving' if self.out[i] is view.road else 'Parked') if i in self.out else 'Stored'
                description=f'{paint_name(v)} {v.model}   {status}'
            yield f'Bay {i+1}   {description}'

    def prepare(self,view,i):
        self.sync(view)
        car=view.road
        here=(car.x,car.z) if car else view.camera[:2]
        if car and (car.taken_paint is not None or car.actor_kind not in PERSONAL or not car.has_cabin):
            return None,'Personal cars and vans only'
        if car and view.career.mission and getattr(view.career.mission,'car',None) is car:
            return None,'Finish the convoy before switching cars'
        if (view.winch and (view.winch.load or view.winch.carrying)
                or car and car.patrol and car.pursuit not in ('parked','Clear')):
            return None,'Finish towing or the police encounter first'
        if not self.cars[i]:
            if not town.present(view,town.nearest('dmv',here)):return None,'Visit vehicle licensing to register'
            if self.order:return 'Register purchase','Title for '+self.order.model
            if not car:return None,'Bring your car or buy one at a lot'
            if car in self.out.values():return None,'This car already has a bay'
            return 'Register car','Keep driving and save this car here'
        if i in self.out and self.out[i] is not car:return None,'Return to the car parked outside'
        home=self.homes[i] or town.nearest('garage',here)
        if i in self.out and town.present(view,town.nearest('dmv',here)) and not town.present(view,home):
            return 'Remove registration','Free this bay and keep driving'
        if not town.present(view,home):return None,'Visit '+(home[0] if home else 'a garage')
        if i in self.out:return 'Store and exit','Leave the car in this garage'
        if car and car not in self.out.values():return None,'Park and exit your other car first'
        return 'Drive '+self.cars[i].model,'Collect at '+home[0]

    def collect(self,view,i,home):
        from copy import copy
        from pnw.outings import StreetRide
        from pnw.seattle_places import service_frontage
        car=view.road
        if not car:
            if view.door_transition or view.climb_trip or view.roof_level is not None:return 'Finish moving first'
            car=StreetRide('sports-car',planned=True)
            (x,z),(nx,nz)=service_frontage(home[1:])
            car.heading=car.chase_heading=math.atan2(-nz,nx)
            car.bridge_roads=copy(view.walk_bridges)
            if car.bridge_roads:car.bridge_roads.allow_paths=False
            for offset in (0,6,-6,12,-12):
                car.x,car.z=x-nx*1.6-nz*offset,z-nz*1.6+nx*offset
                if not blocked(view,self.cars[i].actor_kind,car):break
            else:return 'Garage exit blocked · try again shortly'
            view.road=car
            view.trip_pose=(car.x,car.z,car.heading,.045)
            view.cruise=view.trail.guiding=False
            view.destination=None
        elif blocked(view,self.cars[i].actor_kind,car):return 'Space blocked · move to a clear spot'
        self.out={slot:c for slot,c in self.out.items() if c is not car}
        self.cars[i].apply(car)
        self.out[i]=car
        self.homes[i]=home
        view.pixel_dirty=True
        return ''

    def confirm(self,view,i):
        action,note=self.prepare(view,i)
        if not action:return note
        car=view.road
        here=(car.x,car.z) if car else view.camera[:2]
        home=self.homes[i] or town.nearest('garage',here)
        if not home:return 'No mapped garage nearby'
        if not self.cars[i]:
            self.homes[i]=home
            if self.order:
                self.cars[i],self.order=self.order,None
            else:
                self.cars[i]=Vehicle.read(car)
                self.out[i]=car
        elif action=='Remove registration':
            del self.out[i]
            self.cars[i]=self.homes[i]=None
            view.career.save(view)
            return 'Registration removed'
        elif i in self.out:
            view.change_car()
            if view.road or car not in view.parked_cars:return 'Find a safe exit first'
            view.parked_cars.remove(car)
            view.navigation_car=view.patrol_owner=view.door_transition=None
            del self.out[i]
            self.homes[i]=home
        else:
            issue=self.collect(view,i,home)
            if issue:return issue
        view.career.save(view)
        return f'Bay {i+1} · '+home[0]


STOCK=((22,5,3200),(17,8,7800),(10,0,13500))


def inventory():
    for model,paint,cost in STOCK:
        yield Vehicle('sports-car',model,paint,False,0.,1.,True),cost


def buy(view,index):
    bays=view.career.bays
    here=(view.road.x,view.road.z) if view.road else view.camera[:2]
    if not town.present(view,town.nearest('dealer',here)):return 'Visit a car lot to buy'
    if bays.order:return 'Register your previous purchase first'
    if None not in bays.cars:return 'All three bays occupied'
    vehicle,cost=list(inventory())[index]
    if view.wallet<cost:return 'Insufficient funds'
    if not town.nearest('dmv',here) or not town.nearest('garage',here):return 'No nearby licensing or garage'
    view.wallet-=cost
    bays.order=vehicle
    view.career.save(view)
    return 'Paid · visit vehicle licensing for title'
