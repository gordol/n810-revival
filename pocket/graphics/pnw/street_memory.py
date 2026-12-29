"""Local pedestrian knowledge. No audio, inference or renderer dependencies."""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import tempfile


@dataclass(frozen=True)
class Report:
    kind: str
    position: tuple
    observed: float
    firsthand: bool=True


@dataclass(frozen=True)
class Reply:
    cue: str                 # Also the bundled audio fallback.
    text: str=''
    report: Report | None=None


def identity(key,way,origin):
    # A render seed has only 15 bits. Pair it with a stable route origin
    # or shop door, independent of where the person is on a return trip.
    if isinstance(way,int):site=way
    elif way is not None:
        site='shop'
        origin=way.x,way.z
    else:site='walker'
    data=(key,site,round(origin[0]),round(origin[1]))
    return hashlib.blake2s(repr(data).encode(),digest_size=12).hexdigest()


def nearby(a,b,radius,walls):
    x,y,z=a
    dx,dy,dz=b[0]-x,b[1]-y,b[2]-z
    if abs(dy)>2 or dx*dx+dz*dz>radius*radius:return False
    steps=max(1,math.ceil(math.hypot(dx,dz)/.4))
    return not any(w.contact(x+dx*i/steps,z+dz*i/steps,y+1.2+dy*i/steps,.22)
                   for w in walls if w for i in range(1,steps))


def remember(table,key,value):
    table[key]=value
    table.move_to_end(key)
    if len(table)>256:table.popitem(last=False)


FAVORS={
    'Moving day':"Every box is unpacked now. Thanks again!",
    'Home inspection':"Thanks for checking the house. That was a relief!",
    'Restore power':"You came by with the line crew! Thanks for checking on us.",
}


