"""A drive-in service lane beside a walk-in customer entrance."""
import math

from pnw.shop_floor import fixtures
from pnw.block_jobs import Stop
from pnw.trades import TimedRound
from pnw import block_power


class LiftShift(TimedRound):
    """Operate the customer lift, check each axle and sign the work order."""
    orders={
        'Brake inspection':(12,'Collect tools',(('Check front brakes',2.41),('Check rear brakes',5.19)), 'Return tools'),
        'Tire rotation':(10,'Fetch wheel dolly',(('Remove front pair',2.41),('Swap rear pair',5.19),
                                              ('Fit front pair',2.41),('Torque rear nuts',5.19)), 'Stow wheel dolly'),
        'Oil service':(15,'Collect oil and filter',(('Drain old oil',2.6),('Replace filter',2.2)), 'Recycle used oil'),
    }

    def __init__(self,room,name='Brake inspection'):
        pay,first,tasks,last=self.orders[name]
        bench=room.depth-1.38
        steps=[(first,-.72,bench),('Raise lift',-.42,3.8)]
        steps.extend((operation,-.76,depth) for operation,depth in tasks)
        self.lower=len(steps)
        steps.append(('Lower lift',-.42,3.8))
        if name=='Oil service':steps.append(('Refill and check level',-.78,1.62))
        steps.append((last,-.72,bench))
        super().__init__(name,[Stop(room,label,room.point(u,d)) for label,u,d in steps],0,room)
        # Flat labor credit per ticket, independent of step count and walking distance.
        self.pay=pay

    def label(self):
        return f'{self.name} · {self.employer.name} · Technician pay +${self.pay}'

    def props(self,stage,x,z,ground,room):
        if not stage or room!=self.employer or self.name=='Brake inspection':return
        tire=self.name=='Tire rotation'
        # Follow the bay aisle, keeping the dolly beside the working axle.
        depth=self.stops[stage].point
        _,d=room.local(*depth)
        a,b=room.point(-1.15,d+.46 if d<5.9 else d-.42)
        yield 73,a,room.floor(ground,a,b)+.04,b,math.degrees(math.atan2(room.nx,room.nz)),28 if tire else 29,stage

    def blocked(self,v):
        from pnw.opening_hours import open_now
        r=self.employer
        if not open_now(v,r):return 'Shop closed'
        if block_power.dark(v,r.x,r.z):return 'Lift needs power'

    def available(self,v):return not self.blocked(v)

    def at_site(self,m,v):
        return self.available(v) and super().at_site(m,v) and math.dist(v.camera[:2],self.stops[m.stage].point)<.83

    def update(self,m,v):
        super().update(m,v)
        message=self.blocked(v)
        if message:m.title=message

    def height(self,m,age):
        t=0. if self.started is None else min(1.,max(0.,(age-self.started)/2.4))
        return .89*(t if m.stage==1 else 1. if 2<=m.stage<self.lower else 1.-t if m.stage==self.lower else 0.)


