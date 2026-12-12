"""Build the small offline street voice bank with FFmpeg and CMU Flite."""
from pathlib import Path
import sys
import subprocess
import tempfile
import struct
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'graphics'))
from pnw.street_voices import STREET,PLAYER

BANK=Path(__file__).resolve().parents[1]/'graphics/assets/people/street-voices.zlib'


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
