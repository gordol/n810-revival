"""Profile a Seattle flight replay or a live SR 99 drive with offline scenery."""
import argparse
import ctypes
import gc
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import threading
from functools import wraps
from itertools import groupby

GRAPHICS = Path(__file__).resolve().parents[1] / 'graphics'


def distribution(seconds):
    ordered = sorted(value * 1000 for value in seconds)
    return {label: round(ordered[math.ceil(len(ordered)*q)-1], 1)
            for label,q in [('p50',.50),('p95',.95),('p99',.99),('max',1.)]}


class FlightTrace:
    """Wall time and calling-thread CPU time, viewable in Perfetto."""
    def __init__(self):
        self.events=[]
        self.native_installed=False
        self.collection_start=0

    def timed(self,fn,name):
        @wraps(fn)
        def measure(*args,**kwargs):
            start=time.perf_counter_ns()
            cpu=time.thread_time_ns()
            try:
                return fn(*args,**kwargs)
            finally:
                thread_ms=(time.thread_time_ns()-cpu)/1e6
                self.events.append(dict(name=name,ph='X',pid=os.getpid(),tid=threading.get_ident(),
                                        ts=start/1000,dur=(time.perf_counter_ns()-start)/1000,
                                        args=dict(thread_cpu_ms=thread_ms)))
        return measure

    def collection(self,phase,info):
        if info['generation']!=2:return
        now=time.perf_counter_ns()
        if phase=='start':
            self.collection_start=now
        elif self.collection_start:
            self.events.append(dict(name='Full Python garbage collection',ph='X',pid=os.getpid(),
                                    tid=threading.get_ident(),ts=self.collection_start/1000,
                                    dur=(now-self.collection_start)/1000,args=dict(collected=info['collected'])))
            self.collection_start=0

    def instrument_terrain(self):
        # Aerial is the requested mode. Show which fallbacks the imagery
        # workers actually used, even when a texture upload succeeded.
        from pnw import terrain,stream_ground
        for owner,name,label in ((terrain,'overview_image','Sample regional overview'),
                                 (terrain,'draw_map_patch','Paint drawn terrain'),
                                 (stream_ground,'survey_backdrop','Resolve survey backdrop'),
                                 (terrain,'installed_aerial','Read installed aerial raster')):
            setattr(owner,name,self.timed(getattr(owner,name),label))

    def instrument_renderer(self,ctx):
        native=ctx.lib.pocket_scene_rainier
        timed=self.timed(native,'Native scene draw')
        def draw(*args):
            native.argtypes=draw.argtypes
            return timed(*args)
        ctx.lib.pocket_scene_rainier=draw
        self.native_installed=True


