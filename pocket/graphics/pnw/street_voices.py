"""Offline Kokoro voice casting and bounded, asynchronous speech requests."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import os
import select
from pathlib import Path
import subprocess
import sys
import time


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
    'mist':'Hard to see very far today.',
    'night':'A nice quiet night for a walk.',
    'shop':'Just picking up a few things.',
    'food':'I was thinking about getting a bite.',
    'work':'On my way to work.',
    'home':'Heading home. Long day.',
    'wait':'Waiting for a friend.',
    'walk':'Just out for a walk.',
    'excuse':'Oh, excuse me.',
}
PLAYER={'greet':'Hi, how are you?', 'weather':'How about this weather?',
        'plans':'What are you up to?', 'leave':'See you around.'}


# IDs in sherpa-onnx's Kokoro v1.0 table. Match the same seed bit as
# market_person_draw. Puck (18) is reserved for the player's voice.
CAST=(
    # Michael, Fenrir, Eric, Echo, Liam, Adam, Onyx
    (16,14,13,12,15,11,17),
    # Heart, Bella, Nova, Sarah, Sky, Aoede, Kore, Jessica, Alloy
    (3,2,7,9,10,1,5,4,0),
)


def style(key):
    if not key:return 18,100
    cast=CAST[key&1]
    # Ignore outfit and gesture flags. Keep a person's pace across topics.
    seed=key&0x7fff
    return cast[(seed>>1)%len(cast)],94+((seed>>6)%13)


def phrase(key,line,weather=0,night=False):
    speaker,pace=style(key)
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
    def __init__(self,directory):
        self.directory=directory
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='speech')
        self.process=None
        self.closed=False
        self.job=None
        self.idle_since=None
        self.cache=OrderedDict()
        self.player={}
        for line in PLAYER:
            try:
                with (directory/(line+'.pcm')).open('rb') as f:data=f.read(5*44100+1)
            except OSError:continue
            if data and len(data)%2==0:self.player[phrase(0,line)]=SpeechPCM(data)

    def _render(self,request):
        if not self.process:
            self.process=subprocess.Popen([self.directory/'speak'],cwd=self.directory,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0)
        proc=self.process
        if self.closed:
            self._shutdown(proc)
            return None
        speaker,pace,text=request
        data=f'{speaker} {pace/100:.2f} {text}\n'.encode()
        if len(data)>510 or b'\n' in data[:-1] or b'\r' in data:raise ValueError('Invalid speech request')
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
        if size%2 or not 0<size<=5*44100:raise ValueError('Invalid speech response')
        return SpeechPCM(read(size))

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
            self.job=self.pool.submit(self._render,request)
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
