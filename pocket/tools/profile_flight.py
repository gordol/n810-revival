"""Replay a low Seattle flight with identical camera positions and offline imagery."""
import argparse
import ctypes
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

GRAPHICS = Path(__file__).resolve().parents[1] / 'graphics'


def distribution(seconds):
    ordered = sorted(value * 1000 for value in seconds)
    return {label: round(ordered[math.ceil(len(ordered)*q)-1], 1)
            for label,q in [('p50',.50),('p95',.95),('p99',.99),('max',1.)]}


def replay(args):
    sys.path.insert(0,str(GRAPHICS))
    if os.environ.get("POCKET_TERMUX")=="1":
        from termux_display import configure_zink,ensure_display
        ensure_display()
        configure_zink()
    import run
    from pnw.scene import RainierView
    from pnw.terrain import location
    from pnw.regional_scenery import Neighborhood

    center={'approach':(47.6398,-122.3512),'lake-orbit':(47.636,-122.338),'downtown-orbit':(47.618,-122.337),'waterfront':(47.602,-122.335)}[args.route]
    start_x,start_z = location('sound',*center)
    heading = math.radians(169 if args.route=='waterfront' else 135)
    draw_scene = RainierView.draw_rainier
    draws,starts = [],[]
    survey_frames = [0,0]

    builds=[]
    published=[]
    prepare=Neighborhood.prepare_drive
    def prepare_neighborhood(*args):
        start=time.monotonic()
        snapshot=prepare(*args)
        if snapshot is not None:builds.append((time.monotonic()-start,len(snapshot[0])//7))
        return snapshot
    Neighborhood.prepare_drive=staticmethod(prepare_neighborhood)

    def draw(view,ctx):
        if not view.glider or not view.world or view.outing!='seaplane':
            return draw_scene(view,ctx)
        index = len(draws)
        # Cross several scenery cells, then slow to exercise the 1 m window.
        along = min(index,120)*12 + max(0,index-120)
        craft = view.glider
        if args.route in ('approach','waterfront'):
            craft.x = start_x + along*math.sin(heading)
            craft.z = start_z + along*math.cos(heading)
            craft.heading,craft.speed = heading,47 if index<120 else 10
        else:
            angle=index*math.tau/90
            craft.x=start_x+520*math.sin(angle)
            craft.z=start_z+520*math.cos(angle)
            craft.heading,craft.speed=math.pi/2+angle,38
        craft.altitude = view.terrain_height(craft.x,craft.z)+65
        craft.throttle,craft.roll_state = .8,'airborne'
        view.camera = craft.x,craft.z,craft.heading,-.07
        before = time.monotonic()
        rect = draw_scene(view,ctx)
        if rect:
            published.append(view.neighborhood.loaded_key if view.neighborhood else None)
            starts.append(before)
            draws.append(time.monotonic()-before)
            for i,slot in enumerate((109,110)):
                patch=view.elevation.tiles.get(slot)
                survey_frames[i]+=bool(patch and getattr(patch[3],'offsets',None))
        if len(draws)==180:
            renderer=ctx.renderer_description
            driver=getattr(ctx.lib,"glGetString",None)
            if driver is not None:
                driver.argtypes=[ctypes.c_uint]
                driver.restype=ctypes.c_char_p
                name=driver(0x1F01)  # GL_RENDERER
                if name:renderer=name.decode(errors="replace")
            completed=list(builds)
            print(json.dumps(dict(mode=args.mode,route=args.route,frames=len(draws),renderer=renderer,
                viewport=rect[2:4],
                steady_fps=round((len(starts)-2)/(starts[-1]-starts[1]),2),
                first_draw_ms=round(draws[0]*1000,1),
                draw_ms=distribution(draws[1:]),
                frame_interval_ms=distribution([b-a for a,b in zip(starts[1:],starts[2:])]),
                between_draws_ms=distribution([b-a-d for a,b,d in zip(starts[1:],starts[2:],draws[1:])]),
                neighborhood_builds=len(completed),
                neighborhood_build_ms=distribution([seconds for seconds,_ in completed]) if completed else None,
                largest_neighborhood_vertices=max((count for _,count in completed),default=0),
                frames_with_neighborhood=sum(bool(state and state[0]) for state in published),
                neighborhood_changes=sum(a!=b for a,b in zip(published,published[1:])),
                medium_frames=survey_frames[0],fine_frames=survey_frames[1])),flush=True)
            raise SystemExit(0)
        return rect

    RainierView.draw_rainier=draw
    with tempfile.TemporaryDirectory() as state:
        sys.argv=[sys.argv[0],'--outing','seaplane','--state',state,
                  '--seconds','240','--no-local-services']
        if args.allow_software:sys.argv.append('--allow-software')
        run.main()
    raise SystemExit('Flight replay ended before 180 terrain frames')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack',required=True,type=Path)
    parser.add_argument('--route',choices=['approach','lake-orbit','downtown-orbit','waterfront'],default='approach')
    parser.add_argument('--area',default='sound')
    parser.add_argument('--mode',choices=['regional','survey'])
    parser.add_argument('--allow-software',action='store_true')
    args=parser.parse_args()
    if args.mode is None:
        for mode in ('regional','survey'):
            subprocess.run([sys.executable,__file__,*sys.argv[1:],'--mode',mode],check=True)
        return
    os.environ.update(POCKET_TERRAIN_OFFLINE='1',POCKET_TERRAIN_ON_DEMAND='0',
                      POCKET_TERRAIN_STREAM=str(int(args.mode=='survey')))
    for name,suffix in [('TERRAIN_AERIAL','aerial.vrt'),('TERRAIN_MEDIUM_DEM','medium.vrt'),
                         ('TERRAIN_FINE_DEM','fine.vrt'),('TERRAIN_SURVEY_INDEX','inventory-v2.json')]:
        source=args.pack/f'{args.area}-{suffix}'
        if source.is_file():os.environ[name]=str(source)
        elif args.mode=='survey' and name in ('TERRAIN_AERIAL','TERRAIN_MEDIUM_DEM'):parser.error(f'Missing {source}')
        else:os.environ.pop(name,None)
    replay(args)


if __name__=='__main__':
    main()
