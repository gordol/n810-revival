"""Small, repeatable animal ranges in the loaded Puget Sound canopy."""
from array import array
from functools import lru_cache
import math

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
        if len(points)<(3 if forest else 10) or seed%4:continue
        x,z=points[(seed//13)%len(points)]
        reach=4.
        # The whole movement envelope must fit between streets and buildings.
        if blocked(x,z,reach+2.):continue
        kind=(seed//4)%6
        kind=0 if kind<3 and (forest or len(points)>=18) else 1+kind%3
        sites.append((kind,x,z,seed))
    return sites


def animals(sites,spans,age,daylight,x,z,ground):
    from pnw.scene import AnimalDraw
    visible=[]
    for kind,cx,cz,seed in sites:
        distance=math.hypot(cx-x,cz-z)
        if distance>170 or (kind==1 and daylight>.68):continue
        phase=(age+seed%190)*(.11 if kind==0 else .22)
        px=cx+3.4*math.sin(phase)
        pz=cz+2.1*math.cos(phase)
        yaw=math.degrees(math.atan2(2.1*math.sin(phase),3.4*math.cos(phase)))
        first,stride,frames,index,count=spans[kind]
        cycle=(age*(2.4 if kind==0 else 4.2)+seed%frames)%frames
        f=int(cycle)
        visible.append((distance,AnimalDraw(first+f*stride,first+(f+1)%frames*stride,index,count,stride,
                        cycle-f,px,ground(px,pz),pz,yaw,.32,0.,0.)))
    draws=[d for _,d in sorted(visible,key=lambda pair:pair[0])[:8]]
    return (AnimalDraw*len(draws))(*draws)
