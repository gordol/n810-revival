"""Small, repeatable animal ranges in the loaded Puget Sound canopy."""
from array import array
from functools import lru_cache
import math
import random

SPECIES=(('columbia_black_tailed_deer',1.48),('raccoon',.78),('squirrel',.45),('american_crow',.45))


@lru_cache(maxsize=1)
def models():
    from pnw.scene import append_animals
    vertices=array('f')
    indices,spans=append_animals(vertices,animals=[(name,0.,0.,scale) for name,scale in SPECIES])
    return vertices,indices,spans


def attach(mesh):
    vertices,indices,spans=models()
    offset=len(mesh)//7
    mesh.extend(vertices)
    return indices,[(first+offset,*rest) for first,*rest in spans]


def habitat_sites(woods,trees,blocked):
    # Keep sparse street trees out of the deer population. A cluster of mapped
    # park trees also works in older packs with no woodland polygon samples.
    groups={}
    for points,is_wood in ((woods,True),(trees,False)):
        for x,z in points:
            group=groups.setdefault((math.floor(x/128),math.floor(z/128)),[[],[]])
            group[int(is_wood)].append((x,z))
    sites=[]
    for (i,j),(street,forest) in groups.items():
        seed=(i*73856093 ^ j*19349663)&0xffffffff
        points=sorted(set(forest or street))
        if len(points)<(3 if forest else 10):continue
        x,z=points[(seed//13)%len(points)]
        reach=4.
        # The whole movement envelope must fit between streets and buildings.
        if blocked(x,z,reach+2.):continue
        sites.append((bool(forest or len(points)>=18),x,z,seed))
    return sites


def deer_chance(daylight):
    twilight=max(0.,1.-abs(daylight-.43)/.40)
    return .045+.22*twilight


class Encounters:
    def __init__(self,rng=None):
        self.rng=rng or random.Random()
        self.nearby={}
        self.alerts={}

    def approach(self,sites,x,z,daylight):
        self.nearby={k:v for k,v in self.nearby.items() if math.hypot(x-k[0],z-k[1])<340}
        self.alerts={k:v for k,v in self.alerts.items() if k in self.nearby}
        active=[]
        for deer_cover,cx,cz,seed in sites:
            key=(cx,cz)
            if math.hypot(x-cx,z-cz)>230:continue
            if key not in self.nearby:
                roll=self.rng.random()
                deer=deer_chance(daylight) if deer_cover else 0.
                raccoon=.13 if daylight<.55 else .016
                if roll<deer:kind=0
                elif roll<deer+raccoon:kind=1
                elif roll<deer+raccoon+.12:kind=2
                elif roll<deer+raccoon+.23:kind=3
                else:kind=None
                self.nearby[key]=kind
            kind=self.nearby[key]
            if kind is not None:active.append((kind,cx,cz,seed))
        return active


def animals(sites,spans,age,x,z,ground,alerts=None,vehicles=()):
    from pnw.scene import AnimalDraw
    visible=[]
    for kind,cx,cz,seed in sites:
        distance=math.hypot(cx-x,cz-z)
        if distance>170:continue
        phase=(age+seed%190)*(.11 if kind==0 else .22)
        px=cx+3.4*math.sin(phase)
        pz=cz+2.1*math.cos(phase)
        yaw=math.degrees(math.atan2(2.1*math.sin(phase),3.4*math.cos(phase)))
        lift=0.
        if alerts is not None:
            key=(cx,cz)
            # Evaluate terrain once per animal, never once per car. Nearby
            # traffic on a different deck should not trigger a retreat.
            level=ground(cx,cz) if vehicles else 0.
            threat=min(((math.hypot(vx-cx,vz-cz),vx,vz) for vx,vy,vz in vehicles
                        if abs(vx-cx)<33 and abs(vz-cz)<33 and abs(vy-level)<4),default=(math.inf,0,0))
            gap,vx,vz=threat
            if key not in alerts and gap<(24.,12.,9.,14.)[kind]:
                alerts[key]=(age,px,pz,(cx-vx)/max(.01,gap),(cz-vz)/max(.01,gap))
            if key in alerts:
                start,ox,oz,dx,dz=alerts[key][:5]
                elapsed=age-start
                pause=(1.2,.28,.14,.08)[kind]
                advance=max(0.,min(1.,(elapsed-pause)/(1.6,1.3,.85,1.6)[kind]))
                advance=advance*advance*(3.-2.*advance)
                # Remain inside the checked habitat envelope while on the ground.
                end_x,end_z=cx+3.9*dx,cz+3.9*dz
                px,pz=ox+(end_x-ox)*advance,oz+(end_z-oz)*advance
                yaw=math.degrees(math.atan2(-dz,dx))+(180 if elapsed<pause else 0)
                if kind==3:lift=3.1*advance
                if gap>32 and elapsed>4:
                    since=alerts[key][5] if len(alerts[key])>5 else age
                    alerts[key]=(start,ox,oz,dx,dz,since)
                    blend=min(1.,(age-since)/2.)
                    px+=(cx+3.4*math.sin(phase)-px)*blend
                    pz+=(cz+2.1*math.cos(phase)-pz)*blend
                    lift*=1.-blend
                    if blend>=1:del alerts[key]
                elif len(alerts[key])>5:alerts[key]=alerts[key][:5]
        first,stride,frames,index,count=spans[kind]
        cycle=(age*(2.4 if kind==0 else 4.2)+seed%frames)%frames
        if alerts and (cx,cz) in alerts and kind!=3 and (elapsed<pause or advance>=1):cycle=0.
        f=int(cycle)
        visible.append((distance,AnimalDraw(first+f*stride,first+(f+1)%frames*stride,index,count,stride,
                        cycle-f,px,ground(px,pz)+lift,pz,yaw,.32,0.,0.)))
    draws=[d for _,d in sorted(visible,key=lambda pair:pair[0])[:8]]
    return (AnimalDraw*len(draws))(*draws)


def trail_world(loader,*args):
    """Attach survey animals on the loader thread after reading the baked scene.

    Preserve the terrain count and any local animation indices. Never store
    extra spans in a terrain pack or invalidate a valley cache for this.
    """
    field,origin,mesh,count,indices,spans,base,shade=loader(*args)
    extra,poses=attach(mesh)
    offset=len(indices)
    indices.extend(extra)
    combined=[*spans,*((first,stride,n,start+offset,size) for first,stride,n,start,size in poses)]
    return field,origin,mesh,count,indices,combined,base,shade