def trace_drive(args,run,RainierView,Neighborhood):
    """Profile the full autopilot route or a minute of manual driving."""
    from gpu_scene import Context
    from pnw.traffic import Traffic
    from pnw.outings import StreetRide
    from pnw import foot_traffic,road_signals
    from pnw.road_autopilot import RouteDriver
    from pnw.vehicle_impact import StreetObstacles
    trace=FlightTrace()
    trace.instrument_terrain()
    for owner,name,label in ((RainierView,'poll','Update outing'),(Traffic,'update','Update traffic'),
            (Traffic,'driving_speed_limit','Autopilot clearance'),
            (RainierView,'prepare_flight_elevation','Request terrain'),(RainierView,'stage_relief','Stage terrain textures'),
            (RainierView,'present_flight_elevation','Publish terrain'),
            (RainierView,'present_city_tiles','Upload city tiles'),(Neighborhood,'drive','Select neighborhood'),
            (Neighborhood,'update','Build or reuse neighborhood'),(StreetObstacles,'__init__','Index scene collisions'),
            (Neighborhood,'tunnel_interior','Select tunnel interior'),(Traffic,'install_window','Install traffic routes'),
            (RainierView,'refresh_parked_cars','Refresh parked vehicles'),
            (StreetRide,'draw_minimap','Draw driving minimap'),(road_signals,'mount','Place traffic signal'),
            (foot_traffic,'neighborhood_routes','Look up pedestrian routes'),
            (Context,'present','Present GPU frame')):
        setattr(owner,name,trace.timed(getattr(owner,name),label))
    Neighborhood.prepare_drive=staticmethod(trace.timed(Neighborhood.prepare_drive,'Prepare neighborhood on worker'))
    Neighborhood.prepare_bore=staticmethod(trace.timed(Neighborhood.prepare_bore,'Prepare tunnel on worker'))
    controls=RouteDriver.controls
    speed_request={}
    def trace_controls(pilot,x,z,heading,speed,traffic_speed):
        command=controls(pilot,x,z,heading,speed,traffic_speed)
        speed_request.update(target_mps=command[1] if command else None,
                             traffic_limit_mps=traffic_speed if math.isfinite(traffic_speed) else None)
        return command
    RouteDriver.controls=trace.timed(trace_controls,'Autopilot controls')
    draw_scene=trace.timed(RainierView.draw_rainier,'Scene frame')
    viewport=None
    previous_frame=None
    intervals=[]
    active_intervals=[]
    previous_active_frame=None
    view_active=False
    worst_interval=(0,0)
    outcome=None
    exit_point=None
    def draw(view,ctx):
        nonlocal viewport,previous_frame,previous_active_frame,worst_interval,outcome,exit_point
        start=time.perf_counter_ns()
        if not trace.native_installed:trace.instrument_renderer(ctx)
        rect=draw_scene(view,ctx)
        if args.autopilot and view.travel_error:outcome=view.travel_error
        if rect:viewport=rect[2:4]
        if rect and view.road:
            road=view.road
            if args.autopilot:
                if exit_point is None and road.tunnel_drive and road.autopilot:
                    exit_point=road.route[-1]
                if exit_point and not road.autopilot and abs(road.speed)<.35 and math.dist((road.x,road.z),exit_point)<3.:
                    outcome='arrived'
            if previous_frame is not None:
                delta=start-previous_frame
                intervals.append(delta/1e9)
                if delta>worst_interval[1]-worst_interval[0]:worst_interval=(previous_frame,start)
            if view_active and not view.album and view.notebook is None:
                if previous_active_frame is not None:
                    active_intervals.append((start-previous_active_frame)/1e9)
                previous_active_frame=start
            else:previous_active_frame=None
            previous_frame=start
            trace.events.append(dict(name='Drive position',ph='i',s='t',pid=os.getpid(),tid=threading.get_ident(),
                                     ts=start/1000,args=dict(x=road.x,z=road.z,speed_mps=road.speed,
                                     deck=getattr(road.bridge_roads,'deck',None),autopilot=bool(road.autopilot),
                                     brake_pressure=road.brake_pressure,**(speed_request if road.autopilot else {}))))
        else:previous_frame=previous_active_frame=None
        return rect
    RainierView.draw_rainier=draw
    present=trace.timed(run.shared.Platform.present,'Present desktop frame')
    activity_changes=[]
    def present_drive(platform,*args,**kwargs):
        # A paused or unfocused outing can go seconds between draws while
        # the desktop still presents. Record transitions even on idle frames.
        nonlocal previous_active_frame,view_active
        app=next((v for v in platform.pixel_apps if v.name=='Rainier walk'),None)
        if app is not None and app.road:
            host=platform.host
            window=host.window('Rainier walk')
            menu=app.notebook
            activity=dict(focused=host.focus==window.name,visible=host.shown(window) and not window.rolled,
                          menu=type(menu).__name__ if menu is not None else None,album=bool(app.album))
            view_active=activity['focused'] and activity['visible'] and menu is None and not app.album
            if not activity_changes or activity!=activity_changes[-1]['args']:
                event=dict(name='Driving view state',ph='i',s='t',pid=os.getpid(),tid=threading.get_ident(),
                           ts=time.perf_counter_ns()/1000,args=activity)
                activity_changes.append(event)
                trace.events.append(event)
        else:view_active=False
        if not view_active:previous_active_frame=None
        result=present(platform,*args,**kwargs)
        if outcome is not None:platform.closed=True
        return result
    run.shared.Platform.present=present_drive
    with tempfile.TemporaryDirectory() as state:
        sys.argv=[sys.argv[0],'--outing',args.route,'--state',state,'--no-local-services']
        if not args.autopilot:sys.argv.extend(['--seconds','60'])
        if args.allow_software:sys.argv.append('--allow-software')
        if args.autopilot:sys.argv.append('--autopilot')
        gc.callbacks.append(trace.collection)
        try:run.main()
        finally:
            gc.callbacks.remove(trace.collection)
            events=trace.events.copy()
            status=outcome or ('interrupted' if args.autopilot else 'ended')
            last=next((e['args'] for e in reversed(events) if e['name']=='Drive position'),None)
            remaining=math.dist((last['x'],last['z']),exit_point) if last and exit_point else None
            samples=[e['args']['speed_mps'] for e in events if e['name']=='Drive position']
            start,end=(v/1000 for v in worst_interval)
            # Report nested spans individually. A parent includes its children.
            spans=[]
            for event in events:
                if event['ph']!='X' or event['tid']!=threading.get_ident():continue
                overlap=min(end,event['ts']+event['dur'])-max(start,event['ts'])
                if overlap>0:spans.append((overlap,event['name']))
            longest=sorted(spans,reverse=True)[:5]
            before=[e for e in activity_changes if e['ts']<=start]
            states=[*before[-1:],*(e for e in activity_changes if start<e['ts']<end)]
            updates=sum(e['name']=='Update outing' and start<=e['ts']<end for e in events)
            drive=dict(route=args.route,outcome=status,drive_seconds=round(sum(intervals),1),
                      active_drive_frame_interval_ms=distribution(active_intervals) if active_intervals else None,
                      active_drive_frames_over_50_ms=sum(t>.050 for t in active_intervals),
                      peak_mph=round(max(samples,default=0.)/.44704,1),
                      worst_frame_start_us=start,worst_frame_updates=updates,
                      worst_frame_view_states=[dict(offset_ms=round(max(0.,e['ts']-start)/1000,1),
                                                    **e['args']) for e in states],
                      worst_frame_spans_ms=[(label,round(us/1000,1)) for us,label in longest],
                      distance_to_exit_m=round(remaining,1) if remaining is not None else None)
            args.trace.write_text(json.dumps({'traceEvents':events,'drive':drive}))
            native=[event['dur']/1e6 for event in events if event['name']=='Native scene draw']
            print(json.dumps(dict(**drive,viewport=viewport,frames=len(native),trace=str(args.trace),
                                  drive_frame_interval_ms=distribution(intervals) if intervals else None,
                                  drive_frames_over_50_ms=sum(t>.050 for t in intervals),
                                  native_draw_ms=distribution(native) if native else None)),flush=True)
        if args.autopilot and outcome!='arrived':raise SystemExit(outcome or 'Drive ended before the exit')


