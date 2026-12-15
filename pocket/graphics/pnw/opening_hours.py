"""Bounded subset of OSM opening_hours. Unknown rules leave gameplay unchanged."""
from functools import lru_cache
import re
import zlib

DAYS=('Mo','Tu','We','Th','Fr','Sa','Su')


@lru_cache(maxsize=1024)
def week(text):
    if not text:return None
    if text=='24/7':return (((0,24),),)*7
    shifts=[[] for _ in DAYS]
    for rule in text.split(';'):
        match=re.fullmatch(r'(?:([A-Za-z,-]+)\s+)?(off|closed|[0-9: ,\-]+)',rule.strip())
        if not match:return None
        days,periods=match.groups()
        assigned=set()
        for span in (days or 'Mo-Su').split(','):
            a,_,b=span.partition('-')
            if a not in DAYS or (b or a) not in DAYS:return None
            start=DAYS.index(a)
            assigned.update((start+i)%7 for i in range((DAYS.index(b or a)-start)%7+1))
        if periods in ('off','closed'):
            for day in assigned:shifts[day].clear()
            continue
        for period in periods.split(','):
            times=re.fullmatch(r'(\d\d?):([0-5]\d)-(\d\d?):([0-5]\d)',period.strip())
            if not times:return None
            a,b,c,d=map(int,times.groups())
            start,end=a+b/60,c+d/60
            if start>=24 or end>24:return None
            if end<=start:end+=24
            for day in assigned:shifts[day].append((start,end))
    return tuple(tuple(sorted(rows)) for rows in shifts)


def windows(v,room):
    days=week(getattr(room,'hours',''))
    if days is None:return None
    day=int((12+v.age/30)//24)%7 if getattr(v,'time_mode',0)==3 else 0
    return day_windows(days,day)


@lru_cache(maxsize=1024)
def day_windows(days,day):
    return tuple((a+delta*24,b+delta*24) for delta in (-1,0,1)
                 for a,b in days[(day+delta)%7])


def open_now(v,room):
    if getattr(room,"form","")=="hospital":return True
    spans=windows(v,room)
    if spans is None:return True
    from pnw.neighbors import hour
    return any(a<=hour(v)<b for a,b in spans)


def interruption(view,room):
    if not open_now(view,room):return 'Closed · '+room.hours
    if getattr(room,'kind','') in ('cafe','restaurant','laundry','bakery'):
        from pnw.block_power import low_pressure
        if low_pressure(view,room.x,room.z):return 'Water service interrupted'
    return ''


def shifts(v,who,room):
    length=8+int(who[0],16)%3
    spans=windows(v,room)
    if spans is None:return ((8,8+length),)
    # Stagger longer trading days by business and resident, stable across loads.
    fraction=(zlib.crc32((who+(room.brand or room.name)).encode())%5)/4
    return tuple((a+max(0,b-a-length)*fraction,b-max(0,b-a-length)*(1-fraction))
                 for a,b in spans)
