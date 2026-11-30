"""Offline intermodal consists on connected Puget Sound freight tracks."""
from bisect import bisect_right
from functools import lru_cache
import json
import math
from pathlib import Path
from pnw.terrain import location


@lru_cache(maxsize=1)
def corridors():
    source=Path(__file__).resolve().parents[1]/'assets/seattle/port-rail.json'
    result=[]
    for rows in json.loads(source.read_text()).values():
        points=[location('sound',lat/1e6,lon/1e6) for lon,lat,_ in rows]
        distances=[0.]
        for a,b in zip(points,points[1:]):distances.append(distances[-1]+math.dist(a,b))
        result.append((points,distances,[bool(row[2]) for row in rows]))
    return tuple(result)


def point(route,at):
    points,distances,covered=route
    i=max(0,min(len(points)-2,bisect_right(distances,at)-1))
    a,b=points[i:i+2]
    f=max(0.,min(1.,(at-distances[i])/(distances[i+1]-distances[i])))
    return a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1]),math.atan2(b[0]-a[0],b[1]-a[1]),covered[i]


def nearby(x,y,z,age,ground):
    actors=[]
    rumble=0.
    for index,route in enumerate(corridors()):
        end=route[1][-1]
        # Synthetic departures start beyond the visible end, with enough time
        # for every car to clear the line before another service enters.
        speed=8.5 if index==0 else 13.
        spacing=speed*(540 if index==0 else 680)
        first=(age*speed+175.+index*110)%spacing
        for n in range(math.ceil((end+320-first)/spacing)):
            head=first+n*spacing
            hx,hz,_,_=point(route,head)
            if math.hypot(x-hx,z-hz)>2100:continue
            for car in range(16):
                at=head-car*19.
                if not 0<=at<=end:continue
                px,pz,heading,covered=point(route,at)
                if covered:continue
                distance=math.hypot(x-px,z-pz)
                if distance>1700:continue
                bed=ground(px,pz)
                distance=math.hypot(distance,y-bed)
                rumble=max(rumble,(1. if car==0 else .48)/(1.+distance/125.)**1.6)
                if distance<1350:
                    actors.append((30 if car==0 else 31,px,bed+.18,pz,math.degrees(heading),0.,car%5))
    return actors,rumble


def track_mesh(ground,quad):
    for points,_,covered in corridors():
        for i,(a,b) in enumerate(zip(points,points[1:])):
            if covered[i]:continue
            length=math.dist(a,b)
            nx,nz=(b[1]-a[1])/length,(a[0]-b[0])/length
            pieces=math.ceil(length/50.)
            for j in range(pieces):
                for left,right,lift,color in ((-1.75,1.75,.10,(.30,.29,.27)),(-.76,-.68,.18,(.54,.55,.54)),(.68,.76,.18,(.54,.55,.54))):
                    face=[]
                    for f,lateral in ((j,left),(j,right),(j+1,right),(j+1,left)):
                        x=a[0]+(b[0]-a[0])*f/pieces+nx*lateral
                        z=a[1]+(b[1]-a[1])*f/pieces+nz*lateral
                        face.append((x,ground(x,z)+lift,z))
                    quad(face,color)
