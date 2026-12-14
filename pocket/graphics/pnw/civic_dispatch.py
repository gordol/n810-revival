"""Isolated planner for a neighborhood. Only bounded, local geometry crosses the pipe."""
import math


def project(point,line):
    best=(float('inf'),0,0,())
    station=0.
    for i,(a,b) in enumerate(zip(line,line[1:])):
        dx,dz=b[0]-a[0],b[1]-a[1]
        length=math.hypot(dx,dz)
        if length<.01:continue
        t=max(0.,min(1.,((point[0]-a[0])*dx+(point[1]-a[1])*dz)/length**2))
        p=a[0]+dx*t,a[1]+dz*t
        best=min(best,(math.dist(p,point),station+t*length,i,p))
        station+=length
    return best


def rounds(homes,paths):
    # Two doorsteps on one public sidewalk. Retain the intervening bends.
    best=None
    for path in paths:
        visits=sorted((at,i,p,door,d) for door,post,_,_,_ in homes
                      if post for d,at,i,p in [project(door,path)] if d<=9)
        for a,b in zip(visits,visits[1:]):
            if not 6<=b[0]-a[0]<=68:continue
            score=a[4]+b[4]
            if best and best[0]<=score:continue
            best=score,[a[3],a[2],*path[a[1]+1:b[1]+1],b[2],b[3]]
    return best[1] if best else []


def plan(homes,shops,paths,snow,hour):
    work={}
    if snow:work['plow']=True
    if snow and homes:
        # Prefer a separate path to the carrier's doorstep.
        work['shovel']=next((walk[-1] for *_,walk in homes if walk),homes[-1][0])
    if not 5<=hour<20:return work
    street=rounds(homes,paths)
    # Some blocks have no mapped sidewalk. Use a verified garden path
    # rather than sending a carrier across an untested gap between houses.
    if not street:
        walks=[walk for *_,walk in homes if walk and math.dist(*walk)>2.]
        if walks:street=max(walks,key=lambda p:math.dist(*p))
    if street:work['paper' if hour<9 else 'mail']=street
    if hour<7:return work
    if hour<17:work['bins']=[bins for _,_,bins,_,_ in homes if bins]
    # Meet a van on the approach when a porch is set back from the curb.
    work['parcels']=[walk[-1] if walk else door for door,post,_,_,walk in homes if post]
    for door,post,bins,bed,_ in homes:
        if bed and not snow:work.setdefault('garden',bed)
    for kind,launch in shops:
        if kind not in ('warehouse','post_office') or 'drone' in work:continue
        candidates=[door for door,post,_,_,_ in homes if post and 12<=math.dist(launch,door)<=55]
        if candidates:work['drone']=[launch,min(candidates,key=lambda p:math.dist(p,launch))]
    return work


if __name__=='__main__':
    import json
    import sys
    for line in sys.stdin:
        print(json.dumps(plan(*json.loads(line)),separators=(',',':')),flush=True)
