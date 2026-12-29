"""Fitted counter jobs. Players and staff use the same tools and station order."""
from math import atan2, degrees
from typing import NamedTuple

from pnw.block_jobs import Stop
from pnw.opening_hours import open_now
from pnw.professions import Labor
from pnw.trades import TimedRound


class Ticket(NamedTuple):
    role:str
    labor:Labor
    model:int
    steps:tuple


# Offsets run along the counter. Native models 33–37 represent the items being handled.
TICKETS={
    'library':Ticket('Library assistant',Labor('43-4121.00',30),33,
                     ((0,'Check in returns'),(-1,'Sort by call number'),(1,'Shelve books'),(0,'Set aside holds'))),
    'bank':Ticket('Bank teller',Labor('43-3071.00',30),34,
                  ((0,'Receive deposit'),(-1,'Count notes'),(1,'Post deposit'),(0,'Issue receipt'))),
    'cinema':Ticket('Cinema usher',Labor('39-3031.00',30),35,
                    ((0,'Check ticket roll'),(1,'Scan admissions'),(-1,'Count stubs'),(0,'Report attendance'))),
    'dmv':Ticket('License clerk',Labor('43-4031.00',45),36,
                 ((0,'Receive application'),(-1,'Check registration'),(0,'Print tabs'),(1,'Issue renewal'))),
    'gallery':Ticket('Gallery registrar',Labor('25-4011.00',45),36,
                     ((0,'Receive artwork'),(1,'Check provenance'),(-1,'Assign inventory number'),(0,'File loan record'))),
    'museum':Ticket('Museum technician',Labor('25-4013.00',60),36,
                    ((0,'Collect condition sheet'),(-1,'Check display lighting'),(1,'Inspect frame'),(0,'Record condition'))),
    'post_office':Ticket('Postal clerk',Labor('43-5051.00',30),37,
                         ((0,'Accept mail'),(1,'Weigh envelope'),(-1,'Apply postage'),(0,'Sort outgoing mail'))),
}


def ticket(room):
    if room.width>=2.1 and not room.form:return TICKETS.get(room.kind)


def offset(room,side):
    # Leave space for bank terminals and use the actual postal scale and tape.
    if room.kind=='post_office' and side>=0:return .8 if side else -.56
    if room.kind=='bank':return side*(room.width-.92)
    if room.kind in ('library','post_office'):return side*(room.width-.67)
    return side*room.width*.58


def station(room,side):
    return room.point(offset(room,side),2.97)


def item(room,ground,index):
    job=ticket(room)
    side=job.steps[index][0]
    a,b=room.point(offset(room,side),3.74)
    level=1.30 if room.kind=='post_office' and side>0 else 1.06
    return 73,a,room.floor(ground,a,b)+level,b,degrees(atan2(room.nx,room.nz)),job.model,index


class CounterShift(TimedRound):
    def __init__(self,room):
        job=ticket(room)
        self.occupation=job.labor.code
        stops=[Stop(room,action,station(room,side),station=side)
               for side,action in job.steps]
        super().__init__(job.role,stops,job.labor,room)

    def available(self,v):
        return open_now(v,self.employer)

    def at_site(self,m,v):
        return self.available(v) and super().at_site(m,v)

    def update(self,m,v):
        super().update(m,v)
        if not self.available(v):m.title='Closed · return during opening hours'

    def props(self,stage,x,z,ground,room):
        if room==self.employer:
            yield item(room,ground,stage)

    def completed(self,v):
        from pnw import neighbors
        neighbors.log_shift(v,self.employer)
        return 'Shift logged'
