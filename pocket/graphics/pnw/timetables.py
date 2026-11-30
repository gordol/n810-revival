"""Offline Pacific-time departures. Rail follows GTFS, air and cruise use game schedules."""
from bisect import bisect_right
from datetime import datetime,timedelta
from functools import lru_cache
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

@lru_cache(maxsize=1)
def pacific():
    try:return ZoneInfo('America/Los_Angeles')
    except ZoneInfoNotFoundError:return None

@lru_cache(maxsize=1)
def schedules():
    return json.loads((Path(__file__).resolve().parents[1]/'assets/seattle/departures.json').read_text())

@lru_cache(maxsize=32)
def day_trips(key,weekday):
    patterns,rows=schedules()[key]
    return [(t,patterns[index]) for t,index,mask in rows if mask&(1<<weekday)]

def seconds(now):
    return now.hour*3600+now.minute*60+now.second+now.microsecond/1e6

def clock(t):
    m=round(t/60)%1440
    return f'{m//60:02}:{m%60:02}'

def board(now=None):
    now=now or datetime.now(pacific())
    yield now.strftime('%a %H:%M')+' · Pacific'
    for key,name in (('link','Westlake'),('tline','Tacoma Dome'),('sounder','King Street'),('cascades','Olympia–Lacey')):
        for day in range(8):
            trips=day_trips(key,(now.weekday()+day)%7)
            trip=next((t for t,_ in trips if day or t>=seconds(now)),None)
            if trip is not None:
                label=(now+timedelta(days=day)).strftime('%a ')
                yield f'{name} · {key.title()} {label}{clock(trip)}'
                break
    yield 'Sea-Tac · regional departures :00 / :30, 06–22h'
    yield 'Pier 66 · summer Saturdays, sail 16:00'

@lru_cache(maxsize=1)
def corridors():
    from pnw.rail import routes
    cells={}
    for key,(points,_,_,_) in routes().items():
        for x,z in points:
            cells.setdefault((math.floor(x/1000),math.floor(z/1000)),set()).add(key)
    return cells

def actors(x,z,ground,now=None):
    from pnw.terrain import location
    from pnw.rail import routes,sample
    now=now or datetime.now(pacific())
    cx,cz=math.floor(x/1000),math.floor(z/1000)
    near=set()
    for i in range(cx-1,cx+2):
        for j in range(cz-1,cz+2):near.update(corridors().get((i,j),()))
    t=seconds(now)
    for key in near:
        stations=routes()[key][2]
        for offset in (0,-1):
            for start,stops in day_trips(key,(now.weekday()+offset)%7):
                elapsed=t-start-offset*86400
                if not 0<=elapsed<stops[-1]:continue
                index=bisect_right(stops,elapsed)-1
                f=(elapsed-stops[index])/max(1,stops[index+1]-stops[index])
                ride=stations[index][0]+f*(stations[index+1][0]-stations[index][0])
                (u,v,yaw,_,_),_,_=sample(key,ride)
                if math.hypot(x-u,z-v)<850:yield 54,u,ground(u,v)+.18,v,math.degrees(yaw),0,0
    # Illustrative seasonal Alaska sailing, with approach and departure along Elliott Bay.
    px,pz=location('sound',47.61176,-122.34932)
    if now.month in range(5,10) and now.weekday()==5 and 6*3600<=t<=16.5*3600:
        distance=max(0.,(7*3600-t)*1.8,(t-16*3600)*2.1)
        u,v=px-.78*distance,pz+.62*distance
        if math.hypot(x-u,z-v)<2300:yield 53,u,.15,v,129 if t<7*3600 else -51,0,0
    # Half-hour passenger departures on the central Sea-Tac runway.
    px,pz=location('sound',47.4618,-122.3100)
    phase=t%1800
    if 6<=now.hour<22 and phase<220 and math.hypot(x-px,z-pz)<11000:
        distance=max(0.,phase-30)**1.7*.70
        u,v=px+.28*distance,pz-.96*distance
        if math.hypot(x-u,z-v)<7000:
            yield 28,u,ground(px,pz)+2.8+max(0.,distance-1250)*.11,v,164,0,2
