"""A field bed advances on watered nights, never on render ticks."""
from dataclasses import dataclass
import math

# Pantry key, field label and watered nights to maturity.
CROPS=(None,('Greens','greens',2),('Potato','potatoes',3))


@dataclass
class Plot:
    crop:int
    growth:int=0
    wet:int=0
    previous:int=0

    def valid(self):
        return (all(type(i)==int for i in (self.crop,self.growth,self.wet,self.previous))
                and 0<=self.crop<len(CROPS) and 0<=self.previous<len(CROPS)
                and self.wet in (0,1) and 0<=self.growth<=(CROPS[self.crop][2] if self.crop else 0))

    def overnight(self,rain):
        if self.crop and (rain or self.wet):
            self.growth=min(self.growth+1,CROPS[self.crop][2])
        self.wet=0

    @property
    def amount(self):
        return 4 if self.previous and self.previous!=self.crop else 3


def rows(v,p):
    bed=p.plot
    if not bed or not bed.crop:
        for i,(_,label,days) in enumerate(CROPS[1:],1):
            bonus=' · rotation +1' if bed and bed.previous and bed.previous!=i else ''
            yield f'Plant {label} · {days} watered nights'+bonus,'seed'+str(i)
        return
    key,label,days=CROPS[bed.crop]
    if bed.growth==days:
        if v.career.household.count(key)+bed.amount<=99:
            yield f'Harvest {label} · {bed.amount} for kitchen','pick'
        else:yield 'Pantry full · keep crop in bed','inspect_bed'
    elif bed.wet or v.weather in (2,5):
        yield f'{label.title()} · watered · {days-bed.growth} nights left','inspect_bed'
    else:
        yield f'Water {label} · {bed.growth}/{days} nights','water'
        if v.career.circle.guest is not None and not v.career.fieldbook.camp:
            yield 'Ask friend to water bed','irrigate'


def plants(bed,point,quad,log,rng):
    # Cupped rosettes below knee height, or taller branching potato vines.
    potato=bed.crop==2
    growth=bed.growth/CROPS[bed.crop][2]
    for i in range(6):
        x=1.61+.51*(i%2)+rng.uniform(-.04,.04)
        z=-2.+.51*(i//2)+rng.uniform(-.045,.045)
        size=.33+.67*growth
        height=.095+size*(.46 if potato else .13)
        if potato:log(point(x,z,.072),point(x,z,height),.011,.56,(.20,.34,.075),4)
        for j in range(12):
            a=j*2.4+i
            radius=rng.uniform(.19,.26)*size*(1-j*.031)
            u,d=math.cos(a)*radius,math.sin(a)*radius
            width=.245 if potato else .42
            h=.10+(height-.10)*(j/12 if potato else 0.)
            lift=size*(.046+j*.006 if potato else .05+j*.016)
            shade=rng.uniform(.77,1.14)
            c=tuple(shade*k for k in ((.112,.32,.077) if potato else (.27,.49,.113)))
            mid=point(x+.57*u,z+.57*d,h+.74*lift)
            tip=point(x+u,z+d,h+lift)
            for side in (-1,1):
                rim=point(x+.59*u-side*d*width,z+.59*d+side*u*width,h+.83*lift+.02)
                quad(point(x,z,h),rim,tip,mid,c)
        if potato and growth==1:
            for j in range(5):
                a=j*math.tau/5
                u,d=.031*math.cos(a),.031*math.sin(a)
                quad(point(x,z,height),point(x+.64*u-.4*d,z+.64*d+.4*u,height+.018),
                     point(x+u,z+d,height+.025),point(x+.64*u+.4*d,z+.64*d-.4*u,height+.018),
                     (.92,.85,.98))
