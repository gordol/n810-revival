"""Offline speech checks. Use the game's pack, protocol and casting rules."""
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter
import wave

from pnw.speech_cache import ClipCache,cache_path
from pnw.street_voices import PLAYER,STREET,Narrator,configured_pack,phrase


def greetings(pack):
    # All reachable voice/pace combinations for a first meeting.
    yield from (phrase(0,line,pack=pack) for line in PLAYER)
    yield from dict.fromkeys(phrase(1<<17|seed,'hello',pack=pack) for seed in range(1<<15))


def warm(pack):
    cache=ClipCache(cache_path(),pack.version)
    narrator=Narrator(pack)
    requests=list(greetings(pack))
    made=0
    try:
        for i,request in enumerate(requests,1):
            if cache.get(request) is not None:continue
            pcm=narrator.render(request)
            if not cache.put(request,pcm):raise OSError('Cannot save speech cache')
            made+=1
            if made%20==0:print(f'{i}/{len(requests)} checked',flush=True)
    finally:
        narrator.close()
    print(f'{made} new, {len(requests)-made} reused in {cache.path}')


def write_wave(path,pcm):
    if sys.byteorder=='big':
        from array import array
        pcm=array('h',pcm)
        pcm.byteswap()
    with wave.open(str(path),'wb') as out:
        out.setparams((1,2,22050,0,'NONE',''))
        out.writeframes(pcm)


def audition(pack,cache,output=None):
    # Match words and pace across speakers, regardless of game character.
    speakers=dict.fromkeys((*pack.cast[0],*pack.cast[1],pack.player))
    narrator=Narrator(pack)
    rows=[]
    try:
        for speaker in speakers:
            for line in ('hello','late','snow'):
                request=(speaker,100,STREET[line])
                start=perf_counter()
                pcm=narrator.render(request)
                render=perf_counter()-start
                if not cache.put(request,pcm):raise OSError('Benchmark cache write failed')
                start=perf_counter()
                hit=cache.get(request)
                read=perf_counter()-start
                if hit!=pcm:raise ValueError('Benchmark cache mismatch')
                name=f'{speaker:02d}-{line}.wav'
                if output:write_wave(output/name,pcm)
                rows.append(dict(file=name,text=request[2],speaker=speaker,seconds=len(pcm)/44100,
                                 render_ms=render*1000,disk_ms=read*1000))
    finally:
        narrator.close()
    if output:
        (output/'lines.json').write_text(json.dumps(dict(version=pack.version,lines=rows),indent=2))
        print(f'Dry WAVs and line timings in {output}')
    warm=rows[1:]
    print(f'{len(speakers)} voices, {len(rows)} lines | first render {rows[0]["render_ms"]:.0f} ms | '
          f'warm median {median(row["render_ms"] for row in warm):.0f} ms | '
          f'warm compute/audio {sum(row["render_ms"] for row in warm)/1000/sum(row["seconds"] for row in warm):.2f} | '
          f'disk read median {median(row["disk_ms"] for row in rows):.2f} ms')
    return rows


def main(mode):
    pack=configured_pack()
    if not pack:raise SystemExit('Run make street-voices or select a local POCKET_TTS pack first.')
    if mode=='voice-cache':return warm(pack)
    output=None
    if mode=='npc-voice-preview':
        parent=cache_path().parent
        parent.mkdir(parents=True,exist_ok=True)
        output=Path(tempfile.mkdtemp(prefix='audition-',dir=parent))
    with tempfile.TemporaryDirectory() as work:
        audition(pack,ClipCache(Path(work)/'bench.db',pack.version),output)


if __name__=='__main__':
    try:main(sys.argv[1])
    except (OSError,ValueError,EOFError) as error:raise SystemExit(f'Speech check failed: {error}')