def landmark_tour():
    """Repeatable Seattle scenery stress route. Distances are metres per frame."""
    from pnw.terrain import location
    points=[]
    def leg(label,target,step=25):
        start=points[-1][1] if points else target
        count=max(1,math.ceil(math.dist(start,target)/step))
        for i in range(1,count+1):
            position=tuple(a+(b-a)*i/count for a,b in zip(start,target))
            points.append((label,position))
    def place(label,lat,lon,step=25):
        leg(label,location('sound',lat,lon),step)
    place('Lake Union',47.6294,-122.3387)
    place('Downtown',47.616,-122.337)
    place('Downtown blocks',47.6108,-122.335)
    place('Belltown',47.616,-122.346)
    from pnw.seattle_places import places
    needle=places()['Space Needle']
    for lap in range(2):
        for i in range(49):
            angle=i*math.tau/48
            leg(f'Needle lap {lap+1}',(needle[0]+170*math.sin(angle),needle[1]-170*math.cos(angle)))
    place('Pike Place',47.6096,-122.3423)
    place('Colman Dock ferry',47.6022,-122.3387)
    place('Lumen Field',47.5952,-122.3316)
    place('Stadium district',47.5916,-122.333)
    place('I-90',47.5904,-122.3002,35)
    place('Lake Washington',47.5904,-122.257,35)
    place('Lake Washington north',47.650,-122.259,35)
    place('Montlake',47.6477,-122.3054,35)
    place('Lake Union return',47.647,-122.338,35)
    place('Ballard',47.669,-122.385,35)
    return points,needle


