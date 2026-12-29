"""Nearby pedestrians and listener-relative street sounds, in game time."""
import ctypes as C
from collections import OrderedDict,deque
from functools import lru_cache
import math
from pathlib import Path
import sys
import struct
import zlib

from pnw.foot_traffic import OUTDOOR_WALKER
from pnw.street_memory import StreetMemory,Reply,identity,remember
from pnw.street_stories import greeting,outlook,plans,story
from pnw.street_dialogue import Dialogue,LOCAL
from pnw.residents import resident
from pnw.street_games import FoxHunt,RadioCheck,hide_beacon
from pnw.street_voices import Narrator,SpeechPCM,configured_pack
from pnw.speech_cache import ClipCache,cache_path


@lru_cache(maxsize=1)
def voice_bank():
    """Only called on the asset worker. No synthesizer required on device."""
    bank={}
    try:
        path=Path(__file__).resolve().parents[1]/'assets/people/street-voices.zlib'
        data=zlib.decompress(path.read_bytes())
        offset=0
        while offset<len(data):
            name,size=struct.unpack_from('<24sI',data,offset)
            offset+=28
            if not 0<size<=66150 or size%2 or offset+size>len(data):return {}
            pcm=data[offset:offset+size]
            offset+=size
            if sys.byteorder=='big':
                from array import array
                samples=array('h',pcm)
                samples.byteswap()
                pcm=samples.tobytes()
            bank[name.rstrip(b'\0').decode('ascii')]=pcm
    except (OSError,zlib.error,struct.error,UnicodeError):
        return {}
    return bank


def load_voices():
    try:
        pack=configured_pack()
        if pack:
            disk=ClipCache(cache_path(),pack.version)
            return voice_bank(),Narrator(pack,disk=disk)
    except (OSError,ValueError) as error:
        print(f'Speech pack unavailable, using bundled voices ({error})',file=sys.stderr)
    return voice_bank(),None


def spatial(dx,dz,yaw):
    distance=math.hypot(dx,dz)
    sn,cs=math.sin(yaw),math.cos(yaw)
    pan=.78*(dx*cs-dz*sn)/max(.5,distance)
    gain=1./(1.+.08*distance*distance)
    if dx*sn+dz*cs<0:gain*=.68
    return gain,pan


def visible(camera,level,person,walls):
    x,z,yaw,_=camera
    dx,dz=person[1]-x,person[3]-z
    distance=math.hypot(dx,dz)
    if distance>3.2 or distance<.1 or abs(person[2]-level)>1.1:return False
    if dx*math.sin(yaw)+dz*math.cos(yaw)<.86*distance:return False
    steps=math.ceil(distance/.25)
    return not any(wall.contact(x+dx*i/steps,z+dz*i/steps,level+1.2+(person[2]-level)*i/steps,.14)
                   for wall in walls if wall for i in range(1,steps))


