"""Extract a normal week's trips at the modeled stations from two local GTFS feeds."""
import argparse
from collections import defaultdict
import csv
from datetime import date,timedelta
import io
import json
from pathlib import Path
import zipfile

ASSETS=Path(__file__).resolve().parents[1]/'graphics/assets/seattle'
ROUTES={'cascades':'60','sounder':'SNDR_TL','link':'100479','tline':'TLINE'}

def extract(archive,keys,monday):
    lines=json.loads((ASSETS/'rail.json').read_text())
    with zipfile.ZipFile(archive) as feed:
        def rows(table):
            with feed.open(table+'.txt') as src:
                yield from csv.DictReader(io.TextIOWrapper(src,encoding='utf-8-sig'))
        weekdays=('monday','tuesday','wednesday','thursday','friday','saturday','sunday')
        days={r['service_id']:[i for i,d in enumerate(weekdays) if r[d]=='1' and r['start_date']<=(monday+timedelta(days=i)).strftime('%Y%m%d')<=r['end_date']] for r in rows('calendar')}
        stops={r['stop_id']:r['stop_name'] for r in rows('stops')}
        trips={r['trip_id']:(key,days[r['service_id']]) for r in rows('trips') for key in keys if r['route_id']==ROUTES[key] and days.get(r['service_id'])}
        times=defaultdict(list)
        for r in rows('stop_times'):
            if r['trip_id'] in trips:
                times[r['trip_id']].append((int(r['stop_sequence']),stops[r['stop_id']],r['departure_time']))
        output={key:[] for key in keys}
        for tid,seq in times.items():
            key,days_active=trips[tid]
            names=[name for _,name in lines[key]['stops']]
            seq=sorted(seq)
            match=[]
            for _,name,clock in seq:
                if name==names[len(match)]:
                    h,m,s=map(int,clock.split(':'))
                    match.append(h*3600+m*60+s)
                    if len(match)==len(names):break
            if len(match)==len(names):
                output[key].append([sum(1<<d for d in days_active),match])
        if any(not records for records in output.values()):raise ValueError('No departures for modeled stations')
        return output

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sound_transit');p.add_argument('amtrak');p.add_argument('monday',type=date.fromisoformat)
    a=p.parse_args()
    data=extract(a.sound_transit,('sounder','link','tline'),a.monday)
    data.update(extract(a.amtrak,('cascades',),a.monday))
    # Share recurring stopping patterns across departures and days.
    compact={}
    for key,records in data.items():
        patterns=[];entries={}
        for days,times in records:
            pattern=[v-times[0] for v in times]
            if pattern not in patterns:patterns.append(pattern)
            entry=(times[0],patterns.index(pattern))
            entries[entry]=entries.get(entry,0)|days
        compact[key]=[patterns,sorted([start,index,mask] for (start,index),mask in entries.items())]
    (ASSETS/'departures.json').write_text(json.dumps(compact,separators=(',',':'))+'\n')