def replay(args):
    sys.path.insert(0,str(GRAPHICS))
    if os.environ.get("POCKET_TERMUX")=="1":
        from termux_display import configure_zink,ensure_display
        ensure_display()
        configure_zink()
    import run
    from pnw.scene import RainierView
    from pnw.terrain import location
    from pnw.regional_scenery import Neighborhood,database_path

    if args.route=='market-replay':
        from profile_street import replay_market
        return replay_market(args.allow_software)
    if args.route.startswith('sr99-'):
        return trace_drive(args,run,RainierView,Neighborhood)
    tour,needle=landmark_tour() if args.route=='landmark-tour' else ([],None)
    highway=args.route=='tacoma-i5'
    if highway:
        from pnw.seattle_places import corridor_path,corridor_sample
        end=corridor_path()[1][-1]
        tour=[('I-5 south',corridor_sample(min(i*32,end),0)[:2]) for i in range(math.ceil(end/32)+1)]
    from flight_worker_comparison import WorkerComparison
    center={'tacoma-i5':(47.608845,-122.340002),'approach':(47.6398,-122.3512),'lake-orbit':(47.636,-122.338),'downtown-orbit':(47.618,-122.337),'waterfront':(47.602,-122.335),'landmark-tour':(47.6294,-122.3387)}[args.route]
    start_x,start_z = location('sound',*center)
    comparison=WorkerComparison((math.floor(start_x/512),math.floor(start_z/512),True)) if args.compare_workers else None
    frame_count=comparison.frame_count if comparison else len(tour) or 180
    orbit=args.route in ('lake-orbit','downtown-orbit')
    orbit_steps=max(2,round(90*args.orbit_radius/520)) if orbit else 0
    if orbit:frame_count=2*orbit_steps
    heading = math.radians(169 if args.route=='waterfront' else 135)
    trace=FlightTrace() if args.trace else None
    draw_scene = RainierView.draw_rainier
    if trace:
        trace.instrument_terrain()
        from gpu_scene import Context
        Platform=run.shared.Platform
        draw_scene=trace.timed(draw_scene,'Scene frame')
        RainierView.poll=trace.timed(RainierView.poll,'Update outing')
        Platform.present=trace.timed(Platform.present,'Present desktop frame')
        Context.present=trace.timed(Context.present,'Present GPU frame')
        for name in ('prepare_flight_elevation','stage_relief','present_flight_elevation','present_city_tiles','step_traffic'):
            setattr(RainierView,name,trace.timed(getattr(RainierView,name),name))
        Neighborhood.drive=trace.timed(Neighborhood.drive,'Select neighborhood')
    draws,starts = [],[]
    survey_frames = [0,0]
    baked_flight_frames=0
    coverage=[]
    orbit_start=None
    orbit_laps=[]
    probes=[(start_x,start_z)]+[(start_x+args.orbit_radius*math.sin(a*math.tau/8),
                                start_z+args.orbit_radius*math.cos(a*math.tau/8)) for a in range(8)]
    previous_elevation=None
    previous_medium=None
    medium_publications=height_changes=0
    max_height_change=0.
    worst_road_change=None

    reactivated_tiles=0
    tile_uploads=tile_reuses=upload_vertices=resident_vertices=residual_vertices=0
    cell_builds=0
    build_cell=Neighborhood.update
    def count_cell(*args,**kwargs):
        nonlocal cell_builds
        if kwargs.get('flight_local') is not None:cell_builds+=1
        return build_cell(*args,**kwargs)
    Neighborhood.update=count_cell
    builds=[]
    published=[]
    prepare=Neighborhood.prepare_drive
    def prepare_neighborhood(*args,**kwargs):
        start=time.monotonic()
        snapshot=prepare(*args,**kwargs)
        if snapshot is not None:builds.append((time.monotonic()-start,(len(snapshot[0])+sum(map(len,snapshot[2]["render_tiles"])))//7))
        return snapshot
    if trace:prepare_neighborhood=trace.timed(prepare_neighborhood,'Prepare neighborhood on worker')
    Neighborhood.prepare_drive=staticmethod(prepare_neighborhood)

    def draw(view,ctx):
        if not view.glider or not view.world or view.outing!='seaplane':
            return draw_scene(view,ctx)
        nonlocal reactivated_tiles,tile_uploads,tile_reuses,upload_vertices,resident_vertices,residual_vertices
        nonlocal orbit_start,previous_elevation,previous_medium,medium_publications,height_changes,max_height_change
        nonlocal worst_road_change,baked_flight_frames
        index = len(draws)
        # The approach slows in the final section to exercise the 1 m window.
        along = min(index,120)*12 + max(0,index-120)
        craft = view.glider
        if comparison:
            craft.x,craft.z=start_x,start_z
            craft.heading,craft.speed=heading,0
        elif tour:
            label,(craft.x,craft.z)=tour[index]
            target=tour[min(index+1,len(tour)-1)][1]
            if label.startswith('Needle lap'):target=needle
            craft.heading=math.atan2(target[0]-craft.x,target[1]-craft.z)
            craft.speed=40
        elif args.route in ('approach','waterfront'):
            craft.x = start_x + along*math.sin(heading)
            craft.z = start_z + along*math.cos(heading)
            craft.heading,craft.speed = heading,47 if index<120 else 10
        else:
            angle=index*math.tau/orbit_steps
            if args.realtime:
                elapsed=0. if orbit_start is None else time.monotonic()-orbit_start
                angle=min(2*math.tau,elapsed*38/args.orbit_radius)
            craft.x=start_x+args.orbit_radius*math.sin(angle)
            craft.z=start_z+args.orbit_radius*math.cos(angle)
            craft.heading,craft.speed=math.pi/2+angle,38
        craft.altitude = 160. if tour and not highway else view.terrain_height(craft.x,craft.z)+65
        craft.throttle,craft.roll_state = .8,'airborne'
        view.camera = craft.x,craft.z,craft.heading,-.07
        if trace and index==0 and not trace.native_installed:
            trace.instrument_renderer(ctx)
        buffers=view.city_tile_buffers
        prior=view.city_tile_slots
        old_tiles=view.neighborhood.render_tiles if view.neighborhood else None
        before = time.monotonic()
        rect = draw_scene(view,ctx)
        if rect:
            if orbit:
                lap=min(1,int(angle>=math.tau))
                if lap==len(orbit_laps):
                    orbit_laps.append(dict(first=len(starts),uploads=tile_uploads,vertices=upload_vertices,
                                          cells=cell_builds,peak_gpu_bytes=0,peak_cell_bytes=0))
            if buffers is not view.city_tile_buffers:
                for serial,(_,size) in view.city_tile_buffers.items():
                    if serial not in buffers:
                        tile_uploads+=1
                        upload_vertices+=size//28
            if view.neighborhood and old_tiles is not view.neighborhood.render_tiles:
                for tile in view.neighborhood.render_tiles:
                    if tile.serial in buffers:
                        reactivated_tiles+=int(tile.serial not in prior)
                        tile_reuses+=1
                        resident_vertices+=len(tile)//7
                residual_vertices+=view.stand_count
            state=view.neighborhood.loaded_key if view.neighborhood else None
            if orbit and view.neighborhood:
                record=orbit_laps[-1]
                if prior is not view.city_tile_slots or record['first']==len(starts):
                    record['peak_gpu_bytes']=max(record['peak_gpu_bytes'],sum(size for _,size in view.city_tile_buffers.values()))
                record['peak_cell_bytes']=max(record['peak_cell_bytes'],view.neighborhood.flight_tile_meshes.bytes)
            covered=False
            if state and view.city_tile_slots:
                cx,cz,airborne=state[0]
                covered=bool(airborne and max(abs(math.floor(craft.x/512)-cx),abs(math.floor(craft.z/512)-cz))<=1)
            coverage.append(covered)
            if args.realtime and orbit_start is None:orbit_start=time.monotonic()
            if comparison:comparison.record(index,before,state,view.city_tile_slots)
            published.append(state)
            starts.append(before)
            draws.append(time.monotonic()-before)
            elevation=view.elevation
            if (orbit or highway) and elevation is not previous_elevation:
                tile=elevation.tiles.get(109)
                medium=tile[3] if tile and getattr(tile[3],'offsets',None) else None
                if medium is not previous_medium and medium is not None:
                    medium_publications+=1
                if previous_elevation is not None:
                    if highway:
                        # Compare the same road points in consecutive published surfaces.
                        # Sample the next 1.5 km so a descending hill ahead is visible.
                        from pnw.terrain import patch_corner
                        jump=0.
                        for j in range(index,min(len(tour),index+48)):
                            x,z=tour[j][1]
                            old,new=previous_elevation(x,z),elevation(x,z)
                            jump=max(jump,abs(new-old))
                            if abs(new-old)>max_height_change:
                                max_height_change=abs(new-old)
                                lon,lat=patch_corner(x,z)
                                worst_road_change=dict(frame=index+1,latitude=round(lat,6),longitude=round(lon,6),
                                    ahead_m=(j-index)*32,before_m=round(old,2),after_m=round(new,2))
                    else:jump=max(abs(elevation(x,z)-previous_elevation(x,z)) for x,z in probes)
                    max_height_change=max(max_height_change,jump)
                    height_changes+=int(jump>.1)
                previous_medium,previous_elevation=medium,elevation
            medium_tile=elevation.tiles.get(109)
            if medium_tile and medium_tile[3] is elevation.base and hasattr(elevation.base.inset,'pavement'):
                baked_flight_frames+=1
            for i,slot in enumerate((109,110)):
                patch=view.elevation.tiles.get(slot)
                survey_frames[i]+=bool(patch and getattr(patch[3],'offsets',None))
        finished=comparison.done if comparison else len(draws)==frame_count
        if args.realtime:finished=rect and len(draws)>=4 and angle>=2*math.tau
        if finished:
            renderer=ctx.renderer_description
            driver=getattr(ctx.lib,"glGetString",None)
            if driver is not None:
                driver.argtypes=[ctypes.c_uint]
                driver.restype=ctypes.c_char_p
                name=driver(0x1F01)  # GL_RENDERER
                if name:renderer=name.decode(errors="replace")
            def counter(function):
                function.argtypes=[ctypes.c_void_p]
                function.restype=ctypes.c_uint64
                return function(ctx.handle)

            if trace:
                args.trace.write_text(json.dumps({'traceEvents':trace.events.copy()}))
            if comparison:
                print(json.dumps(dict(renderer=renderer,viewport=rect[2:4],workload='fixed-camera',camera_lat_lon=center,
                    scenery_database=str(database_path()),first_resident_frame=comparison.first_resident_frame,all_frame_interval_ms=distribution([b-a for a,b in zip(starts,starts[1:])]),
                    worker_comparison=comparison.summary(distribution))),flush=True)
                raise SystemExit(0)
            completed=list(builds)
            slowest=max(range(1,len(starts)-1),key=lambda i: starts[i+1]-starts[i])
            interval=starts[slowest+1]-starts[slowest]
            orbit_stats=dict(medium_publications=medium_publications,
                orbit_ground_changes_over_10cm=height_changes,
                max_orbit_ground_change_m=round(max_height_change,3)) if orbit else {}
            if orbit:
                from pnw.regional_scenery import flight_cache_limits
                if os.name=='posix':
                    import resource
                    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    orbit_stats['peak_process_rss_mib']=round(rss/(1024**2 if sys.platform=='darwin' else 1024),1)
                orbit_stats['orbit_radius_m']=args.orbit_radius
                orbit_stats['cache_limits']=flight_cache_limits()._asdict()
                orbit_stats['laps']=[]
                end=dict(first=len(starts),uploads=tile_uploads,vertices=upload_vertices,cells=cell_builds)
                for entry,following in zip(orbit_laps,orbit_laps[1:]+[end]):
                    first,last=entry['first'],following['first']
                    timestamps=starts[max(1,first):last]
                    intervals=[b-a for a,b in zip(timestamps,timestamps[1:])]
                    orbit_stats['laps'].append(dict(frames=last-first,uploads=following['uploads']-entry['uploads'],
                        uploaded_bytes=28*(following['vertices']-entry['vertices']),cell_builds=following['cells']-entry['cells'],
                        peak_gpu_bytes=entry['peak_gpu_bytes'],peak_cell_bytes=entry['peak_cell_bytes'],
                        coverage_frames=sum(coverage[first:last]),fps=round(len(intervals)/sum(intervals),2) if intervals else None,
                        interval_ms=distribution(intervals) if intervals else None))
            if highway:orbit_stats=dict(medium_publications=medium_publications,road_updates_over_10cm=height_changes,
                max_road_change_m=round(max_height_change,3),worst_road_change=worst_road_change)
            print(json.dumps(dict(mode=args.mode,route=args.route,frames=len(draws),renderer=renderer,
                lowland_mesh="adaptive" if hasattr(getattr(view.elevation.base,"inset",None),"pavement") else "regular",
                viewport=rect[2:4],covered_ground_triangles_skipped=counter(ctx.lib.pocket_scene_skipped_ground_triangles),
                covered_photo_triangles_skipped=counter(ctx.lib.pocket_scene_skipped_photo_triangles),
                offscreen_vehicle_draws_skipped=counter(ctx.lib.pocket_scene_offscreen_vehicles),
                steady_fps=round((len(starts)-2)/(starts[-1]-starts[1]),2),
                first_draw_ms=round(draws[0]*1000,1),
                draw_ms=distribution(draws[1:]),
                frame_interval_ms=distribution([b-a for a,b in zip(starts[1:],starts[2:])]),
                between_draws_ms=distribution([b-a-d for a,b,d in zip(starts[1:],starts[2:],draws[1:])]),
                slowest_frame_interval=dict(frame=slowest+1,draw_ms=round(1000*draws[slowest],1),
                    between_draws_ms=round(1000*(interval-draws[slowest]),1)),**orbit_stats,
                route_pacing='aircraft-speed' if args.realtime else 'per-frame',
                scenery_database=str(database_path()),frames_with_local_city_coverage=sum(coverage),
                first_local_coverage_frame=coverage.index(True)+1 if any(coverage) else None,
                longest_uncovered_frames=max((sum(1 for _ in group) for loaded,group in groupby(coverage) if not loaded),default=0),
                neighborhood_builds=len(completed),cell_builds=cell_builds,
                neighborhood_build_ms=distribution([seconds for seconds,_ in completed]) if completed else None,
                largest_neighborhood_vertices=max((count for _,count in completed),default=0),
                frames_with_neighborhood=sum(bool(state and state[0]) for state in published),
                tile_uploads=tile_uploads,tile_reuses=tile_reuses,reactivated_tiles=reactivated_tiles,uploaded_tile_vertices=upload_vertices,reused_tile_vertices=resident_vertices,
                uploaded_neighborhood_vertices=residual_vertices+upload_vertices,
                neighborhood_changes=sum(a!=b for a,b in zip(published,published[1:])),
                baked_flight_photo_frames=baked_flight_frames,baked_road_paint_triangles=(view.world[3]-view.world[6])//3,
                medium_frames=survey_frames[0],fine_frames=survey_frames[1])),flush=True)
            raise SystemExit(0)
        return rect

    RainierView.draw_rainier=draw
    with tempfile.TemporaryDirectory() as state:
        sys.argv=[sys.argv[0],'--outing','seaplane','--state',state,
                  '--seconds',str(max(240,frame_count*2)),'--no-local-services']
        if args.allow_software:sys.argv.append('--allow-software')
        if trace:gc.callbacks.append(trace.collection)
        try:run.main()
        finally:
            if trace:gc.callbacks.remove(trace.collection)
            if comparison:comparison.close()
    raise SystemExit('Flight replay ended before the route finished')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pack',required=True,type=Path)
    parser.add_argument('--route',choices=['market-replay','approach','lake-orbit','downtown-orbit','waterfront','landmark-tour','tacoma-i5','sr99-northbound','sr99-southbound'],default='approach')
    parser.add_argument('--autopilot',action='store_true',help='Engage the regular driving autopilot for an SR 99 trace')
    parser.add_argument('--area',default='sound')
    parser.add_argument('--mode',choices=['regional','survey'])
    parser.add_argument('--allow-software',action='store_true')
    parser.add_argument('--trace',type=Path,help='write a Perfetto trace of the render thread and scenery worker (choose one --mode)')
    parser.add_argument('--orbit-radius',type=int,default=520,metavar='METRES',help='radius of the two lake or downtown laps (default 520 m)')
    parser.add_argument('--realtime',action='store_true',help='fly two orbit laps at 38 m/s using elapsed time')
    parser.add_argument('--compare-workers',action='store_true',help='hold the approach camera still and compare idle, threaded and separate-process scenery preparation')
    args=parser.parse_args()
    if args.route=='market-replay' and args.trace:parser.error('market-replay reports frame intervals without tracing')
    if args.autopilot and not args.route.startswith('sr99-'):
        parser.error('--autopilot requires an SR 99 route')
    if args.route.startswith('sr99-') and not args.trace:
        parser.error('an interactive SR 99 drive requires --trace PATH and --mode')
    if args.orbit_radius<=0:
        parser.error('--orbit-radius must be positive')
    if args.orbit_radius!=520 and args.route not in ('downtown-orbit','lake-orbit'):
        parser.error('--orbit-radius requires --route downtown-orbit or lake-orbit')
    if args.realtime and args.route not in ('downtown-orbit','lake-orbit'):
        parser.error('--realtime requires --route downtown-orbit or lake-orbit')
    if args.compare_workers and (args.mode!='regional' or args.route!='approach'):
        parser.error('--compare-workers requires --mode regional and --route approach')
    if args.trace and not args.mode:parser.error('--trace requires --mode regional or --mode survey')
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