def submit(ctx,pcm,gain,pan,steps,bell):
    play=ctx.lib.pocket_scene_street_sound
    play.argtypes=[C.c_void_p,C.c_char_p,C.c_int]+[C.c_float]*6+[C.c_int]
    # None cancels, empty bytes update position without restarting speech.
    return play(ctx.handle,pcm,-1 if pcm is None else len(pcm)//2,gain,pan,*steps,*bell,isinstance(pcm,SpeechPCM))


class StreetLife:

    def __init__(self):
        self.bank=None
        self.loading=None
        self.offline=False
        self.narrator=None
        self.target=self.partner=None
        self.companion=None
        self.persona=''
        self.offer=None
        self.offer_rates={}
        self.activity={}
        self.origins={}
        self.memory=StreetMemory()
        self.playing=None
        self.prior=None
        self.gestures={}
        self.delays={}
        self.last=None
        self.dt=0.
        self.previous={}
        self.worker_steps={}
        self.alert_bank=None
        self.alert_active=False
        self.dialogue=Dialogue()
        self.pending=None
        self.generated=None
        self.last_reply=''
        self.queue=[]
        self.speaker=None
        self.selected=0
        self.until=self.quiet=0.
        self.cancel=False
        self.leaving=False
        self.foot=None
        self.listener=None
        self.setting=''
        self.door=None
        self.weather=0
        self.night=False
        self.enabled=True
        self.routes=()
        self.hunt=self.beacon=self.radio=None
        self.yaw=0.
        self.result=self.told=False
        self.notice=''
        self.asked=set()
        self.recent=deque(maxlen=4)
        self.pairs=OrderedDict()

    def reset(self):
        if self.narrator:
            self.narrator.close()
            self.narrator=None
        self.bank=None
        self.loading=None
        self.companion=None
        self.target=self.partner=self.last=self.listener=self.door=None
        self.previous.clear()
        self.worker_steps.clear()
        self.gestures.clear()
        self.delays.clear()
        self.quiet=0.
        self.foot=None
        self.routes=()
        self.stop()

    def stop(self):
        self.partner=None
        self.persona=''
        self.offer=None
        self.offer_rates={}
        self.radio=None
        self.leaving=False
        self.pending=None
        self.generated=None
        self.last_reply=''
        self.queue.clear()
        self.playing=None
        self.cancel=self.cancel or self.speaker is not None
        self.speaker=None

    def driving_sound(self,ctx,load,sound,camera,reaction):
        # Keep urgent reactions independent of inference and speech synthesis.
        if not self.enabled or not sound:
            if self.alert_active:submit(ctx,None,0.,0.,(0.,0.),(0.,0.))
            self.alert_active=False
            return
        if self.alert_bank is None:self.alert_bank=load(voice_bank)
        if not reaction or not self.alert_bank.done():return
        cue,key,u,v=reaction
        x,z,yaw,_=camera
        gain,pan=spatial((u-x)*.26,(v-z)*.26,yaw)
        voice='slt' if key&1 else 'rms'
        pcm=self.alert_bank.result().get(voice+'/'+cue)
        if pcm and gain>.06:
            submit(ctx,pcm,gain,pan,(0.,0.),(0.,0.))
            self.alert_active=True

    def prepare(self,age,load,sound):
        self.companion=None
        self.activity.clear()
        self.origins.clear()
        if self.last is not None and age<self.last:
            self.memory.forget_news()
            self.pairs.clear()
        self.gestures.clear()
        if self.last is not None and (age<self.last or age-self.last>2.):self.reset()
        self.dt=min(.25,max(0.,age-self.last)) if self.last is not None else 0.
        if self.narrator:self.narrator.release_idle()
        if sound and self.enabled:
            if self.loading is None and self.bank is None:self.loading=load(load_voices)
            if self.loading and self.loading.done():
                self.bank,self.narrator=self.loading.result()
                self.loading=None
        elif self.partner or self.queue or self.speaker is not None:self.stop()
        # Pause only the walker we addressed. Keep the time offset after
        # goodbye so the same person continues from the same point.
        if self.partner and self.last is not None:
            _,_,way=self.partner
            if way is not None:
                if way not in self.delays and len(self.delays)>=16:self.delays.pop(next(iter(self.delays)))
                self.delays[way]=self.delays.get(way,0.)+age-self.last
        self.last=age

    def synthesized(self,key,line):
        if not self.narrator:return None
        try:
            reply=line if isinstance(line,Reply) else Reply(line)
            return self.narrator.line(key,reply.cue,self.weather,self.night,reply.text)
        except (OSError,EOFError,ValueError) as error:
            print(f'Speech helper unavailable, using bundled street voices ({error})',file=sys.stderr)
            self.narrator.close()
            self.narrator=None

    def who(self,key):
        way=self.activity.get(key,('',0,None))[2]
        if isinstance(way,str) and way in self.memory.locals:return way
        return identity(key,way,self.origins.get(key,(0.,0.)))

    def neighbors(self,crowd):
        return {self.who(key):p[1:5] for key,(p,*_) in crowd.items() if key in self.activity}

    def delivered(self,room):
        # Only the customer actually inside the shop saw this handoff.
        witness=next((self.who(key) for key,p in self.previous.items()
                      if self.activity.get(key,(None,None,None))[2]==room and room.contains(p[1],p[3])),None)
        self.memory.delivered(room,witness)

    def accompany(self,circle,pose):
        # Negative route IDs are stable across district changes. They also
        # distinguish a friend from a passerby with the same appearance.
        from pnw.field_trips import ROWAN,PERSONALITIES
        key=pose[6]|OUTDOOR_WALKER
        i=circle.guest
        self.origins.pop(key,None)
        self.activity[key]=('food' if i==ROWAN else 'walk',0,-1-i)
        self.companion=key,PERSONALITIES[i],circle.shared()
        return (*pose[:6],key)

    def begin_companion(self,circle):
        if not self.companion or circle.guest is None:return False
        key=self.companion[0]
        if key!=(circle.appearance|OUTDOOR_WALKER) or key not in self.previous:return False
        if not self.listener or math.dist(self.listener,self.previous[key][1:4:2])>4:return False
        purpose,_,way=self.activity[key]
        self.target=key,purpose,way
        return self.begin()

    def begin(self,view=None):
        if not self.target or not self.enabled or not (self.bank or self.narrator):return False
        self.stop()
        self.partner=self.target
        self.target=None
        key,_,_=self.partner
        self.selected=0
        self.until=self.last+16.
        self.person=self.who(key)
        self.setting=''
        friend=self.companion and key==self.companion[0]
        if friend:
            _,self.persona,shared=self.companion
            self.setting='Out with your friend. Shared experiences: '+(', '.join(shared) or 'just met')
        elif self.listener:
            from pnw import town
            name,counts=town.district(*self.listener)
            cues=[label for trait,label in (('nightlife','cafes and restaurants'),('parks','parks'),
                  ('towers','a skyline'),('industry','workshops'),('trees','street trees'),
                  ('shops','shops'),('flats','apartments')) if counts.get(trait,0)>2]
            if name:self.setting=', '.join([name,*cues[:3]])
        if view and not friend and not (view.career.target or view.food_order or view.sale or view.work_order):
            from pnw import house_jobs
            if house_jobs.nearby(view):
                self.offer_rates={name:job.quote(view).pay for name,job in house_jobs.LABOR.items()}
                previous=self.memory.favors.get(self.person)
                self.offer=('Moving day' if previous=='Home inspection' else 'Home inspection' if previous
                            else tuple(house_jobs.PAY)[int(self.person[-1],16)%2])
        if self.person in self.memory.locals:
            from pnw import neighbors
            from pnw.neighbors import relation
            home=neighbors.inside(view) if view and getattr(view,'neighborhood',None) else None
            if home:
                host=neighbors.address(home,neighbors.unit(view,home))
                kin=neighbors.relative(host,home)
                background=neighbors.background(host,home.postcode)
                if background and self.person==host:
                    self.setting+=(' Born in this state.' if background.local_birth else ' Born outside this state.')
                    if not kin:self.setting+=' You live alone.'
                if kin and self.person in (host,kin[1]):
                    other=kin[1] if self.person==host else host
                    self.setting+=f' You share this home with your {kin[0].lower()} {neighbors.resident(other).name}.'
            _,place,points,dish=self.memory.locals[self.person]
            self.setting+=f' Workplace: {place}. Relationship: {relation(points)}.'
            if dish:self.setting+=f' Last meal together: {dish}.'
        if self.person in self.memory.favors:
            self.setting+=f' The player helped with {self.memory.favors[self.person]}.'
        if view and self.listener and getattr(view,'faults',()):
            from pnw.block_power import active
            call=min(active(view),key=lambda f:math.dist(self.listener,f.source),default=None)
            if call and math.dist(self.listener,call.source)<180:
                self.setting+=f' Local power outage affecting {call.circuit.buildings} buildings.'
                if call.cause=='storm':self.setting+=' A storm caused it.'
                if call.circuit.assigned:self.setting+=' The player is helping the crew.'
        self.prior=self.memory.people.get(self.person)
        self.asked.clear()
        self.told=False
        self.beacon=hide_beacon(self.listener,self.routes,int(self.person[:8],16)+(self.prior or (0,))[0]) if self.listener and not friend else None
        self.greeting=self.memory.greet(self.person) if friend else greeting(self.memory,self.person,self.partner[2])
        self.queue=[(0,'greet'),(key,self.greeting)]
        return True

    @property
    def labels(self):
        if self.radio:return ('Echo','Lima','Tango','Replay','Bye')
        labels=['Weather','Plans','And then?' if self.told else 'Bigfoot','Radio check']
        if self.hunt:labels.extend(('Hint','End hunt'))
        elif self.result:labels.append('Report back')
        elif self.beacon:labels.append('Fox hunt')
        if self.offer:
            if self.narrator and 'Odd jobs?' not in self.asked:labels.append('Odd jobs?')
            else:labels.append(self.job_label())
        if self.narrator and not self.persona:
            labels.extend(('Your name?','Project?','Workday?'))
        if self.narrator and not self.offline and self.dialogue.binary:
            if self.persona:
                labels.insert(0,'Next trip?')
                if self.companion and self.companion[2]:labels.insert(0,'Remember?')
            elif self.setting:labels.extend(('Around here','What would you change?'))
            if self.last_reply:labels.append('Tell me more')
        labels.append('Bye')
        return tuple(label for label in labels if label not in self.asked)

    def job_label(self):
        from pnw.house_jobs import PAY
        return ('Move' if self.offer=='Moving day' else 'Check')+' $'+str(self.offer_rates.get(self.offer,PAY[self.offer]))

    def choose(self,label):
        key,purpose,_=self.partner
        if label=='Bye':
            self.leaving=True
            return 'leave','bye'
        if self.radio:
            if label=='Replay':
                self.radio.index=0
                self.queue.extend((key,word) for word in self.radio.code)
            else:
                word=label.lower()
                self.queue.append((0,word))
                answer=self.radio.copy(word)
                if answer:
                    self.radio=None
                    self.queue.append((key,answer))
                    self.selected=0
            return
        if label=='Radio check':
            self.radio=RadioCheck()
            self.queue.extend(((0,'radio'),(key,'repeat')))
            self.queue.extend((key,word) for word in self.radio.code)
            self.selected=0
            return
        if label=='Hint':return 'hint',self.hunt.hint(self.listener,self.yaw)
        if label=='End hunt':
            self.hunt=None
            self.notice=''
            self.leaving=True
            return 'leave','bye'
        if label=='Report back':
            self.result=False
            self.notice=''
            return 'result','win'
        if label=='Fox hunt':
            self.hunt=FoxHunt(self.listener,self.beacon,self.person)
            self.notice=''
            self.leaving=True
            return 'hunt','hunt'
        if label=='Tell me more':return 'more',plans(self.person,self.prior,Reply('walk'))
        self.asked.add(label)
        if label=='Odd jobs?':
            return 'jobs',Reply('work',"Can you bring three boxes in from the front porch?" if self.offer=='Moving day'
                                else "Could you check the fixtures on both floors for me?")
        if label in ('Your name?','Project?','Workday?'):
            person=resident(self.person,self.memory.professions.get(self.person))
            article='an' if person.work[0] in 'aeiou' else 'a'
            if label=='Your name?':return 'intro',Reply('hello2',f"I'm {person.name}. I work as {article} {person.work}.")
            if label=='Workday?':return 'workday',Reply('work',f"I work as {article} {person.work}.")
            return 'project',Reply('walk',f"These days I'm {person.project}.")
        if label in ('Remember?','Next trip?'):
            return ('together' if label=='Remember?' else 'next_trip'),Reply(self.partner[1])
        if label in ('Around here','What would you change?'):
            return ('neighborhood' if label=='Around here' else 'change'),Reply('walk')
        if label=='Bigfoot':
            self.told=True
            return 'story',story(self.person,self.prior)[0]
        if label=='And then?':return 'more',story(self.person,self.prior)[1]
        if label=='Weather':
            sky=('night' if self.night else 'sun','mist','rain','cloudy','mist','rain','snow')
            reply=self.memory.weather(self.prior,self.weather,sky[self.weather])
            return 'weather',outlook(self.person,self.prior,self.weather,reply)
        if label=='Plans':
            reply=self.memory.plans(self.person,self.previous[key][1:4],self.last,purpose,self.prior)
            return 'plans',plans(self.person,self.prior,reply)

    def button(self,button,view=None):
        if not self.partner:return False
        if button in (1,3,13):
            self.stop()
        elif button in (11,12):
            self.selected=(self.selected+(1 if button==12 else -1))%len(self.labels)
        elif button in (0,14):
            # Allow one buffered question during the greeting. Never let
            # an early guess skip part of the spoken code.
            if self.leaving or (self.queue and self.queue[-1][1] is not self.greeting):return True
            if self.radio and self.speaker is not None:return True
            labels=self.labels
            label=labels[self.selected%len(labels)]
            if view and self.offer and label==self.job_label():
                from pnw import field_missions
                note=field_missions.start(view,self.offer,self.person)
                view.photo_hint=note or self.offer+' · +$'+str(view.career.mission.pay)
                view.hint_until=view.age+4.
                self.stop()
                return True
            answer=self.choose(label)
            if answer:
                topic,reply=answer
                if (self.narrator and not self.offline and topic in ('project','workday','weather','plans','story','more','neighborhood','change','together','next_trip')
                        and not getattr(reply,'report',None)):
                    purpose=self.partner[1]
                    if topic=='next_trip' and view:
                        circle=view.career.circle
                        purpose=circle.propose(view,circle.guest,(self.prior or (0,))[0])
                    job=self.dialogue.ask(self.person,topic,self.weather,self.night,
                                          purpose,self.prior,self.last_reply,self.setting,self.persona,
                                          self.memory.professions.get(self.person))
                    if job:
                        reply=reply if isinstance(reply,Reply) else Reply(reply)
                        self.pending=reply,job
                question=Reply('plans',LOCAL[topic]) if topic in LOCAL else topic
                self.queue.extend(((0,question),(self.partner[0],reply)))
                if label=='Odd jobs?':self.selected=self.labels.index(self.job_label())
                elif label in self.asked:self.selected%=len(self.labels)
                else:self.selected=(self.selected+1)%len(self.labels)
            self.until=self.last+16.
        else:return False
        return True

    def tools(self,width,height):
        labels=self.labels
        row=min(3.,(height-2)/len(labels))
        return [('speak'+str(i),('> ' if i==self.selected else '')+label,
                 (width-14,height-2-row*(len(labels)-i),14,row))
                for i,label in enumerate(labels)]

    def chatter(self,key,friend,p,age,weather):
        who=self.who(key)
        pair=tuple(sorted((who,self.who(friend))))
        report=self.memory.local(who,p[1:4],age)
        if report and report.firsthand and self.narrator:
            item=(report.kind,report.position)
            if item not in self.recent:
                news=self.memory.plans(who,p[1:4],age,'wait',None)
                self.queue=[(key,news),(friend,Reply('late_reply',"Oh, I hope everyone's okay."))]
                self.recent.append(item)
                return
        # A pair talks once per encounter. Nearby pairs don't share a script.
        if age-self.pairs.get(pair,-1e6)<120:return
        topics=['coffee','late','lunch','signal','trail']
        n=key%len(topics)
        topics=topics[n:]+topics[:n]
        if weather in (2,5):topics.insert(0,'dry')
        line=next((t for t in topics if t not in self.recent),None)
        if line:
            answer=line+'_reply'
            if self.narrator and not self.offline and self.dialogue.binary:
                other=self.who(friend)
                job=self.dialogue.ask(other,line,weather,self.night,self.activity.get(friend,('walk',))[0],
                                      self.memory.people.get(other),'',code=self.memory.professions.get(other))
                if job:
                    answer=Reply(answer)
                    self.pending=answer,job
            self.queue=[(key,line),(friend,answer)]
            self.recent.append(line)
            remember(self.pairs,pair,age)

    def update(self,ctx,poses,camera,level,walls,room,weather,night,sound,can_talk,foot=None,events=(),ground=None):
        age=self.last
        self.weather,self.night=weather,night
        x,z,yaw,_=camera
        self.target=None
        crowd={}
        steps=(0.,0.)
        bell=(0.,0.)
        if self.listener and math.dist(self.listener,(x,z))<2:
            if foot is not None and self.foot is not None and self.foot!=foot:
                steps=(.52,.52)
            if room and self.door==room and room.contains(x,z)!=room.contains(*self.listener):
                bell=(.8,.8)
        self.foot=foot
        self.listener=(x,z)
        self.yaw=yaw
        if self.hunt and not self.partner and can_talk:
            if math.dist(self.listener,self.hunt.start)>500:
                self.hunt=None
                self.notice=''
            else:
                self.notice,done=self.hunt.update(self.listener,yaw,self.dt,ground,walls)
                if done:
                    self.memory.found(self.hunt.host)
                    self.result=True
                    self.notice=f'Fox found · {self.hunt.elapsed:.1f}s · Talk to report'
                    self.hunt=None
        if self.door!=room:
            self.door=room
            self.previous.clear()
        workers={}
        for i,p in enumerate(poses):
            # Utility crews encode the walking cycle after their two stationary
            # poses. Indoor staff use the ordinary cycle without the street flag.
            if p[0]==67 or (p[0]==0 and not int(p[6])&OUTDOOR_WALKER):
                phase=p[5]-2 if p[0]==67 else p[5]
                if sound and 0<=phase<12 and abs(p[2]-level)<2:
                    dx,dz=p[1]-x,p[3]-z
                    if dx*dx+dz*dz>100:continue
                    key=p[0],p[6]
                    workers[key]=int(phase/6)
                    if self.worker_steps.get(key,workers[key])!=workers[key]:
                        gain,pan=spatial(dx,dz,yaw)
                        if room and room.contains(x,z)!=room.contains(p[1],p[3]):gain*=.2
                        if gain*.7>sum(steps)*.5:steps=(gain*.7*(1-pan),gain*.7*(1+pan))
                continue
            if p[0]!=0 or p[5]>=14:continue
            key=p[6]
            dx,dz=p[1]-x,p[3]-z
            if abs(dx)>12 or abs(dz)>12 or abs(p[2]-level)>2:continue
            dist=math.hypot(dx,dz)
            gain,pan=spatial(dx,dz,yaw)
            old=self.previous.get(key)
            if old and sound:
                # Each half-stride plants a foot. Ignore transitions to idle.
                if p[5]<12 and old[5]<12 and int(p[5]/6)!=int(old[5]/6) and .83*gain>sum(steps)*.5:
                    steps=(gain*.83*(1-pan),gain*.83*(1+pan))
                if room and room.contains(p[1],p[3])!=room.contains(old[1],old[3]):
                    bell=(gain*(1-pan),gain*(1+pan))
            crowd[key]=(p,i,dist,gain,pan)

        self.worker_steps=workers
        if age>=self.memory.next_observation:
            self.memory.observe(age,self.neighbors(crowd) if events else {},events,walls)
        speaking=sound and self.enabled and (self.bank or self.narrator)
        if self.partner:
            key=self.partner[0]
            if self.queue or self.speaker is not None:self.until=age+16.
            if (not can_talk or key not in crowd or age>self.until or crowd[key][2]>4
                    or self.who(key)!=self.person):
                self.stop()
        if speaking and can_talk and not self.partner:
            closest=3.21
            for key,(p,_,dist,_,_) in crowd.items():
                if key in self.activity and dist<closest and visible(camera,level,p,walls):
                    purpose,_,way=self.activity[key]
                    self.target=(key,purpose,way)
                    closest=dist
        for key,(p,i,dist,_,_) in crowd.items():
            _,friend,_=self.activity.get(key,('',0,None))
            other=crowd.get(friend)
            heading,pose=p[4:6]
            if pose>=12:pose=12.5+.32*math.sin(age*1.7+key)
            chatting=self.partner and key==self.partner[0]
            if chatting:
                heading=math.degrees(math.atan2(x-p[1],z-p[3]))
            elif other and self.activity.get(friend,('',0,None))[1]==key and other[2]<10:
                q=other[0]
                heading=math.degrees(math.atan2(q[1]-p[1],q[3]-p[3]))
                if speaking and dist<8 and not self.partner and age>=self.quiet and not self.queue and self.speaker is None:
                    self.chatter(key,friend,p,age,weather)
                    self.quiet=age+24
            elif dist<1.6 and not self.partner:
                # Briefly acknowledge a passerby, but keep the feet moving.
                look=math.degrees(math.atan2(x-p[1],z-p[3]))
                angle=(look-heading+180)%360-180
                if 15<abs(angle)<105:self.gestures[key]=1<<(20 if angle>0 else 21)
                if speaking and dist<.95 and age>=self.quiet and not self.queue and self.speaker is None:
                    if age-self.pairs.get(self.who(key),-1e6)>120:
                        self.queue=[(key,'excuse')]
                        remember(self.pairs,self.who(key),age)
                    self.quiet=age+18
            if self.speaker==key:self.gestures[key]=self.gestures.get(key,0)|(1<<22)
            if key in self.previous:
                previous=self.previous[key][4]
                delta=(heading-previous+180)%360-180
                limit=240.*self.dt
                heading=previous+max(-limit,min(limit,delta))
            poses[i]=(*p[:4],heading,pose,key)
        self.previous={key:poses[item[1]] for key,item in crowd.items()}
        if not sound:return
        pcm=None if self.cancel else b''
        self.cancel=False
        # Prepare the next reply while the current line plays. A pending
        # result never owns playback, so walking away cancels it immediately.
        if self.queue and self.queue[0][0] and self.queue[0][0] not in crowd:self.stop()
        if self.queue:
            key,line=self.queue[0]
            waiting=False
            if self.pending and self.pending[0] is line:
                job=self.pending[1]
                waiting=self.narrator and not job.done()
                if not waiting:
                    self.pending=None
                    text=job.result() if self.narrator else ''
                    if text:
                        self.generated=line=Reply(line.cue,text)
                        self.queue[0]=key,line
            clip=None if waiting else self.synthesized(key,line)
            if self.speaker is None and (clip is not None or not self.narrator):
                self.speaker,_=self.queue.pop(0)
                voice=('slt' if key&1 else 'rms') if key else 'awb'
                cue=line.cue if isinstance(line,Reply) else line
                pcm=clip or self.bank.get(voice+'/'+cue,b'')
                if self.partner and clip and isinstance(line,Reply) and getattr(self,'generated',None) is line:
                    self.last_reply=line.text
                self.playing=line if pcm else None
        elif self.target and self.narrator:
            key=self.target[0]
            self.synthesized(key,greeting(self.memory,self.who(key),self.target[2]))
        gain,pan=.94,0.
        if self.speaker:
            if self.speaker not in crowd:
                self.stop()
                pcm=None
            else:
                _,_,_,gain,pan=crowd[self.speaker]
                if self.partner:gain=max(.8,gain)
        if self.speaker is not None or pcm is None or steps[0] or bell[0]:
            playing=submit(ctx,pcm,gain,pan,steps,bell)
            if playing<=0:
                if playing==0 and isinstance(self.playing,Reply) and self.speaker in crowd:
                    if self.partner and self.playing is self.greeting:
                        self.memory.met(self.person,self.weather,self.partner[1])
                    if self.playing.report and self.narrator:
                        source=crowd[self.speaker][0][1:4]
                        self.memory.overhear(self.playing.report,source,self.neighbors(crowd),walls,age)
                self.playing=None
                self.speaker=None
                if playing<0:
                    self.stop()
                    self.target=None
                elif self.leaving and not self.queue:self.stop()
