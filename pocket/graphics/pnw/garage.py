"""Personal vehicles. A bay follows one car, including when parked outside."""
from dataclasses import asdict,dataclass
from itertools import chain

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


def blocked(view,model):
    from pnw.traffic import BODY_SIZE
    from pnw.vehicle_impact import Body,contact
    car=view.road
    x,z=car.x,car.z
    y=view.walk_height(x,z)
    body=Body(x,z,car.heading,0.,0.,0.,1500.,BODY_SIZE[model][0],1.)
    parked=(other for _,other in view.service_bodies(x,z,body.length))
    if any(abs(other.elevation-y)<2 and contact(body,other)
           for other in chain(parked,view.traffic.bodies.values(),view.traffic.wrecks.values())):
        return True
    return any(w and w.contact(u,v,y+.65,body.radius)
               for u,v in body.discs() for w in (view.street_walls,view.nearby_walls))


class Bays:
    count=3

    def __init__(self,rows=None):
        if rows is None:rows=[None]*self.count
        if not isinstance(rows,list) or len(rows)!=self.count:raise ValueError
        self.cars=[Vehicle(**row) if row is not None else None for row in rows]
        self.out={}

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
        if not car or not car.at_shop():return None,'Stop at an auto shop first'
        if car.taken_paint is not None or car.actor_kind not in PERSONAL or not car.has_cabin:
            return None,'Personal cars and vans only'
        if view.career.mission and getattr(view.career.mission,'car',None) is car:
            return None,'Finish the convoy before switching cars'
        if (view.winch and (view.winch.load or view.winch.carrying)
                or car.patrol and car.pursuit not in ('parked','Clear')):
            return None,'Finish towing or the police encounter first'
        if i in self.out:
            if self.out[i] is car:return 'Remove registration','Keep driving without saving this car'
            return None,'Return to the car parked outside'
        registered=car in self.out.values()
        if not self.cars[i]:
            if registered:return None,'This car already has a bay'
            return 'Register car','Keep driving and save this car here'
        return 'Drive '+self.cars[i].model,('Current car returns to its bay' if registered
                                           else 'Unsaved car will be replaced')

    def confirm(self,view,i):
        action,note=self.prepare(view,i)
        if not action:return note
        car=view.road
        if i in self.out:
            self.cars[i]=None
            del self.out[i]
        else:
            if self.cars[i]:
                if blocked(view,self.cars[i].actor_kind):return 'Space blocked · move to a clear spot'
                self.out={slot:c for slot,c in self.out.items() if c is not car}
                self.cars[i].apply(car)
            else:self.cars[i]=Vehicle.read(car)
            self.out[i]=car
        view.career.save(view)
        return f'Bay {i+1} · '+('saved' if i in self.out else 'registration removed')
