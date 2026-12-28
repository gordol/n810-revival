"""Build one neighborhood edition on demand from the current simulation."""
import math
import time

from pnw import block_power,world_edits
from pnw.weather import WEATHER,SEASONS,forecast

RADIUS=500


def briefs(view,ads):
    here=view.camera[:2]
    memory=view.street.memory
    def distance(point):return math.dist(point,here)

    for event in sorted(block_power.active(view),key=lambda f:distance(f.source)):
        if distance(event.source)>RADIUS:break
        left=math.ceil(event.remaining(view.age))
        title='Block without power'
        if event.cause=='storm':title='Storm · '+title
        if event.backup(view.age):title+=' · Generator on'
        elif event.circuit.exchanges:title+=' · Network offline'
        if event.ai:title+=' · Local AI offline'
        prefix=f'Crew {event.crew} · '
        if any(getattr(j,'event',None) is event for j in ads):
            yield title,prefix+f'Help wanted · Restore power · {left}s left'
        else:yield title,prefix+f'{round(distance(event.source))} m away · Service due back in {left}s'

    if getattr(view,'restored',None):
        x,z,when=view.restored
        if 0<=view.age-when<120 and distance((x,z))<=RADIUS and not block_power.dark(view,x,z):
            yield 'Power restored',f'Crews cleared the outage · {round(distance((x,z)))} m away'

    # One sighting can reach several residents. Only print the most recent
    # direct account of each kind, without claiming the road is still blocked.
    for kind,headline in (('wreck','Witness reports a collision'),('tow','Tow truck spotted')):
        report=max((r for r in memory.news.values() if r.kind==kind and r.firsthand
                    and 0<=view.age-r.observed<180 and distance(r.position[::2])<=RADIUS),
                   key=lambda r:r.observed,default=None)
        if report:
            age=int(view.age-report.observed)
            yield headline,f'{round(distance(report.position[::2]))} m away · Seen {age}s ago'

    project=view.career.project
    if project and distance(project.client[1:])<=RADIUS:
        yield project.scope+' at '+project.client[0],project.company+' · '+project.action

    farm=min((o for o in view.career.edits if o.kind=='lot' and o.key&world_edits.FARM
              and o.distance(*here)<=RADIUS),key=lambda o:o.distance(*here),default=None)
    if farm:
        ready=(farm.key&world_edits.CROP_MASK)>>8
        left=ready-int(time.time())
        if not ready:yield 'Planting time at home','Pick up seed and feed at Outdoor supplies'
        elif left>0:yield 'Greenhouse report',f'Tomatoes, eggs and milk ready in {left}s'
        else:yield 'Harvest ready at home','Collect tomatoes, eggs and milk at home'

    if getattr(view.career,'frontages',None):
        from pnw import yard_state
        picker=next((job for job in ads if job.name=='Produce picker'),None)
        if picker:
            yield 'Ripe tomatoes · '+picker.home.label,f'Produce picker · ${picker.pay} · See Help wanted'
        else:
            crops=[(yard_state.get(view,e).planted,e.label) for e in getattr(view.neighborhood,'entries',())
                   if e.bed and distance(e.bed)<=RADIUS]
            now=int(time.time())
            growing=[(start+world_edits.CROP_TIME-now,label) for start,label in crops
                     if start and start+world_edits.CROP_TIME>now]
            if growing:
                seconds,label=min(growing)
                yield 'Growing · '+label,f'Tomatoes ready in {seconds//60}:{seconds%60:02d}'

    # Use the frozen shift offers for this issue so pay and availability
    # match what the reader will find under Help wanted.
    jobs=[job for job in ads if job.name!="AI blackout" and job.employer and job.pay and distance(job.stops[0].point)<=RADIUS]
    depot=next((j for j in jobs if j.name=='Parcel sorter'),None)
    if depot:
        yield 'Parcel sorters needed at '+depot.employer.name,f'${depot.pay} for the shift · See Help wanted'
    if jobs:
        job=max(jobs,key=lambda j:j.pay)
        if job!=depot:
            yield job.employer.name+' is hiring',f'{job.name} · ${job.pay} for the shift'
    places=sorted((d for d in getattr(view.neighborhood,'doors',()) if distance((d.x,d.z))<=RADIUS),
                  key=lambda d:distance((d.x,d.z)))
    for room in places:
        if getattr(room,'form','')!='hospital':continue
        from pnw.emergency_room import patients
        count=len(patients(view,room))
        if count:
            yield 'Emergency admissions · '+room.name,f'{count} in care · Visits at triage'
        stocked=view.foot_contacts.stocked.get((room.x,room.z),0)>view.age
        if stocked:
            yield 'Supplies delivered · '+room.name,'Both treatment bays restocked'
        if count or stocked:break
    for room in places:
        count=memory.deliveries(room)
        if count:
            yield 'Deliveries at '+room.name,f'{count} local delivery complete' if count==1 else f'{count} local deliveries complete'
            break
    if not ads:yield 'Help wanted','No local shifts listed this edition'


def draw(ink,width,height,view,items,rows,selected):
    w=min(width-2,58)
    left=(width-w)/2
    x=left+2
    dark,red=0x172D31,0x913C28
    count=min(len(items),max(0,int((height-13)/3)))
    bottom=7+count*3
    ink.fill((left,1,w,bottom+4.6),0xF6EED9FF)
    ink.label(x,1.6,'THE NEIGHBORHOOD POST'[:w-4],dark)
    if w>=35:
        season=SEASONS[view.season].upper()
        ink.label(left+w-2-len(season),1.6,season,red)
    ink.fill((x,3,w-4,.13),0x172D31FF)
    ink.label(x,3.6,('WEATHER   '+WEATHER[view.weather]+' now')[:w-4],red)
    ink.label(x,4.9,forecast(view)[:w-4],dark)
    for i,(headline,detail) in enumerate(items[:count]):
        y=6.5+3*i
        ink.fill((x,y-.3,w-4,.055),0x948C79FF)
        ink.label(x,y,headline[:w-4],dark)
        ink.label(x,y+1.25,detail[:w-4],red)
    for i,label in enumerate(rows[1:]):
        box=(left+1,bottom+i*2,w-2,1.94)
        if i+1==(selected or 1):ink.fill(box,0xE5CC96FF)
        ink.label(x,box[1]+.45,label[:w-4],dark)
        yield box
