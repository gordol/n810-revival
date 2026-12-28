"""Completed work on mapped homes. Store only the address, fittings and crop time."""
from dataclasses import dataclass,replace
import math
import time

from pnw import block_power,neighbors
from pnw.world_edits import CROP_TIME


@dataclass(frozen=True)
class Improvements:
    trellis:bool=False
    planted:int=0
    solar:bool=False
    condenser:int=0
    cable:int=0
    railing:bool=False
    painted:bool=False

    def growth(self):
        if not self.planted:return 0
        return min(100,1+int(99*max(0,time.time()-self.planted)/CROP_TIME))


EMPTY=Improvements()


def decode(rows):
    if not isinstance(rows,dict):raise ValueError
    result={}
    for key,row in rows.items():
        if (len(key)!=24 or any(c not in '0123456789abcdef' for c in key)
                or not isinstance(row,list) or len(row) not in (5,7)):raise ValueError
        frame,stamp,solar,fan,box=row[:5]
        if (any(type(flag)!=bool for flag in row[5:]) or type(frame)!=bool or type(solar)!=bool or type(stamp)!=int or not 0<=stamp<2**40
                or (stamp and not frame) or any(type(i)!=int or not 0<=i<=4 for i in (fan,box))
                or (fan and fan==box)):raise ValueError
        result[key]=Improvements(*row)
    return result


def get(v,e):
    sites=getattr(getattr(v,'career',None),'frontages',None)
    return sites.get(neighbors.address(e,0),EMPTY) if sites else EMPTY


def install(v,e,**changes):
    v.career.frontages[neighbors.address(e,0)]=replace(get(v,e),**changes)


def sockets(e):
    # Save an index relative to the front door, never an elevation or mesh.
    return tuple(e.point(s*min(e.width-.55,3.45),d)
                 for s in (-1,1) for d in (-1.05,-2.75))


def actors(v,x,z,ground,night):
    """Resolve fittings only on loaded houses, including from passing vehicles."""
    if not v.career.frontages:return
    mission=v.career.mission
    route=mission.route if mission else None
    for e in v.neighborhood.entries:
        if e.floors!=1 or abs(e.x-x)>60 or abs(e.z-z)>60:continue
        site=get(v,e)
        if site is EMPTY:continue
        active=getattr(route,'model',None)
        if active and route.stops[0].site!=e:active=None
        angle=math.degrees(math.atan2(e.nx,e.nz))
        if site.railing:yield from porch(e,16,2)
        if site.painted:yield from porch(e,27,2)
        if site.trellis and e.bed:
            a,b=e.bed
            picked=(getattr(route,'tool',None)==24 and route.home==e and mission.stage==2)
            yield 73,a,ground(a,b)+.4,b,angle,20,0 if picked else site.growth()
        if site.solar:
            for a,y,b in e.stakes:yield 73,a,y,b,angle,21,int(night)
        for index,model in ((site.condenser,4),(site.cable,5)):
            if not index or (active==model and mission.stage):continue
            a,b=sockets(e)[index-1]
            live=not block_power.dark(v,e.x,e.z)
            if model==5:live=live and not block_power.offline(v,e.x,e.z)
            yield 73,a,ground(a,b),b,angle,model+10,2 if live else 0


def porch(e,model,state):
    # Use the threshold rather than the yard elevation on split entries.
    angle=math.degrees(math.atan2(e.nx,e.nz))
    y=e.main-e.landing
    if model==16:
        for side in (-1,1):
            x,z=e.point(side*.91,-.56)
            yield 73,x,y,z,angle+90,16,state
    else:
        x,z=e.point(0,-.08)
        yield 73,x,y,z,angle,27,state
