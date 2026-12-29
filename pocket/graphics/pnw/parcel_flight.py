"""Depot to porch service, operated by a pilot or by the local dispatch."""
from pnw.professions import Labor
import math

from pnw import neighbors
from pnw.block_jobs import Round,Stop,collection_point


def offer(room,homes):
    launch=room.point(0,-2)
    choices=[e for e in homes if 12<=math.dist(launch,e.point(0,-2))<=55]
    if not choices:return
    e=min(choices,key=lambda h:math.dist(launch,h.point(0,-2)))
    return DroneRun('Drone delivery',[Stop(room,'Scan parcel',collection_point(room,room.point(0,2.9)),station=0),
                    Stop(room,'Launch drone',launch,path=True),
                    Stop(e,'Porch',e.point(0,-2),path=True)],Labor('53-2012.00',30),room)


class DroneRun(Round):
    def work(self,m,v):
        if v.career.mission is not m or m.stage==2:return False
        if m.stage==1:
            if not self.ready(m,v) or v.scout:return False
            v.toggle_scout()
            if not v.scout:return False
            m.pilot=v.scout
            m.hover=None
        return super().work(m,v)

    def update(self,m,v):
        if m.stage!=2:return super().update(m,v)
        if v.scout is None or v.scout is not m.pilot:
            m.stage=1
            m.pilot=None
            return super().update(m,v)
        stop=self.stops[-1]
        m.target=(stop.site.label or 'Porch',*stop.point)
        s=v.scout
        distance=math.dist((s.x,s.z),stop.point)
        high=s.y-v.walk_height(*stop.point)
        m.title='Hover 3–6 m over porch'
        if distance>2.4 or not 2.9<=high<=6.1 or not s.scanning(v,stop.point,[w for w in v.wall_layers if w]):
            if distance<=2.4 and 2.9<=high<=6.1:m.title='Aim at porch marker'
            m.hover=None
            return
        m.title='Hold steady · lowering parcel'
        if m.hover is None:m.hover=v.age
        if v.age-m.hover<1. or v.career.mission is not m:return
        v.street.memory.delivered(self.employer,neighbors.staff(v,self.employer))
        v.street.memory.save()
        s.action(v,'recall')
        m.finish(v,True)


def flight(v,points,x,z,ground):
    a,b=points
    if math.dist(a,(x,z))>80 or v.scout:return
    key=id(points),id(v.nearby_walls)
    if getattr(v,'flight_key',None)!=key:
        v.flight_key=key
        roofs=[w for w in v.wall_layers if w]
        heights=[]
        for i in range(25):
            p=tuple(u+(w-u)*i/24 for u,w in zip(a,b))
            heights.append(max([ground(*p)]+[w.roof_height(*p) for w in roofs]))
        v.flight_level=max(heights)+4
        if any(heights[i]-ground(*p)>1 for i,p in ((0,a),(-1,b))):v.flight_level=math.inf
    level=v.flight_level
    if level-ground(*a)>45:return
    clock=v.age%56
    if clock>=48:return
    back=clock>=24
    t=clock%24
    if back:a,b=b,a
    f=max(0.,min(1.,(t-6)/12))
    y=level if 6<t<18 else level+(ground(*(a if t<=6 else b))+.75-level)*max(0.,1.-min(t,24-t)/6)
    yaw=math.degrees(math.atan2(b[0]-a[0],b[1]-a[1]))
    yield 78,a[0]+(b[0]-a[0])*f,y,a[1]+(b[1]-a[1])*f,yaw,clock,0 if back else 1
    if back:yield 73,a[0],ground(*a),a[1],yaw,0,0
