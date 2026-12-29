"""Local services. The view drops stale plans and only animates nearby actors."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import subprocess
import sys

from pnw import neighbors


def snapshot(entries,doors,routes,x,z,snow,hour):
    homes=[(e.point(0,-2),e.post,e.bins,(e.point(e.local(*e.bed)[0]-.85,-1.65),e.bed) if e.bed else (),e.approach) for e in entries[:16] if e.post]
    shops=[]
    for d in doors:
        if d.kind in ('warehouse','post_office') and math.hypot(d.x-x,d.z-z)<=80:
            shops.append((d.kind,d.point(0,-2)))
            if len(shops)==8:break
    nearby=routes.nearby(x,z) if hasattr(routes,'nearby') else routes
    paths=[]
    if len(homes)>1:
        for way,line,*_ in nearby:
            if way>=0 and 2<=len(line)<=64:paths.append(line)
            if len(paths)>=64:break
    return homes,shops,paths,snow,hour


class Dispatch:
    """One outstanding exchange, no tick messages, no shared simulation state."""
    def __init__(self):
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='civic-pipe')
        self.child=self.pending=self.sent=None
        self.work={}
        self.failed=False

    def exchange(self,*args):
        if self.child is None:
            self.child=subprocess.Popen([sys.executable,'-ISu',str(Path(__file__).with_name('civic_dispatch.py'))],
                                        stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        self.child.stdin.write(json.dumps(snapshot(*args),separators=(',',':')).encode()+b'\n')
        self.child.stdin.flush()
        return json.loads(self.child.stdout.readline(16384))

    def stop(self):
        if self.child:
            with self.child:
                self.child.stdin.close()
                self.child.wait()

    def close(self):
        self.pool.submit(self.stop)
        self.pool.shutdown(wait=False)

    def poll(self,v,x,z):
        h=v.neighborhood
        hour=neighbors.hour(v)
        period=sum(hour>=n for n in (5,7,9,17,20))
        key=id(h.entries),id(h.doors),id(h.foot_routes),v.weather==6,period
        if key!=self.sent:self.work={}
        if self.pending and self.pending.done():
            try:
                reply=self.pending.result()
                if key==self.sent:self.work=reply
            except (OSError,ValueError,subprocess.SubprocessError):
                self.failed=True
            self.pending=None
        if not self.failed and not self.pending and key!=self.sent:
            self.sent=key
            if h.entries or v.weather==6:
                self.pending=self.pool.submit(self.exchange,h.entries,h.doors,h.foot_routes,x,z,v.weather==6,hour)
        return self.work


def commute(points,age):
    legs=[(a,b,math.dist(a,b)) for a,b in zip(points,points[1:]) if math.dist(a,b)>.01]
    if not legs:return
    duration=sum(d for _,_,d in legs)/1.3+4.
    clock=age%(2*duration)
    if clock>=duration:
        legs=[(b,a,d) for a,b,d in reversed(legs)]
        clock-=duration
    at=clock*1.3
    for a,b,d in legs:
        if at<d:break
        at-=d
    else:return *b,math.degrees(math.atan2(b[0]-a[0],b[1]-a[1])),12.5
    t=at/d
    return a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,math.degrees(math.atan2(b[0]-a[0],b[1]-a[1])),clock*11%12


def outdoors(v,x,z,ground):
    work=v.dispatch.poll(v,x,z)
    for job,points in work.items():
        if job in ('plow','bins','parcels'):continue
        if job=='mail' and getattr(v,'post',None):continue
        if job=='drone':
            from pnw.parcel_flight import flight
            yield from flight(v,points,x,z,ground)
            continue
        if job in ('mail','paper'):
            trip=commute(points,v.age)
            if not trip:continue
            a,b,yaw,gait=trip
            tool=1 if job=='paper' else 2
        elif job=='garden':
            (a,b),(u,w)=points
            # Face the actual planter. Let the player tend a contracted bed.
            route=getattr(getattr(getattr(v,'career',None),'mission',None),'route',None)
            if route and getattr(getattr(route,'home',None),'bed',())==(u,w):continue
            yaw=math.degrees(math.atan2(u-a,w-b))
            gait=12.5
            tool=4 if v.weather in (2,5) else 5
        else:
            a,b=points
            yaw,gait=math.sin(v.age*.8)*34,12.5
            tool=3
        if math.hypot(a-x,b-z)>55:continue
        y=ground(a,b)
        yield 0,a,y,b,yaw,gait,131072+1391*tool
        yield 77,a,y,b,yaw,v.age%12,tool


class CurbService:
    """Borrow live delivery vans. Never place a second vehicle on a lane."""
    def __init__(self):
        self.work={}
        self.done={}
        self.handoff={}
        self.fleet={}
        self.expire_at=0.

    def begin(self,work,age):
        self.work=work
        self.fleet.clear()
        self.handoff.clear()
        if self.done and age>=self.expire_at:
            self.done={p:t for p,t in self.done.items() if age<t[0]}
            self.expire_at=age+1

    def approach(self,key,identity,kind,x,z,yaw,age,speed,signals):
        if kind==17 and self.work.get('plow') and identity%3==0:
            self.fleet[identity]=3
            return 6.
        if kind!=5:return math.inf
        pickup=identity%2==0
        targets=self.work.get('bins' if pickup else 'parcels',())
        if not targets:return math.inf
        self.fleet[identity]=1 if pickup else 2
        sn,cs=math.sin(yaw),math.cos(yaw)
        limit=math.inf
        for a,b in targets:
            dx,dz=a-x,b-z
            along,side=dx*sn+dz*cs,dx*cs-dz*sn
            if not (2.2<side<10 and -.4<along<22):continue
            target=a,b,pickup
            if any(math.hypot(a-u,b-v)<16 for u,v,*_ in signals):continue
            until=self.done.get(target)
            if until:
                end,owner=until[0]-90,until[1]
                if owner!=key or age>=end:continue
                self.handoff[identity]=a,b,pickup,(age-end+6)/6
                return 0.
            if along<.65 and abs(speed)<.5:
                self.done[target]=(age+96,key)
                self.handoff[identity]=a,b,pickup,0.
                return 0.
            limit=min(limit,math.sqrt(6*max(0.,along-.25)))
        return limit

    def actors(self,identity,x,z,yaw,ground):
        a,b,trash,t=self.handoff[identity]
        u,v=x+1.55*math.cos(yaw),z-1.55*math.sin(yaw)
        f=min(1.,min(t,1-t)*2.5)
        px,pz=u+(a-u)*f,v+(b-v)*f
        heading=math.degrees(math.atan2(a-u,b-v))+(180 if t>.6 else 0)
        y=ground(px,pz)
        yield 0,px,y,pz,heading,12.5 if f==1 else t*60%12,131072+(identity&32767)
        if trash and t>.5 or not trash and t<.5:
            yield 73,px+.33*math.sin(math.radians(heading)),y+.85,pz+.33*math.cos(math.radians(heading)),heading,int(trash),0
        elif not trash:yield 73,a,ground(a,b),b,heading,0,0
