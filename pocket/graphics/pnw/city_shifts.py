"""Promote nearby scheduled trips to live actors, retaining local traffic budgets."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache
import json
from math import floor,hypot
import sqlite3
import subprocess
import sys
import zlib

from pnw import city_timetable,local_drives,municipal
from pnw.city_timetable import DAY
from pnw.district_drives import Address,lane
from pnw.traffic import make_route,point


def phase(kind,when,length,age):
    """Return direction and elapsed game seconds without replaying distant ticks."""
    if kind:
        elapsed=(age-when)%((7 if kind==municipal.REFUSE else 14)*DAY)
        # Upper bound includes dwell at all eight potential addresses.
        if elapsed<=length/4.2+36:return False,elapsed
    else:
        duration=length/9.
        inbound=(age-when+duration)%DAY
        if inbound<duration:return False,inbound
        outbound=(age-when-240)%DAY
        if outbound<duration:return True,outbound


@lru_cache(maxsize=128)
def path_for(data,kind,back):
    line,extra=json.loads(zlib.decompress(data))
    if kind:
        return make_route(line),[(at,Address(label,tuple(pos))) for at,label,pos in extra]
    return lane(line[::-1] if back else line),extra


class Window:
    """Read intersecting cells on a worker. No database calls on the frame thread."""
    def __init__(self,path):
        self.path=path
        self.cell=None
        self.next_read=0.
        self.rows=[]

    def sample(self,x,z,age,moving,exclude):
        cell=floor(x/512),floor(z/512)
        if self.cell!=cell or age>=self.next_read:
            with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True,timeout=.1)) as db:
                rows={}
                for i in range(cell[0]-1,cell[0]+2):
                    for j in range(cell[1]-1,cell[1]+2):
                        for key,who,kind,when,length,data in db.execute(
                                'SELECT id,who,kind,phase,length,data FROM cells JOIN trips USING(id) WHERE x=? AND z=?',(i,j)):
                            rows[key]=who,kind,when,length,data
                self.rows=list(rows.values())
                self.cell=cell
                self.next_read=float('inf') if db.execute('PRAGMA user_version').fetchone()[0] else age+4
        found=[]
        # Round-robin the sample so early rows cannot monopolize a busy street.
        taken=[0]*6
        start=int(age)*73%max(1,len(self.rows))
        for offset in range(len(self.rows)):
            who,kind,when,length,data=self.rows[(start+offset)%len(self.rows)]
            if not kind and not moving:continue
            if taken[kind]>=(32 if not kind else 12):continue
            state=phase(kind,when,length,age)
            if not state:continue
            back,elapsed=state
            key=who,kind,back,round(age-elapsed,4)
            if key in exclude:continue
            taken[kind]+=1
            road,extra=path_for(data,kind,back)
            if not road:continue
            if kind:
                duration=road[1][-1]/(6 if kind==4 else 4.2)+(4.5*len(extra) if kind==4 else 0.)
                if elapsed>=duration:continue
            elif elapsed*9>=road[1][-1]-8:continue
            at=min(road[1][-1],elapsed*(4.2 if kind else 9.))
            a,b,_=point(road,at,1.8)
            gap=hypot(x-a,z-b)
            if gap<500:found.append((gap,key,road,extra))
        return sorted(found,key=lambda row:row[0])


class Schedule:
    def __init__(self,path):
        self.path=path
        self.reader=ThreadPoolExecutor(max_workers=1,thread_name_prefix='shift-window')
        self.child=self.pending=self.window=None
        self.next=0.
        self.queue=deque()
        self.used={}
        self.closed=False

    def close(self):
        if self.closed:return
        self.closed=True
        self.reader.submit(self.stop)
        self.reader.shutdown(wait=False)

    def stop(self):
        if self.child:
            if self.child.poll() is None:self.child.terminate()
            self.child.wait()

    def query(self,x,z,age,moving,exclude):
        try:
            if self.window is None:
                target=city_timetable.cache(self.path)
                complete=False
                if target.exists():
                    with closing(sqlite3.connect(target.as_uri()+'?mode=ro',uri=True,timeout=.1)) as db:
                        complete=db.execute('PRAGMA user_version').fetchone()[0]
                if not complete:
                    self.child=subprocess.Popen([sys.executable,'-IS',city_timetable.__file__,
                                                 str(self.path),str(target),str(x),str(z)])
                self.window=Window(target)
            elif self.child:self.child.poll()
            return self.window.sample(x,z,age,moving,exclude)
        except (OSError,sqlite3.Error,zlib.error,ValueError):
            # The first district may still be compiling or the cache read-only.
            return []

    def release_distant(self,v,x,z):
        # Leave room for the next neighborhood. Only ordinary timetable actors
        # can be reconstructed from clock time, never a player's assigned truck.
        for who,trip in list(v.commuters.items()):
            key=getattr(trip,'timetable_key',None)
            if key and hypot(trip.body.x-x,trip.body.z-z)>600:
                del v.commuters[who]
                self.used.pop(key,None)
        for key,job in list(v.municipal.items()):
            c=job.truck
            if (isinstance(key,tuple) and not job.claimed and not job.finished and c is not v.road
                    and not c.disabled and not c.parked_motion and c in v.parked_cars and hypot(c.x-x,c.z-z)>600):
                v.parked_cars.remove(c)
                del v.municipal[key]
                self.used.pop(key,None)

    def poll(self,v,x,z,age,ground,walls,stationary,observer):
        if self.closed:return
        high=getattr(getattr(v,'quality',None),'high',False)
        # Keep a relief slot for each trade even while the truck is between rounds.
        capacity=(8 if high else 4)-sum(k not in v.municipal for k in (municipal.REFUSE,municipal.SWEEPER))
        if self.pending and self.pending.done():
            self.queue=deque(self.pending.result())
            self.pending=None
        if not self.pending and age>=self.next:
            self.release_distant(v,x,z)
            self.used={k:t for k,t in self.used.items() if t>age}
            moving=v.time_mode==3 and len(v.commuters)<(12 if high else 6)
            if moving or len(v.municipal)<capacity:
                self.pending=self.reader.submit(self.query,x,z,age,moving,set(self.used))
            self.next=age+2.
        if not self.queue:return
        # Materialize at most one vehicle per frame, outside the immediate view.
        _,key,road,extra=self.queue.popleft()
        who,kind,back,start=key
        if key in self.used:return
        elapsed=max(0.,age-start)
        if kind:
            if len(v.municipal)>=capacity:return
            # Each curb stop belongs to just one live round.
            if municipal.assigned(v,kind,extra):return
            job=municipal.Beat(kind,road,extra)
            job.planned=True
            job.spawn(v,key)
            job.infer(elapsed)
            body=local_drives.pose(road,job.at,ground)
        else:
            if v.time_mode!=3 or len(v.commuters)>=(12 if high else 6):return
            if who in v.commuters or who in v.street.memory.locals:return
            at=elapsed*9.
            if at>=road[1][-1]-8:return
            trip=local_drives.Commute((road,at,road[1][-1]),age,ground,who)
            trip.timetable_key=key
            trip.speed=9.
            body=trip.body
        gap=hypot(x-body.x,z-body.z)
        if ((kind and job.finished) or not 60<gap<(400 if kind else 480) or
                local_drives.obstructed(body,None,walls,stationary+list(v.traffic.bodies.values())+
                                         ([observer] if observer else []))):
            if kind:
                v.parked_cars.remove(job.truck)
                del v.municipal[key]
            return
        if not kind:v.commuters[who]=trip
        self.used[key]=age+DAY
        stationary.append(body)


def advance(v,x,z,age,ground,walls,stationary,observer):
    hood=v.neighborhood
    if not getattr(hood,'scenery_path',None):return
    if hood.schedule is None:hood.schedule=Schedule(hood.scenery_path)
    hood.schedule.poll(v,x,z,age,ground,walls,stationary,observer)
