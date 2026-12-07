"""Replay the Market street drive at the same positions across game revisions."""
import bisect
import json
import math
import sys
import tempfile
import time


def replay_market(allow_software=False):
    import run
    from pnw.scene import RainierView
    from profile_flight import distribution

    draw_scene=RainierView.draw_rainier
    positions=[]
    intervals=[]
    frame=0
    previous=None
    viewport=None

    def draw(view,ctx):
        nonlocal frame,previous,viewport
        if view.road and view.traffic_bridges and not view.travel_job:
            if not positions:
                route=view.road.route
                stations=[0.]
                for a,b in zip(route,route[1:]):
                    stations.append(stations[-1]+math.dist(a,b))
                if stations[-1]<145:raise ValueError('The Market route is too short for this replay')
                for metre in range(146):
                    i=min(len(route)-2,bisect.bisect_right(stations,metre)-1)
                    a,b=route[i:i+2]
                    t=(metre-stations[i])/(stations[i+1]-stations[i])
                    x,z=(a[j]+t*(b[j]-a[j]) for j in (0,1))
                    positions.append((x,z,math.atan2(b[0]-a[0],b[1]-a[1])))
            x,z,yaw=positions[frame]
            view.road.x,view.road.z=x,z
            view.road.heading=view.road.chase_heading=yaw
            view.camera=(x,z,yaw,0.)
            now=time.perf_counter()
            if frame>25:intervals.append(now-previous)
            previous=now
            frame+=1
        rect=draw_scene(view,ctx)
        if rect:viewport=rect[2:4]
        return rect

    present=run.shared.Platform.present
    def present_frame(platform,*args,**kwargs):
        result=present(platform,*args,**kwargs)
        if positions and frame==len(positions):platform.closed=True
        return result

    RainierView.draw_rainier=draw
    run.shared.Platform.present=present_frame
    try:
        with tempfile.TemporaryDirectory() as state:
            sys.argv=[sys.argv[0],'--outing','car','--state',state,'--seconds','220','--no-local-services']
            if allow_software:sys.argv.append('--allow-software')
            run.main()
    finally:
        RainierView.draw_rainier=draw_scene
        run.shared.Platform.present=present
    if len(intervals)!=120:raise SystemExit('Street replay ended early')
    print(json.dumps(dict(route='market-replay',viewport=viewport,frames=len(intervals),
                          drive_frame_interval_ms=distribution(intervals),
                          drive_frames_over_100_ms=sum(t>.1 for t in intervals))))