def render(room,panel):
    box,label=fixtures(panel)
    w,d=room.width,room.depth
    blue=(.09,.21,.32)
    steel=(.35,.39,.41)
    yellow=(.96,.66,.12)
    red=(.64,.10,.07)
    pale=(.75,.78,.77)
    dark=(.10,.12,.13)
    def slab(l,r,a,b,h,tone,material=0.):
        panel(((l,h,a),(r,h,a),(r,h,b),(l,h,b)),tone,material)

    # The garage uses a dry slab, even in rain. Saw cuts and tire paths
    # are aligned with the lift. Only the threshold slopes into the street.
    for a,b in ((0,1),(1,d)):
        slab(-w,w,a,b,.027,(.48,.49,.48))
        for u in (-2.4,0,2.4):slab(u-.009,u+.009,a,b,.031,steel)
        for u in (-4.05,-.75):slab(u-.046,u+.046,a,b,.035,yellow)
        for u in (-3.16,-1.64):slab(u-.13,u+.13,a,b,.032,(.40,.41,.40))
    for depth in (2.6,5.2):slab(-w,w,depth,depth+.018,.032,steel)
    slab(-w,w,0,d,3.28,pale)
    for u in (-3.82,-.95,2.35):
        for depth in (2.,d-2.):
            slab(u-.105,u+.105,depth-.76,depth+.76,3.19,(.95,.97,1.),.247)
    # Roll-up tracks, raised shutter, separate reception door.
    for u in (-4.18,-.62):
        box(u,.08,0,.13,.19,3.22,steel)
        box(u,1.42,3.02,.11,2.84,.1,steel)
        box(u,.42,0,.12,.12,.88,yellow)
    for i in range(11):box(-2.4,.14+i*.25,3.03,3.42,.238,.04,pale)
    for l,r in ((-w,-4.2),(.68,w)):
        box((l+r)/2,.04,0,r-l,.1,.86,blue)
        box((l+r)/2,.04,2.43,r-l,.1,.85,blue)
    box(-2.4,.02,2.74,3.59,.14,.54,blue)
    label('SERVICE',-2.4,-.06,2.88,3.2,.26)
    label('OFFICE',2.46,-.04,2.78,2.9,.25)
    for u in (-4.,-1.,1.,4.):
        box(u,d-.22,0,1.86,.41,.89,blue)
        box(u,d-.22,.89,1.86,.44,.06,steel)
    box(0,d,0,2*w,.06,3.28,pale)
    box(0,d-.04,1.86,2*w,.04,.68,blue)
    label('BAY 01',-2.4,d-.09,2.04,2.6,.31)
    for s in (-1,1):
        box(s*w,d/2,0,.08,d,3.28,pale)
        box(s*(w-.05),d/2,1.86,.04,d,.68,blue)
    # Lift controls on the aisle side of the column.
    box(-1.13,3.8,.04,.13,.19,1.2,steel)
    box(-1.03,3.8,1.,.14,.26,.35,yellow)
    for i,tone in enumerate((red,(.09,.48,.21))):
        box(-.95,3.8,1.07+i*.14,.035,.08,.08,tone)
    # Rolling tool chest and wall of sockets.
    for u in (-3.32,-1.55):
        box(u,d-.52,.15,1.42,.76,1.04,red)
        for i in range(6):box(u,d-.91,.26+.16*i,1.27,.045,.046,steel)
        for i in range(10):box(u-.59+.13*i,d-.14,1.31,.052,.12,.41-.018*i,dark)
    # A low partition keeps the bay visible from the waiting area.
    box(.64,d*.61,.03,.12,d*.66,1.,blue)
    box(.64,d*.61,1.03,.19,d*.66,.06,steel)
    box(2.69,d-.99,.03,3.35,.69,.99,blue)
    box(2.69,d-.99,1.02,3.42,.74,.06,steel)
    box(2.53,d-.96,1.08,.45,.17,.38,dark)
    label('SERVICE DESK',2.72,d-.09,2.05,3.45,.28)
    for i in range(3):
        depth=1.62+.8*i
        box(w-.49,depth,.04,.51,.61,.41,steel)
        box(w-.28,depth,.44,.11,.62,.51,blue)


def clearance(room,u,d):
    for left,right,front,back in ((-3.68,-1.12,1.2,6.36),(.23,1.05,room.depth*.28-.32,room.depth),
                                  (1.05,room.width,room.depth-1.68,room.depth),
                                  (room.width-1.05,room.width,1.,3.9)):
        if left<u<right and front<d<back:
            _,u,d=min((abs(u-left),left,d),(abs(u-right),right,d),(abs(d-front),u,front),(abs(d-back),u,back))
    return room.point(u,d)


def actors(room,age,ground,worker,open_now,mission=None):
    phase=(age+round(room.x))%36
    lift=min(1.,phase/5,(36-phase)/5)*.89 if open_now else 0.
    route=mission.route if mission else None
    operating=isinstance(route,LiftShift) and route.employer==room
    if operating:lift=route.height(mission,age)
    x,z=room.point(-2.4,3.8)
    angle=math.degrees(math.atan2(room.nx,room.nz))
    yield 79,x,room.floor(ground,x,z)+.04,z,angle,lift,round(room.x)%10
    if not open_now:return
    t=min(1.,phase/4,max(0.,(22-phase)/4))
    a,b=room.point(-.88,2.41+2.78*t)
    walking=0<t<1
    heading=angle+(180 if phase<4 else 0) if walking else angle+90
    if not operating:yield 0,a,room.floor(ground,a,b),b,heading,phase*9%12 if walking else 12.5,worker[6]
    u,v=room.point(2.3,room.depth-2.07)
    yield 0,u,room.floor(ground,u,v),v,angle+112,12.5,worker[6]^347
