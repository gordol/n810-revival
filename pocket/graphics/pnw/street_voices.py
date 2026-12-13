"""Offline voice casting and bounded, asynchronous speech requests."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
import json
import os
import select
from pathlib import Path
import subprocess
import sys
import time

from pnw.speech_cache import MAX_BYTES


def voice_directory():
    data=Path(os.getenv('XDG_DATA_HOME') or Path.home()/'.local/share')
    return data.resolve()/'pocket/rainier-walk/kokoro-v1-sherpa-1.12.20'


# Original lines. Pair the first two exchanges by topic so that either
# pedestrian can start the conversation.
STREET={
    'hello':'Hey there!',
    'hello2':'Good to see you.',
    'bye':'Take care.',
    'coffee':'Want to grab a coffee?',
    'coffee_reply':'Sure. I could use one.',
    'late':'There you are! I thought I missed you.',
    'late_reply':'Sorry, I got held up.',
    'lunch':'Have you had lunch yet?',
    'lunch_reply':'No, where should we go?',
    'dry':'Did you see that puddle?',
    'dry_reply':'Yeah. My socks are soaked.',
    'sun':'Beautiful day for a walk.',
    'cloudy':'Looks like it might rain later.',
    'rain':'I should have worn my boots.',
    'snow':'Watch your step. It might be icy.',
    'mist':"Walked right past my own stop.",
    'warning':'Hey! Watch out!',
    'startle':'Whoa!',
    'impact':'Ow!',
    'night':'A nice quiet night for a walk.',
    'shop':'Just picking up a few things.',
    'food':'I was thinking about getting a bite.',
    'work':'On my way to work.',
    'home':'Heading home. Long day.',
    'wait':'Waiting for a friend.',
    'walk':'Just out for a walk.',
    'excuse':'Oh, excuse me.',
    'back':"Back already?",
    'tracks':"I saw tracks big as snowshoes.",
    'mud':"Five toes. Barefoot. In that mud!",
    'boots':"Something stole my hiking boots.",
    'laces':"Left the laces tied to a tree.",
    'fake':"Bigfoot? I know that guy.",
    'zipper':"His suit has a zipper.",
    'prank':"My brother fakes those tracks.",
    'stilts':"Stilts and a pair of flippers.",
    'howl':"I recorded a howl at midnight.",
    'train':"Played it slower. Freight train.",
    'static':"I heard knocks on the radio.",
    'rhythm':"Three short. Two long. Then silence.",
    'pie':"Bigfoot stole my pie.",
    'pan':"Came back to wash the pan.",
    'picnic':"My picnic basket vanished.",
    'note':"Found a note. More pickles, please.",
    'hunt':"Turn for the strongest signal.",
    'ahead':"Straight ahead.",
    'behind':"Turn around.",
    'left':"Try your left.",
    'right':"Try your right.",
    'win':"You found the fox! Nice work.",
    'repeat':"Repeat after me.",
    'copy':"Perfect copy. You're a natural.",
    'miss':"Missed that one. Try again?",
    'echo':"Echo.",
    'lima':"Lima.",
    'tango':"Tango.",
    'wreck':"I saw a wreck nearby.",
    'tow':"I saw a tow truck nearby.",
    'signal':"You hear that?",
    'signal_reply':"Sounds like a train.",
    'trail':"How was the hike?",
    'trail_reply':"Uphill both ways.",
}
PLAYER={'greet':'Hi, how are you?', 'weather':'How about this weather?',
        'plans':'What are you up to?', 'leave':'See you around.',
        'story':'Any good Bigfoot stories?', 'more':'And then?',
        'hunt':'Can I try a fox hunt?', 'hint':'Which way?',
        'radio':'Give me a radio check.', 'result':'I found the beacon!',
        'echo':'Echo.', 'lima':'Lima.', 'tango':'Tango.'}


# IDs in sherpa-onnx's Kokoro v1.0 table. Match the same seed bit as
# market_person_draw. Puck (18) is reserved for the player's voice.
CAST=(
    # Michael, Fenrir, Eric, Echo, Liam, Adam, Onyx
    (16,14,13,12,15,11,17),
    # Heart, Bella, Nova, Sarah, Sky, Aoede, Kore, Jessica, Alloy
    (3,2,7,9,10,1,5,4,0),
)


@dataclass(frozen=True)
class VoicePack:
    directory: Path
    version: str
    cast: tuple=CAST
    player: int=18
    player_clips: bool=False


def configured_pack():
    """Only run a custom executable when explicitly selected by absolute path."""
    selected=os.getenv('POCKET_TTS','')
    if selected=='bundled':return None
    if not selected:
        directory=voice_directory()
        return VoicePack(directory,directory.name,player_clips=True) if (directory/'speak').is_file() else None
    directory=Path(selected)
    if not directory.is_absolute() or not (directory/'speak').is_file():
        raise ValueError('POCKET_TTS must name an absolute directory containing speak')
    data=json.loads((directory/'voices.json').read_text(encoding='utf-8'))
    if not isinstance(data,dict):raise ValueError('Expected a voice manifest')
    version=data.get('version')
    cast=data.get('cast')
    player=data.get('player')
    if not (isinstance(version,str) and version and isinstance(cast,list) and len(cast)==2
            and all(isinstance(group,list) and group for group in cast)
            and all(type(v) is int and 0<=v<=65535 for v in [player,*cast[0],*cast[1]])):
        raise ValueError('Invalid version, cast or player in voices.json')
    # Distinguish helpers even if both manifests say '1.0'. Model-only
    # updates must bump the manifest version.
    with (directory/'speak').open('rb') as f:
        digest=hashlib.file_digest(f,'sha256')
    digest.update(os.fsencode(directory))
    return VoicePack(directory,f'{version}@{digest.hexdigest()}',tuple(map(tuple,cast)),player)


def style(key,pack=None):
    if not key:return (pack.player if pack else 18),100
    cast=(pack.cast if pack else CAST)[key&1]
    # Ignore outfit and gesture flags. Keep a person's pace across topics.
    seed=key&0x7fff
    return cast[(seed>>1)%len(cast)],94+((seed>>6)%13)


def phrase(key,line,weather=0,night=False,pack=None):
    speaker,pace=style(key,pack)
    text=(STREET if key else PLAYER)[line]
    if key and line=='food':
        text="I'm looking for somewhere to get "+("dinner." if night else "a bite.")
    if key and line=='walk':
        if weather in (2,5):text="Just out for a walk. I don't mind the rain."
        elif night:text="Getting a little fresh air before bed."
    # Rushed apologies and farewells get different cadences.
    if line in ('late','late_reply','excuse'):pace+=5
    elif line in ('bye','night','snow'):pace-=4
    return speaker,pace,text


class SpeechPCM(bytes):
    """Native 22.05 kHz PCM for the street mixer."""


class Narrator:
    """One in-flight line. Never queue stale exchanges behind a slow speaker."""
    def __init__(self,pack,*,disk=None):
        self.pack=pack
        self.disk=disk
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='speech')
        self.process=None
        self.closed=False
        self.job=None
        self.idle_since=None
        self.cache=OrderedDict()
        self.player={}
        if not pack.player_clips:return
        for line in PLAYER:
            try:
                with (pack.directory/(line+'.pcm')).open('rb') as f:data=f.read(MAX_BYTES+1)
            except OSError:continue
            if data and len(data)%2==0:self.player[phrase(0,line)]=SpeechPCM(data)

    def _resolve(self,request):
        if self.disk:
            cached=self.disk.get(request)
            if cached is not None:return SpeechPCM(cached)
        pcm=self.render(request)
        if pcm and self.disk:self.disk.put(request,pcm)
        return pcm

    def render(self,request):
        """Blocking helper protocol for the worker and offline tools only."""
        if not self.process:
            self.process=subprocess.Popen([self.pack.directory/'speak'],cwd=self.pack.directory,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0)
        proc=self.process
        if self.closed:
            self._shutdown(proc)
            return None
        speaker,pace,text=request
        data=f'{speaker} {pace/100:.2f} {text}\n'.encode()
        if len(data)>510 or b'\n' in data[:-1] or b'\r' in data or b'\0' in data:raise ValueError('Invalid speech request')
        if proc.stdin.write(data)!=len(data):raise OSError('Incomplete speech request')
        deadline=time.monotonic()+30
        def read(size):
            result=bytearray()
            while len(result)<size:
                if not select.select([proc.stdout],[],[],max(0.,deadline-time.monotonic()))[0]:
                    raise TimeoutError('Speech synthesis timed out')
                part=proc.stdout.read(size-len(result))
                if not part:raise EOFError('Speech helper stopped')
                result.extend(part)
            return result
        size=int.from_bytes(read(4),sys.byteorder)
        # The helper declines utterances over five seconds. Only this
        # line needs bundled audio, and the next request can still use TTS.
        if size==0:return SpeechPCM()
        if size%2 or size>MAX_BYTES:raise ValueError('Invalid speech response')
        return SpeechPCM(read(size))

    def line(self,key,line,weather,night,text=''):
        speaker,pace,default=phrase(key,line,weather,night,self.pack)
        return self.request((speaker,pace,text or default))

    def request(self,request):
        if request in self.player:return self.player[request]
        if self.job and self.job.done():
            self.cache[self.pending]=self.job.result()
            self.job=None
            if len(self.cache)>32:self.cache.popitem(last=False)
        if request in self.cache:
            self.cache.move_to_end(request)
            return self.cache[request]
        if not self.job:
            self.idle_since=None
            self.pending=request
            self.job=self.pool.submit(self._resolve,request)
        return None

    def release_idle(self):
        # Preserve the small clip cache when unloading the much larger model.
        if not self.process or (self.job and not self.job.done()):return
        now=time.monotonic()
        if self.idle_since is None:self.idle_since=now
        elif now-self.idle_since>=60:
            self.pool.submit(self._shutdown,self.process)
            self.process=None

    @staticmethod
    def _shutdown(proc):
        if proc.poll() is None:proc.kill()
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()

    def close(self):
        if self.closed:return
        self.closed=True
        if self.process:
            if self.process.poll() is None:self.process.kill()
            self.pool.submit(self._shutdown,self.process)
        self.pool.shutdown(wait=False)
