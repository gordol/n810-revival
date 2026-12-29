"""Local contract board. Jobs live in the current game, never in the map."""
from dataclasses import dataclass,field
from pnw.professions import Labor
import math
import os

from pnw.shop_counter import delivery_guide


def mayhem_mode():
    return os.getenv('POCKET_MAYHEM_MODE')=='1' and os.getenv('POCKET_KID_MODE')!='1'


def offers(view):
    if getattr(view,'career',None) and view.career.target:return ('Track career job','Back')
    if view.sale:
        return ('Hand over vehicle','Cancel sale','Back')
    if view.food_order:return ('Track delivery','Cancel delivery','Back')
    if view.work_order:return ('Track job','Cancel job','Back')
    here=view.camera[:2]
    district=view.neighborhood
    choices={}
    from pnw.opening_hours import interruption
    doors=list(getattr(district,'doors',()))+list(getattr(district,'counters',()))
    # Use the exact entrance since two branches can share a name.
    stops=sorted((math.dist(here,(d.x,d.z)),d.name,d.x,d.z) for d in doors if not interruption(view,d))
    for radius,minutes in ((150,25),(350,40)):
        pay=Labor('43-5021.00',minutes).quote(view).pay
        stop=next((row for row in stops if radius<=row[0]<radius+200),None)
        if stop:choices[f'Express {stop[0]:.0f} m   +${pay}']=stop[1:],pay
    for d in sorted(getattr(district,'doors',()),key=lambda d:math.dist(here,(d.x,d.z))):
        job=callout(d,view)
        if not job.available(view) or any(isinstance(v,Callout) and v.vault==job.vault for v in choices.values()):continue
        distance=math.dist(here,(d.x,d.z))
        choices[f'{job.title} {distance:.0f} m   +${job.pay}']=job
    if mayhem_mode():
        car=view.road
        if car and car.taken_paint is not None:
            yards=[(math.dist(here,p[:2]),p[:2]) for p in getattr(district,'parking',{}).values()
                   if 180<=math.dist(here,p[:2])<=650]
            if yards:
                distance,point=min(yards)
                price={10:9500,18:7200,23:6300,24:5600,5:8000,25:8000}.get(car.actor_kind,3500)
                job=Sale(car,point,price)
                choices[f'Chop shop {distance:.0f} m   +${job.value()}']=job
    return choices


@dataclass
class Sale:
    car: object
    point: tuple
    price: int

    def value(self):
        premium=750 if self.car.paint!=self.car.taken_paint else 0
        return round(self.price*(1-min(1.,self.car.damage)*.65))+premium

    def blocker(self,view):
        car=self.car
        if car.disabled:return 'Repair the contract vehicle'
        if car.patrol and car.pursuit in ('reported','responding','following','Traffic stop'):
            return 'Buyer waiting · police active'
        if view.road is not car and not any(c is car for c in view.parked_cars):
            return 'Vehicle gone · cancel sale'
        if view.road and view.road is not car:return 'Return to the contract vehicle'
        if not view.road and math.dist(view.camera[:2],(car.x,car.z))>6:
            return 'Stand beside the contract vehicle'
        if math.dist((car.x,car.z),self.point)>16:
            if not view.road:return 'Enter the contract vehicle'
            return delivery_guide(('Buyer',*self.point),*view.camera[:3])[1]
        if view.road:return 'Park here and exit'

    def status(self,view):
        return self.blocker(view) or 'Jobs > Hand over vehicle'

    def handover(self,view):
        if view.sale is not self or not mayhem_mode():return 'Offer expired'
        status=self.blocker(view)
        if status:return status
        car=self.car
        view.parked_cars.remove(car)
        if view.patrol_owner is car:view.patrol_owner=None
        if view.navigation_car is car:view.navigation_car=None
        view.sale=None
        view.wallet+=self.value()
        if getattr(view,'career',None):view.career.save(view)
        return f'Sold for ${self.value()} · Wallet ${view.wallet}'


def accept(view,label,choices):
    if label=='Hand over vehicle' and view.sale:return view.sale.handover(view)
    if label=='Track career job':return 'Open Pause > Career to continue'
    if label=='Cancel sale':
        view.sale=None
        return 'Sale cancelled'
    if label=='Cancel delivery':
        view.food_order=None
        return 'Delivery cancelled'
    if label=='Cancel job':
        view.work_order=None
        return 'Job cancelled'
    if label in ('Track delivery','Track job'):return 'Use Counter at the marked entrance'
    if not isinstance(choices,dict) or label not in choices:return 'No contract here'
    job=choices[label]
    if view.sale or view.food_order or view.work_order or (getattr(view,'career',None) and view.career.target):return 'Finish your current job first'
    if isinstance(job,Callout):
        if not job.available(view):return 'Job closed'
        view.work_order=job
        return job.title+' · enter '+job.name
    if isinstance(job,Sale):
        if not mayhem_mode() or view.road is not job.car:return 'Offer expired'
        view.sale=job
        return 'Deliver this car · fresh paint +$750'
    view.food_order,view.delivery_pay=job
    return 'Express cargo loaded · use Counter at destination'


@dataclass(frozen=True)
class Callout:
    name: str
    x: float
    z: float
    vault: bool
    labor: Labor=field(default=Labor('47-2111.00',45),compare=False)

    @property
    def title(self):
        return 'Vault heist' if self.vault else 'Repair lights'

    @property
    def pay(self):
        return 12000 if self.vault else self.labor.pay

    @property
    def blackout(self):
        return self.vault and (round(self.x*10)+round(self.z*10))%3==0

    @property
    def label(self):
        return f'{self.title}   +${self.pay}'+(' · Blackout' if self.blackout else '')

    def available(self,view):
        return (not self.vault or mayhem_mode()) and self not in view.completed_work

    def finish(self,view):
        if not self.available(view):return 'Job closed'
        from pnw.block_power import dark,restore_at
        if self.blackout and not dark(view,self.x,self.z):return 'Needs blackout · use the exterior relay'
        if not self.vault and dark(view,self.x,self.z):restore_at(view,self.x,self.z)
        view.completed_work.add(self)
        if view.work_order==self:view.work_order=None
        view.wallet+=self.pay
        if self.vault:
            from pnw.outings import StreetRide
            if not view.patrol_owner:
                # An on-foot report has no player car yet. Attach the response
                # to the next vehicle using the regular patrol transfer.
                unit=StreetRide('car')
                unit.x,unit.z=self.x,self.z
                view.patrol_owner=unit
            view.patrol_owner.alert_patrol(theft=True)
        if getattr(view,'career',None):view.career.save(view)
        return f'{self.title} · +${self.pay} · wallet ${view.wallet}'


def callout(room,view=None):
    return Callout(room.name,room.x,room.z,room.kind=='bank',Labor('47-2111.00',45).quote(view,(room.x,room.z)))


class LightBoard:
    """Each button cycles a pair of lights. All 27 states are solvable in <=6 turns."""
    def __init__(self,job):
        self.job=job
        seed=1+(round(job.x*10)*31+round(job.z*10))%26
        self.lights=[seed//k%3 for k in (1,3,9)]
        self.left=6

    def press(self,index):
        self.left-=1
        for i in (index,(index+1)%3):self.lights[i]=(self.lights[i]+1)%3

    def rows(self):
        return ('Turn all three lights green',*(f'Cycle {i+1} + {(i+1)%3+1}' for i in range(3)),'Back')

    def note(self):
        return ' · '.join(('Green','Gold','Red')[v] for v in self.lights)+f'    {self.left} moves'
