"""Office placements represent the desk side of occupations without bespoke gameplay."""
from functools import lru_cache

from pnw import neighbors
from pnw.block_jobs import Round,Stop
from pnw.professions import Labor,catalog,profession

FIELDS={
    '11':'Management','13':'Business and finance','15':'Computing and math',
    '17':'Architecture and engineering','19':'Science','21':'Community services',
    '23':'Legal','25':'Education and libraries','27':'Arts, sports and media',
    '29':'Healthcare','31':'Healthcare support','33':'Protective services',
    '35':'Food service','37':'Building and grounds care','39':'Personal services',
    '41':'Sales','43':'Office and administration','45':'Farming, fishing and forestry',
    '47':'Construction and extraction','49':'Maintenance and repair','51':'Production',
    '53':'Transportation and freight','55':'Military careers',
}
# Desk tasks keyed by O*NET Generalized Work Activity. The more specific
# service routes still take priority at shops with fitted equipment.
TASKS={
    '1.a.1':'Read brief','1.a.2':'Check status','1.b.1':'Match item codes',
    '1.b.2':'Review inspection','1.b.3':'Estimate quantities',
    '2.a.1':'Review samples','2.a.2':'Check figures','2.a.3':'Check standards',
    '2.a.4':'Compare results','2.b.1':'Resolve issue','2.b.2':'Sketch concept',
    '2.b.3':'Check updates','2.b.4':'Set goals','2.b.5':'Book time slots','2.b.6':'Plan tasks',
    '3.a.1':'Check site list','3.a.2':'Verify shipment','3.a.3':'Check machine log',
    '3.a.4':'Review dispatch','3.b.1':'Update database','3.b.2':'Review plans',
    '3.b.4':'Order parts','3.b.5':'Record faults','3.b.6':'File report',
    '4.a.1':'Summarize findings','4.a.2':'Brief team','4.a.3':'Reply to inquiry',
    '4.a.4':'Call partner','4.a.5':'Check requests','4.a.6':'Prepare quote',
    '4.a.7':'Review complaint','4.a.8':'Process request','4.b.1':'Assign work',
    '4.b.2':'Pair teammates','4.b.3':'Plan lesson','4.b.4':'Set priorities',
    '4.b.5':'Review progress','4.b.6':'Draft advice','4.c.1':'Process forms',
    '4.c.2':'Review roster','4.c.3':'Check supplies',
}


@lru_cache(maxsize=1)
def fields():
    groups={key:[] for key in FIELDS}
    for job in catalog().values():groups[job.code[:2]].append(job)
    return {key:sorted(jobs,key=lambda j:j.role) for key,jobs in groups.items() if jobs}


class Placement(Round):
    def __init__(self,v,room,job):
        self.occupation=job.code
        self.title=job.title
        count=v.street.memory.experience.get(job.code,0)
        self.tier=2 if v.career.open_mode else min(2,count//2)
        actions=[TASKS[key.removeprefix('4.A.')] for key in job.activities]
        actions.extend(['Review assignment','Log results'][len(actions):])
        # A placement is simulated attendance. A one-hour shift takes 30
        # active seconds at the workstation, matching the rolling day clock.
        self.activities=tuple(actions)
        self.credit=0.
        self.clock=None
        desk=room.point((1 if count%2 else -1)*.44*room.width,2.9)
        super().__init__(job.role,[Stop(room,'Clock in at desk',desk)],Labor(job.code,60,self.tier).quote(v,(room.x,room.z)),room)

    def label(self):
        return f'Desk · {self.name} · {self.occupation}   +${self.pay}'

    def ready(self,m,v):
        from pnw.opening_hours import open_now
        return super().ready(m,v) and open_now(v,self.employer)

    def work(self,m,v):
        if v.career.mission is not m or not self.ready(m,v):return False
        if self.clock is None:self.clock=v.age
        return True

    def update(self,m,v):
        super().update(m,v)
        if self.clock is None:return
        if not self.ready(m,v):
            self.clock=None
            v.photo_hint='Desk shift paused · clock back in'
            v.hint_until=v.age+3
            return
        self.credit+=max(0.,v.age-self.clock)
        self.clock=v.age
        if self.credit>=30:
            super().work(m,v)
            return
        m.title=f'{self.activities[int(self.credit>=15)]} · {int(self.credit*2)}/60 min'

    def completed(self,v):
        memory=v.street.memory
        count=min(255,memory.experience.get(self.occupation,0)+1)
        memory.experience[self.occupation]=count
        memory.dirty=True
        who=neighbors.staff(v,self.employer)
        if who:neighbors.bond(v,who)
        else:memory.save()
        return 'Pay tier up' if count in (2,4) and not v.career.open_mode else ''


def openings(v,room):
    who=neighbors.staff(v,room)
    code=v.street.memory.professions.get(who)
    local=catalog()[code] if code else profession(neighbors.business(room),room.kind,room.category)
    yield Placement(v,room,local)
    if room.kind!='office':return
    jobs=tuple(catalog().values())
    first=int(neighbors.business(room)[:8],16)+int(v.age//90)*3
    for i in range(3):
        job=jobs[(first+i)%len(jobs)]
        if job!=local:yield Placement(v,room,job)
