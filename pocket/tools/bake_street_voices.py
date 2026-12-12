"""Build the small offline street voice bank with FFmpeg and CMU Flite."""
from pathlib import Path
import subprocess
import tempfile
import struct
import zlib

BANK=Path(__file__).resolve().parents[1]/'graphics/assets/people/street-voices.zlib'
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


def build():
    bank=bytearray()
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/'line.txt'
        for voice,lines in [('rms',STREET),('slt',STREET),('awb',PLAYER)]:
            for key,line in lines.items():
                source.write_text(line)
                data=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-f','lavfi',
                    '-i',f'flite=textfile={source}:voice={voice}',
                    '-af','highpass=f=85,aresample=11025','-f','s16le','-'])
                if not 0<len(data)<=3*22050:raise ValueError((key,len(data)))
                bank.extend(struct.pack('<24sI',f'{voice}/{key}'.encode('ascii'),len(data)))
                bank.extend(data)
    BANK.write_bytes(zlib.compress(bank,9))


if __name__=='__main__':build()
