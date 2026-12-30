"""Optional outings. Save milestones, never a second copy of the world."""
from functools import lru_cache
import math

from pnw.backcountry import Charter,follow,paradise
from pnw.river_camp import CAMP,LEGEND
from pnw.river_walk import BUSHES,FOX

KNOCKS,OUT,SUMMIT,DESERT,CANOPY,WATCH=1,2,3,4,5,6
TITLES=('','Three knocks','Walk out','Sea to summit','Sound to desert','Forest field notes','Night watch')
ENDINGS=('','Recording filed','Location protected','Walked out','Evacuated','Columbia Crest','Columbia River','Knocks confirmed','Two forests surveyed',
         'Fox patrol','Otter patrol','Double patrol')
RIDGE=(-130.,305.)
LISTEN=(-11.,20.)

CROSSINGS={
    SUMMIT:(('Tacoma · Ruston waterfront',47.289,-122.505,700),),
    DESERT:(('Seattle · ferry terminal',47.602,-122.339,650),
            ('Snoqualmie Pass',47.423,-121.414,1300),
            ('Vantage · Columbia River',46.9463,-119.98751,1600))}


@lru_cache(maxsize=4)
def waypoint(name,lat,lon,radius):
    from pnw.terrain import location
    return name,location('sound',lat,lon),radius


def heading(camera,point):
    x,z,yaw=camera[:3]
    return math.remainder(math.atan2(point[0]-x,point[1]-z)-yaw,math.tau)


