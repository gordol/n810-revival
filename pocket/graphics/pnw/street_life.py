"""Nearby pedestrians and listener-relative street sounds, in game time."""
import ctypes as C
from functools import lru_cache
import math
from pathlib import Path
import sys
import struct
import zlib

from pnw.foot_traffic import OUTDOOR_WALKER
from pnw.street_memory import StreetMemory,Reply,identity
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
    labels=('Weather','Plans','Bye')

    def __init__(self):
        self.bank=None
        self.loading=None
        self.narrator=None
        self.target=self.partner=None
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
        self.queue=[]
        self.speaker=None
        self.selected=0
        self.until=self.quiet=0.
        self.cancel=False
        self.leaving=False
        self.foot=None
        self.listener=None
        self.door=None
        self.weather=0
        self.night=False
        self.enabled=True

    def reset(self):
        if self.narrator:
            self.narrator.close()
            self.narrator=None
        self.bank=None
        self.loading=None
        self.target=self.partner=self.last=self.listener=self.door=None
        self.previous.clear()
        self.gestures.clear()
        self.delays.clear()
        self.quiet=0.
        self.foot=None
        self.stop()

    def stop(self):
        self.partner=None
        self.leaving=False
        self.queue.clear()
        self.playing=None
        self.cancel=self.cancel or self.speaker is not None
        self.speaker=None

    def prepare(self,age,load,sound):
        self.activity.clear()
        self.origins.clear()
        if self.last is not None and age<self.last:self.memory.forget_news()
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
        return identity(key,way,self.origins.get(key,(0.,0.)))

    def neighbors(self,crowd):
        return {self.who(key):p[1:5] for key,(p,*_) in crowd.items() if key in self.activity}

    def delivered(self,room):
        # Only the customer actually inside the shop saw this handoff.
        witness=next((self.who(key) for key,p in self.previous.items()
                      if self.activity.get(key,(None,None,None))[2]==room and room.contains(p[1],p[3])),None)
        self.memory.delivered(room,witness)

    def begin(self):
        if not self.target or not self.enabled or not (self.bank or self.narrator):return False
        self.stop()
        self.partner=self.target
        self.target=None
        key,_,_=self.partner
        self.selected=0
        self.until=self.last+16.
        self.person=self.who(key)
        self.prior=self.memory.people.get(self.person)
        self.queue=[(0,'greet'),(key,self.memory.greet(self.person,self.partner[2]))]
        return True

    def button(self,button):
        if not self.partner:return False
        if button in (1,3,13):
            self.stop()
        elif button in (11,12):
            self.selected=(self.selected+(1 if button==12 else -1))%len(self.labels)
        elif button in (0,14):
            # Buffer one choice during a greeting without stacking repeats.
            if self.leaving or (len(self.queue)>1 and self.queue[0]!=(0,'greet')):return True
            key,purpose,_=self.partner
            sky=('night' if self.night else 'sun','mist','rain','cloudy','mist','rain','snow')
            topic,reply=(('weather',sky[self.weather]),('plans',purpose),('leave','bye'))[self.selected]
            if topic=='weather':
                reply=self.memory.weather(self.prior,self.weather,reply)
            elif topic=='plans' and key in self.previous:
                reply=self.memory.plans(self.person,self.previous[key][1:4],self.last,purpose,self.prior)
            self.queue.extend(((0,topic),(key,reply)))
            self.until=self.last+16.
            self.leaving=topic=='leave'
            self.selected=(self.selected+1)%len(self.labels)
        else:return False
        return True

    def tools(self,width,height):
        return [('speak'+str(i),('> ' if i==self.selected else '')+label,(width-14,height-11+3*i,14,3))
                for i,label in enumerate(self.labels)]

    def update(self,ctx,poses,camera,level,walls,room,weather,night,sound,can_talk,foot=None,events=()):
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
        if self.door!=room:
            self.door=room
            self.previous.clear()
        for i,p in enumerate(poses):
            if p[0]!=0 or p[5]>=14 or not int(p[6])&OUTDOOR_WALKER:continue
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
                    line='dry' if weather in (2,5) else ('coffee','late','lunch')[int(age//15+key)%3]
                    report=self.memory.local(self.who(key),p[1:4],age)
                    if self.narrator and report and report.firsthand:
                        news=self.memory.plans(self.who(key),p[1:4],age,'wait',None)
                        self.queue=[(key,news),(friend,Reply('late_reply',"Oh, I hope everyone's okay."))]
                    else:
                        self.queue=[(key,line),(friend,line+'_reply')]
                    self.quiet=age+24
            elif dist<1.6 and not self.partner:
                # Briefly acknowledge a passerby, but keep the feet moving.
                look=math.degrees(math.atan2(x-p[1],z-p[3]))
                angle=(look-heading+180)%360-180
                if 15<abs(angle)<105:self.gestures[key]=1<<(20 if angle>0 else 21)
                if speaking and dist<.95 and age>=self.quiet and not self.queue and self.speaker is None:
                    self.queue=[(key,'excuse')]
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
            clip=self.synthesized(key,line)
            if self.speaker is None and (clip or not self.narrator):
                self.speaker,_=self.queue.pop(0)
                voice=('slt' if key&1 else 'rms') if key else 'awb'
                cue=line.cue if isinstance(line,Reply) else line
                pcm=clip or self.bank.get(voice+'/'+cue,b'')
                self.playing=line if pcm else None
        elif self.target and self.narrator:
            key=self.target[0]
            self.synthesized(key,self.memory.greet(self.who(key),self.target[2]))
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
                    if self.partner and self.playing.cue in ('hello','hello2'):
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
