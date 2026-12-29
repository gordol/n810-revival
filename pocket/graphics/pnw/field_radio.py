"""Outing-local scanner. All calls come from the simulation."""
from array import array
from functools import lru_cache
import math

from pnw.professions import Labor
from pnw.street_games import FoxHunt,interpolate

ASSIGNMENTS={2:('Lost hiker',Labor('33-2011.00',60)),
             3:('Bigfoot knocks',Labor('19-1023.00',45))}


@lru_cache(maxsize=3)
def burst(channel):
    """Short, windowed receiver chirps or three hollow wood knocks."""
    samples=array('h')
    for i in range(4961 if channel==3 else 3308):
        t=i/11025
        if channel==3:
            u=t%0.15
            wave=math.exp(-55*u)*(math.sin(1160*u)+.45*math.sin(2700*u))
        else:
            wave=math.sin(math.tau*(710+channel*120+600*t)*t)*math.sin(math.pi*t/.3)**4
        samples.append(round(wave*12500))
    return samples.tobytes()


def search_site(position,routes,serial):
    """Use a mapped walk, including paths close to a car parked at the curb."""
    if hasattr(routes,'nearby'):routes=routes.nearby(*position)
    choices=[]
    for _,line,*_ in routes:
        for a,b in zip(line,line[1:]):
            n=min(128,max(1,math.ceil(math.dist(a,b)/65)))
            for i in range(n):
                point=interpolate(a,b,i/n)
                distance=math.dist(position,point)
                if 45<=distance<=220:choices.append(point)
            if 45<=math.dist(position,b)<=220:choices.append(b)
    if choices:
        points=sorted(set(choices))
        return points[serial%len(points)]


class Scanner:
    def __init__(self):
        self.channel=0
        self.completed=0
        self.link=None
        self.captured=False
        self.sample_start=None
        self.next_audio=0.
        self.message=''
        self.strength=0.
        self.last_event=None

    def rows(self,site,view=None):
        if self.link:
            job='Hiker rescue' if self.channel==2 else 'Bigfoot recording'
            return ('Track '+job,'Abandon assignment','Back')
        journal=getattr(getattr(view,'career',None),'journal',None)
        def label(channel,name):
            return 'Verify valley knocks' if channel==3 and journal and journal.follow_up else name
        jobs=tuple(f'{channel:02}  {label(channel,name):23}+${labor.quote(view).pay}' for channel,(name,labor) in ASSIGNMENTS.items()) if site else ('Move closer to a walking path',)
        return ('01  Road and power calls',*jobs,'Switch off','Back')

    def tune(self,channel,position,site=None,view=None):
        if channel in ASSIGNMENTS:self.reward=ASSIGNMENTS[channel][1].quote(view,position).pay
        self.channel=channel
        self.link=FoxHunt(position,site,'dispatch') if channel>=2 else None
        self.captured=False
        self.sample_start=None
        self.next_audio=0.
        self.message=''
        self.last_event=None

    def incidents(self,position,traffic,faults=()):
        # Only report live calls, without retaining references to towed bodies.
        closest=min(((math.dist(position,(b.x,b.z)),key,b) for key,b in traffic.wrecks.items()),
                    key=lambda row:row[0],default=None)
        self.strength=0.
        if not closest or closest[0]>400:
            fault=min(faults,key=lambda f:math.dist(position,f.source),default=None)
            if not fault or math.dist(position,fault.source)>400:
                self.message='No nearby calls'
                self.last_event=None
                return
            x,z=fault.source
            distance=math.dist(position,fault.source)
            key=('power',fault.crew,fault.started)
            name=f'Outage · Crew {fault.crew}'
            if fault.clients and distance<=200 and not fault.circuit.assigned:name+=' · Missions'
        else:
            distance,key,body=closest
            x,z=body.x,body.z
            name='Tow assigned' if key in traffic.tows else 'Wreck'
        angle=math.atan2(x-position[0],z-position[1])
        bearing=round(math.degrees(angle))%360
        self.message=f'{name} · {bearing:03d}° · {distance:.0f} m'
        self.strength=max(.15,1.-distance/450)
        if self.last_event!=(key,name):
            self.last_event=key,name
            return True

    def update(self,position,yaw,age,on_foot,ground,walls):
        """Return a reward only on the transition back to monitoring."""
        distance,angle=self.link.signal(position,yaw)
        blocked=self.link.blocked(position,distance,ground,walls)
        self.strength=(.5+.5*math.cos(angle))**2/(1+distance/120)*(.3 if blocked else 1.)
        if self.captured:
            self.message='Relay blocked · return to base' if blocked else 'Move toward base'
            if on_foot and (distance<=4 or (not blocked and distance<=30)):
                pay=self.reward
                self.completed+=1
                self.tune(1,position)
                return pay
        elif not on_foot:
            self.sample_start=None
            self.message='Exit to investigate' if distance<20 else 'Follow the signal'
        elif self.channel==2 and distance<5 and not blocked:
            self.captured=True
        elif self.channel==3 and distance<12 and abs(angle)<.48 and not blocked:
            if self.sample_start is None:self.sample_start=age
            elapsed=age-self.sample_start
            self.message=f'Recording · hold {max(0.,3-elapsed):.1f}s'
            if elapsed>=3:self.captured=True
        else:
            self.sample_start=None
            self.message='Terrain shadow' if blocked else 'Face the knocks' if self.channel==3 else 'Locate the hiker'
        if self.captured and self.link.start!=self.link.beacon:
            # Switch transmitters. Clear the old obstruction cache too.
            self.link=FoxHunt(self.link.start,self.link.start,'base')
            distance,_=self.link.signal(position,yaw)
            self.message='Hiker safe · relay to base' if self.channel==2 else 'Audio saved · relay to base'
        if self.captured or distance>=12:
            self.message+=f' · {distance:.0f} m {self.link.hint(position,yaw).cue}'
        return 0

    def draw(self,ink,width,top):
        w=min(48,width-18)
        if w<14:return
        ink.fill((1,top,w,2.8),0x0C1C22EA)
        ink.label(1.5,top+.3,f'CH {self.channel:02d}',0xF8CC75)
        ink.label(1.5,top+1.5,self.message[:w-1],0xEFF6E6)
        for i in range(10):
            ink.fill((8+i,top+.5,.76,.54),0x73EAC4FF if i<round(self.strength*10) else 0x355550FF)