class Journal:
    def __init__(self,record=None):
        if record is None:record=[0,0,0,100,0]
        from pnw.night_watch import Watch
        self.watch=None
        if isinstance(record,list) and len(record)==6 and record[0]==WATCH and isinstance(record[5],dict):
            try:self.watch=Watch(**record[5])
            except TypeError as error:raise ValueError('Invalid watch inventory') from error
            record=record[:5]
        if not isinstance(record,list) or len(record)!=5 or any(type(i)!=int for i in record):
            raise ValueError('Invalid expedition record')
        self.trip,self.stage,self.ends,self.reserve,self.food=record
        if not (0<=self.trip<len(TITLES) and 0<=self.stage<=(0,4,3,2,2,3,4)[self.trip]
                and 0<=self.ends<(1<<len(ENDINGS)) and 0<=self.reserve<=100 and 0<=self.food<=2):
            raise ValueError('Invalid expedition stage')
        if self.trip==WATCH and (not self.watch or self.stage==4 and not self.watch.photos):
            raise ValueError('Incomplete watch record')
        self.listen=self.next_knock=0.

    def resume(self,v):
        if self.watch:self.watch.resume(v)
        # Both valley trips require the player to have built camp before
        # stage one. Restore that shelter along with the return objective.
        if self.trip in (KNOCKS,OUT) and self.stage:
            v.supplies=7
            v.camp_built=v.tent=True

    @property
    def sighting(self):
        return self.trip==KNOCKS and self.stage==3

    @property
    def follow_up(self):
        return bool(self.ends&2 and not self.ends&128)

    def confirm(self):
        # Scanner 03 already requires recording on a mapped trail and relaying
        # to base. It can corroborate a filed report once, even on another day.
        if self.follow_up:
            self.ends|=128
            return True
        return False

    def record(self):
        record=[self.trip,self.stage,self.ends,round(self.reserve),self.food]
        if self.watch:
            from dataclasses import asdict
            record.append(asdict(self.watch))
        return record

    def progress(self,v,note,ending=0,*,stage=None):
        if ending:
            self.watch=None
            self.ends|=1<<ending
            self.trip=self.stage=0
        else:self.stage=self.stage+1 if stage is None else stage
        self.listen=0.
        v.photo_hint=note
        v.hint_until=v.age+6
        v.career.save(v)

    def survey_site(self,v):
        # Each forest contributes one bit, so either expedition order works.
        if not v.perch:return 0
        return 1 if not v.regional else 2 if v.outing=='hoh' else 0

    def survey_hint(self,v):
        if self.stage==3:return 'Field radio · Expeditions · File field notes'
        site=self.survey_site(v)
        if not site or self.stage&site:
            if self.stage==1:return 'Explore · On foot · Hoh Rain Forest walk'
            if self.stage==2:return 'Explore · Return to Ohanapecosh'
            return 'Visit Ohanapecosh or the Hoh Rain Forest'
        if math.dist(v.camera[:2],v.perch)>9:
            return 'Field radio · Investigate the eight-arm rumour'
        if self.listen:return f'Tree octopus · hold steady {max(.1,2-self.listen):.1f}s'
        return 'Binoculars · look up at the low branch'

    def focus(self,v):
        if self.trip==KNOCKS:
            return (('Build shelter at camp',CAMP),('Broken branches',BUSHES[1]),
                    ('Fox clearing',FOX),('Listening spot',LISTEN),
                    ('Field radio · choose a report',CAMP))[self.stage]
        if self.trip==OUT:
            return (('Build shelter at camp',CAMP),('Gather berries',BUSHES[2]),
                    ('Reach the ridge',RIDGE),('Return to camp',CAMP))[self.stage]
        if self.trip in CROSSINGS:
            places=CROSSINGS[self.trip]
            if self.stage<len(places):
                name,point,_=waypoint(*places[self.stage])
                return name,point if v.on_city_foot() or v.road else None
            if v.outing:
                trail,peak=paradise()
                if self.stage==1:return 'Paradise trailhead',trail[0]
                if not v.climb and math.dist(v.camera[:2],trail[-1])>4:
                    return 'Follow summit trail',v.destination or trail[-1]
                return 'Climb final pitch · raise flag',peak
            if self.stage==1:return 'Paradise meadows',v.meadow_site if v.regional and not v.outing else None
            return 'Climb summit ice · raise the flag',None

    def hint(self,v):
        if self.watch:return self.watch.hint(v,self.stage)
        if self.trip==CANOPY:return self.survey_hint(v)
        if self.trip in (KNOCKS,OUT) and not self.stage and not v.regional:
            if v.supplies!=7:return 'Field radio · gather camp supplies'
            if v.camp_built and not v.tent:return 'Camp & sky · pitch tent'
        if self.trip==KNOCKS and self.stage==4 and not v.regional and math.dist(v.camera[:2],CAMP)>=4:
            return 'Return to base camp · use field radio'
        name,point=self.focus(v)
        if self.trip in (KNOCKS,OUT) and v.regional:return 'Explore · Return to Ohanapecosh'
        if not point:return name
        gap=math.dist(v.camera[:2],point)
        if self.trip==KNOCKS and self.stage==3 and gap<5:
            if self.listen:return f'Recording knocks · hold {max(0.,3-self.listen):.1f}s'
            name,point='Face the figure',LEGEND
            gap=math.dist(v.camera[:2],point)
        if self.trip==OUT and self.stage:
            name+=f' · {self.reserve:.0f}%'
        if gap<3:return name
        cue=('ahead','right','behind','left')[round(heading(v.camera,point)/(math.pi/2))%4]
        length=f'{gap/1000:.1f} km' if gap>=1000 else f'{gap:.0f} m'
        return f'{name} · {length} {cue}'

    def tick(self,v,step,elapsed):
        if not self.trip:return
        if self.watch:return self.watch.tick(v,self,step,elapsed)
        if self.trip==CANOPY:
            from pnw.river_camp import TREE_OCTOPUS
            site=self.survey_site(v)
            if (not site or self.stage&site or step>.03 or not v.binoculars
                    or v.focus_key!=TREE_OCTOPUS or math.dist(v.camera[:2],v.perch)>9):
                self.listen=0.
                return
            self.listen+=min(.25,max(0.,elapsed))
            if self.listen>=2-1e-6:
                place='Ohanapecosh' if site==1 else 'Hoh'
                self.progress(v,place+' · observation saved',stage=self.stage|site)
            return
        here=v.camera[:2]
        if self.trip in CROSSINGS:
            stops=CROSSINGS[self.trip]
            if self.stage<len(stops):
                if not (v.road or v.on_city_foot() or v.outing=='helicopter') or v.riding:return
                name,point,radius=waypoint(*stops[self.stage])
                if math.dist(here,point)>radius:return
                if self.trip==DESERT and self.stage==2:
                    if v.glider:return
                    self.progress(v,'Sound to desert · Columbia River reached',6)
                else:self.progress(v,name+' · checked in')
            elif v.regional:
                if self.stage==1 and v.on_city_foot() and math.dist(here,paradise()[0][0])<10:
                    self.progress(v,'Paradise · field radio → Follow summit trail')
                elif self.stage==1 and not v.outing and v.meadow_site and math.dist(here,v.meadow_site)<120:
                    self.progress(v,'Paradise · next, Climb summit ice')
                elif self.stage==2 and v.climb and v.climb.raised:
                    self.progress(v,'Sea to summit · flag raised on Rainier',5)
            return
        if v.regional or v.radio_ride:
            self.listen=0.
            return
        gap=math.dist(here,self.focus(v)[1])
        if self.stage==0:
            if gap<5 and v.camp_built and v.tent:
                self.progress(v,'A branch snaps up the berry trail' if self.trip==KNOCKS else
                              'Shelter built · collect food for the climb')
        elif self.trip==KNOCKS:
            if self.stage==1 and gap<3:self.progress(v,'A strip of dark fur. Two knocks uphill.')
            elif self.stage==2 and gap<4:self.progress(v,'A fox bolts. The next knock comes from camp.')
            elif self.stage==3:
                if gap<5 and abs(heading(v.camera,LEGEND))<.36:
                    self.listen+=min(.25,max(0.,elapsed))
                    if self.listen>=3:self.progress(v,'Audio saved · decide what to share at camp')
                else:self.listen=0.
        else:
            # Distance costs supplies. Standing still or leaving the outing
            # never runs the pack down. Ignore discontinuous travel.
            if 0<step<5:
                self.reserve=max(0.,self.reserve-step*(.27 if v.weather in (2,5,6) else .20))
            if self.reserve<=0:
                self.trip=self.stage=0
                v.path_steps=[]
                v.destination=v.path_search=None
                v.photo_hint='Out of supplies · request airlift or retry'
                v.hint_until=v.age+6
                v.career.save(v)
            elif self.stage==1 and gap<3:
                self.food=2
                self.progress(v,'Two berry portions · eat on the field radio')
            elif self.stage==2 and gap<4:
                self.progress(v,'Radio contact · request pickup here or hike back')
            elif self.stage==3 and gap<4:
                self.progress(v,'Walked out · back at your shelter',3)

    def rows(self,v):
        if not self.trip:
            for i,title in enumerate(TITLES[1:],1):yield title,'start',i
            for i,label in enumerate(ENDINGS):
                if self.ends&(1<<i):yield 'Log · '+label,'log',i
        else:
            if self.watch:
                for label,action,value in self.watch.actions(v,self):
                    yield label,'watch',(action,value)
            if self.trip==CANOPY and self.stage==3:
                yield 'File field notes with the park survey','file',None
            if not v.regional and self.trip in (KNOCKS,OUT) and self.stage==0:
                yield 'Open camp controls','return',None
            if self.trip in (KNOCKS,OUT) and not v.regional:
                name,point=self.focus(v)
                if math.dist(v.camera[:2],point)>2:
                    yield 'Walk to · '+name,'guide',point
                if self.trip==KNOCKS and self.stage==4 and math.dist(v.camera[:2],CAMP)<4:
                    yield 'Send recording to the survey','finish',1
                    yield 'Erase location · keep it private','finish',2
                if self.trip==OUT and self.food:
                    yield f'Eat berries · {self.food} left','eat',None
                if self.trip==OUT and self.stage==3 and math.dist(v.camera[:2],RIDGE)<6:
                    yield 'Call for ridge airlift','evac',None
            from pnw.sandbox import outside
            from pnw.town_walk import TOWNS,local_visit
            if (self.trip in CROSSINGS and outside(v) and v.outing not in TOWNS and not local_visit(v.outing)
                    and not (v.radio_ride or v.party or v.winter_gear)):
                if self.trip==SUMMIT and self.stage==2:
                    trail,peak=paradise()
                    near=min(range(len(trail)),key=lambda i:math.dist(v.camera[:2],trail[i]))
                    if math.dist(v.camera[:2],trail[-1])<4:
                        yield 'Climb final pitch','pitch',peak
                    elif math.dist(v.camera[:2],trail[near])<30:
                        yield 'Follow summit trail','follow',trail[near:]
                else:
                    stops=[waypoint(*place)[:2] for place in CROSSINGS[self.trip][self.stage:]]
                    if self.trip==SUMMIT:stops.append(('Paradise',paradise()[0][0]))
                    yield 'Fly to '+stops[-1][0],'fly',stops
            yield 'End trip','start',0
        yield 'Back','return',None

    def select(self,v,action,value):
        if action=='watch' and self.watch:self.watch.select(v,self,*value)
        elif action=='guide':
            from pnw.field_trips import guide
            guide(v,self.focus(v)[0],value)
        elif action=='fly':
            Charter(v,value)
        elif action=='follow':
            follow(v,value,'Summit trail')
        elif action=='pitch':
            from pnw.hiking import SummitClimb
            v.destination=v.path_search=None
            v.path_steps=[]
            v.climb=SummitClimb.approach(v.camera[:2],value,v.walk_height)
        elif action=='start':
            if self.trip in (KNOCKS,OUT,SUMMIT,WATCH) and (v.path_steps or v.path_search):
                v.path_search=v.destination=None
                v.path_steps=[]
            from pnw.night_watch import Watch
            self.watch=Watch(supplies=v.supplies,built=int(v.camp_built)) if value==WATCH else None
            self.trip,self.stage,self.food,self.reserve=value,0,0,100
            self.listen=self.next_knock=0.
            v.photo_hint=self.hint(v) if value else 'Trip ended'
            v.hint_until=v.age+5
            v.career.save(v)
        elif action=='file' and self.trip==CANOPY and self.stage==3:
            from pnw.professions import Labor
            note='Two forests surveyed · perch locations withheld'
            if not self.ends&(1<<8):
                pay=Labor('19-1023.00',90).quote(v).pay
                v.wallet+=pay
                note+=f' · +${pay}'
            self.progress(v,note,8)
        elif action=='finish':
            from pnw.field_trips import ROWAN,HIKE
            from pnw.field_radio import ASSIGNMENTS
            if value==1:
                note='Survey filed · listen on Scanner 03'
                if not self.ends&(1<<value):
                    pay=ASSIGNMENTS[3][1].quote(v).pay
                    v.wallet+=pay
                    note+=f' · +${pay}'
            else:
                v.career.circle.memories[ROWAN]|=HIKE
                note='Location erased · the clearing stays secret'
                if v.career.circle.guest is None:
                    v.career.circle.propose(v,ROWAN,0)
                    note='Location erased · Rowan invites you on a hike'
            self.progress(v,note,value)
        elif action=='eat':
            self.food-=1
            self.reserve=min(100,self.reserve+50)
            v.stamina=1.
            v.career.save(v)
        elif action=='evac':
            from pnw.radio_rides import Airlift
            ride=Airlift()
            ride.pickup(v,*v.camera[:2])
            self.progress(v,'Ridge pickup · bound for Thun Field',4)