class StreetMemory:
    """Acquaintances survive visits. Short-lived news stays in simulation time."""
    def __init__(self,path=None):
        self.path=path
        self.locals=OrderedDict()
        self.professions=OrderedDict()
        self.people=OrderedDict()
        self.shops=OrderedDict()
        self.shifts=OrderedDict()
        self.letters=OrderedDict()
        self.parcels=OrderedDict()
        self.experience={}
        self.dirty=False
        self.finds=OrderedDict()
        self.favors=OrderedDict()
        self.forget_news()
        if path:
            try:
                rows=json.loads(path.read_bytes())
                if isinstance(rows,dict) and isinstance(rows.get('people'),dict) and isinstance(rows.get('shops'),dict):
                    locals_=rows.get('locals')
                    if isinstance(locals_,dict):
                        for key,row in locals_.items():
                            if (len(key)==24 and isinstance(row,list) and len(row)==4
                                    and isinstance(row[0],str) and len(row[0]) in (0,24)
                                    and isinstance(row[1],str) and len(row[1])<=48
                                    and type(row[2]) is int and 0<=row[2]<=255
                                    and isinstance(row[3],str) and len(row[3])<=48):
                                remember(self.locals,key,tuple(row))
                    codes=rows.get('professions')
                    from pnw.professions import catalog
                    if isinstance(codes,dict):
                        for who,code in codes.items():
                            if who in self.locals and isinstance(code,str) and code in catalog():
                                remember(self.professions,who,code)
                    experience=rows.get('experience')
                    if isinstance(experience,dict):
                        self.experience={code:n for code,n in experience.items()
                                         if code in catalog() and type(n) is int and 0<n<=255}
                    favors=rows.get('favors')
                    if isinstance(favors,dict):
                        for key,job in favors.items():
                            if len(key)==24 and isinstance(job,str) and job in FAVORS:
                                remember(self.favors,key,job)
                    letters=rows.get('letters')
                    if isinstance(letters,dict):
                        for key,row in letters.items():
                            if (isinstance(row,list) and len(row)==2 and type(row[1]) is int and 0<=row[1]<=4
                                    and all(isinstance(k,str) and len(k)==24 and all(c in '0123456789abcdef' for c in k)
                                            for k in (key,row[0]))):
                                remember(self.letters,key,row)
                    parcels=rows.get('parcels')
                    if isinstance(parcels,dict):
                        for key,row in parcels.items():
                            if (isinstance(row,list) and len(row)==2 and type(row[1]) is bool
                                    and all(isinstance(k,str) and len(k)==24 and all(c in '0123456789abcdef' for c in k)
                                            for k in (key,row[0]))):
                                remember(self.parcels,key,row)
                    shifts=rows.get('shifts')
                    if isinstance(shifts,dict):
                        for key,count in shifts.items():
                            if len(key)==24 and type(count) is int and 0<count<=255:
                                remember(self.shifts,key,count)
                    finds=rows.get('finds')
                    if isinstance(finds,dict):
                        for key,count in finds.items():
                            if len(key)==24 and type(count) is int and 0<count<=255:
                                remember(self.finds,key,count)
                    for key,row in rows['shops'].items():
                        if (len(key)==24 and isinstance(row,list) and len(row)==2 and
                                type(row[0]) is int and 0<row[0]<=255 and
                                isinstance(row[1],str) and len(row[1]) in (0,24)):
                            remember(self.shops,key,tuple(row))
                    for key,row in rows['people'].items():
                        if (len(key)==24 and isinstance(row,list) and len(row)==3
                                and type(row[0]) is int and 0<row[0]<=255
                                and type(row[1]) is int and isinstance(row[2],str)):
                            remember(self.people,key,tuple(row))
            except (OSError,ValueError):
                pass

    def save(self):
        if not self.dirty or not self.path:return
        try:
            with tempfile.TemporaryDirectory(dir=self.path.parent) as tmp:
                path=Path(tmp)/'people.json'
                path.write_text(json.dumps(dict(locals=self.locals,people=self.people,shops=self.shops,
                                                professions=self.professions,shifts=self.shifts,experience=self.experience,
                                                finds=self.finds,favors=self.favors,letters=self.letters,parcels=self.parcels)))
                path.replace(self.path)
            self.dirty=False
        except OSError:
            pass  # A read-only profile still has in-session memory.

    def forget_news(self):
        self.news=OrderedDict()
        self.next_observation=0.

    def observe(self,age,people,events,walls):
        """people maps stable identities to (x, elevation, z, heading degrees)."""
        if age<self.next_observation:return
        self.next_observation=age+1.
        for kind,position in events:
            for who,(x,y,z,heading) in people.items():
                yaw=math.radians(heading)
                if (position[0]-x)*math.sin(yaw)+(position[2]-z)*math.cos(yaw)<0:continue
                if nearby((x,y,z),position,18,walls):
                    remember(self.news,who,Report(kind,position,age))

    def local(self,who,position,age):
        report=self.news.get(who)
        if (report and 0<=age-report.observed<180 and
                math.dist(position[:3],report.position)<120):
            return report

    def overhear(self,report,source,people,walls,age):
        # Only a completed firsthand account can spread. Retelling never
        # resets the time of the sighting or promotes hearsay to eyewitness.
        if not report.firsthand or not 0<=age-report.observed<180:return
        for who,pos in people.items():
            if nearby(source,pos,7,walls):
                old=self.local(who,pos,age)
                if not old or (not old.firsthand and old.observed<report.observed):
                    remember(self.news,who,Report(report.kind,report.position,report.observed,False))

    def found(self,host):
        remember(self.finds,host,min(255,self.finds.get(host,0)+1))
        self.dirty=True

    def met(self,who,weather,purpose):
        count=self.people.get(who,(0,))[0]
        remember(self.people,who,(min(255,count+1),weather,purpose))
        self.dirty=True

    def deliveries(self,room):
        return self.shops.get(identity(0,room,None),(0,''))[0]

    def delivered(self,room,witness):
        key=identity(0,room,None)
        count,previous=self.shops.get(key,(0,''))
        remember(self.shops,key,(min(255,count+1),witness or previous))
        self.dirty=True

    def helped(self,who,job):
        remember(self.favors,who,job)
        self.dirty=True

    def greet(self,who,way=None):
        if who in self.locals and self.locals[who][3] and self.people.get(who,(0,))[0]%3==0:
            dish=self.locals[who][3]
            return Reply('back',f'I’m still thinking about that {dish.lower()} we shared.')
        if who in self.favors and self.people.get(who,(0,))[0]%2==0:
            return Reply('back',FAVORS[self.favors[who]])
        if who in self.finds:
            count=self.people.get(who,(0,))[0]
            if count%2:return Reply('back',"Hey, it's the fox hunter! Ready for another round?")
        if hasattr(way,'x'):
            _,witness=self.shops.get(identity(0,way,None),(0,''))
            if who==witness:return Reply('hello2','Hey, I saw you drop that off!')
        past=self.people.get(who)
        if not past:return Reply('hello')
        return Reply('hello2','Hey, you again!' if past[0]<2 else 'We keep running into each other!')

    def weather(self,prior,current,cue):
        if prior:
            wet=(2,5)
            if prior[1] in wet and current==0:return Reply(cue,'It finally cleared up!')
            if prior[1]==0 and current in wet:return Reply(cue,'Well, it was dry last time!')
        return Reply(cue)

    def plans(self,who,position,age,purpose,prior):
        report=self.local(who,position,age)
        if report:
            if report.kind=='tow':
                text='I saw a tow truck nearby.' if report.firsthand else 'I heard a tow truck came by.'
            else:
                text='I saw a wreck nearby.' if report.firsthand else 'Someone mentioned a wreck nearby.'
            return Reply(report.kind,text,report)
        if prior and prior[2]=='work' and purpose=='home':
            return Reply(purpose,'Just finished my shift.')
        if prior and prior[2]=='home' and purpose=='work':
            return Reply(purpose,'Heading back to work.')
        return Reply(purpose)
