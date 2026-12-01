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

def board_entries(now=None):
    now=now or datetime.now(pacific())
    yield now.strftime('%a %H:%M')+' · Pacific',None
    for key,name in (('link','Westlake'),('tline','Tacoma Dome'),('sounder','King Street'),('cascades','Olympia–Lacey')):
        for day in range(8):
            trips=day_trips(key,(now.weekday()+day)%7)
            trip=next((t for t,_ in trips if day or t>=seconds(now)),None)
            if trip is not None:
                label=(now+timedelta(days=day)).strftime('%a ')
                yield f'{name} · {key.title()} {label}{clock(trip)}',key
                break
    yield 'Sea-Tac · regional departures :00 / :30, 06–22h','seatac'
    yield 'Pier 66 · summer Saturdays, sail 16:00','pier66'

def board(now=None):
    return (label for label,_ in board_entries(now))

def boarding_point(key):
    from pnw.rail import routes
    from pnw.terrain import location
    if key in ('seatac','pier66'):
        lat,lon,yaw={'seatac':(47.44356,-122.30253,-1.4),'pier66':(47.61176,-122.34890,-1.5)}[key]
        return *location('sound',lat,lon),yaw,0.
    points,_,stations,_=routes()[key]
    i=stations[0][3]
    x,z=points[i]
    u,v=points[i+1]
    yaw=math.atan2(u-x,v-z)
    return x+4.1*math.cos(yaw),z-4.1*math.sin(yaw),yaw,0.

@lru_cache(maxsize=1)
def corridors():
    from pnw.rail import routes
    cells={}
    for key,(points,_,_,_) in routes().items():
        for x,z in points:
            cells.setdefault((math.floor(x/1000),math.floor(z/1000)),set()).add(key)
    return cells

def scheduled_ride_time(stations,stops,elapsed):
    if elapsed>=stops[-1]:return stations[-1][0]
    index=max(0,bisect_right(stops,elapsed)-1)
    fraction=max(0.,elapsed-stops[index])/max(1,stops[index+1]-stops[index])
    return stations[index][0]+fraction*(stations[index+1][0]-stations[index][0])

@lru_cache(maxsize=1)
def platforms():
    from pnw.rail import routes
    cells={}
    for key,(points,_,stations,_) in routes().items():
        for index,(_,_,_,i) in enumerate(stations[:-1]):
            x,z=points[i]
            cells.setdefault((math.floor(x/64),math.floor(z/64)),[]).append((x,z,key,index))
    return cells

def next_train(x,z,now=None):
    now=now or datetime.now(pacific())
    cx,cz=math.floor(x/64),math.floor(z/64)
    nearby=[(math.hypot(u-x,v-z),key,k) for i in range(cx-1,cx+2) for j in range(cz-1,cz+2)
            for u,v,key,k in platforms().get((i,j),()) if math.hypot(u-x,v-z)<32]
    candidates=[]
    for _,key,k in nearby:
        for offset in range(-1,8):
            trips=day_trips(key,(now.weekday()+offset)%7)
            for start,stops in trips:
                departure=start+stops[k]+offset*86400
                if departure>=seconds(now):candidates.append((departure,key,k,stops))
            if any(row[1:3]==(key,k) for row in candidates):break
    return min(candidates,default=None)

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
                ride=scheduled_ride_time(stations,stops,elapsed)
                (u,v,yaw,_,_),_,_=sample(key,ride)
                if math.hypot(x-u,z-v)<850:yield 54,u,ground(u,v)+.18,v,math.degrees(yaw),0,0
    # Illustrative seasonal Alaska sailing, with approach and departure along Elliott Bay.
    px,pz=location('sound',47.61176,-122.34932)
    if now.month in range(5,10) and now.weekday()==5 and 6*3600<=t<=16.5*3600:
        distance=max(0.,(7*3600-t)*1.8,(t-16*3600)*2.1)
        u,v=px-.78*distance,pz+.62*distance
        if math.hypot(x-u,z-v)<2300:yield 53,u,.15,v,129 if t<7*3600 else -51,0,0
