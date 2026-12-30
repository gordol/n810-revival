#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Full Pocket model, direct native pixel rendering and an SDL window."""
import argparse,importlib.util,json,math,signal,sys,time,ctypes as C,os
from pathlib import Path
DEVELOPMENT = True  # Removed by the release exporter.
HERE=Path(__file__).resolve().parent
CONFIG=json.loads((HERE.parent/'build/graphics/frontend.json').read_text())
# Exported runtimes carry relocatable paths; developer builds may use absolutes.
CONFIG={key:str(HERE.parent/value) if isinstance(value,str) and not Path(value).is_absolute() else value for key,value in CONFIG.items()}
sys.path.insert(0,CONFIG['graphics_path']);sys.path.insert(0,str(HERE.parent/'shell'))

from platform_window import Window
from explore_controls import ExploreControls
spec=importlib.util.spec_from_file_location('graphical_platform',Path(CONFIG['graphics_path'])/'full.py')
shared=importlib.util.module_from_spec(spec);spec.loader.exec_module(shared)

class DesktopWindow(Window):
    """Full desktop keyboard semantics; Escape is app input, not window close."""
    def active_room(self):
        platform=getattr(self,'platform',None)
        return next((room for room in platform.pixel_apps if getattr(room,'input_role',None)=='first-person' and room._active()),None) if platform else None
    def active_pointer(self):
        platform=getattr(self,'platform',None)
        return next((app for app in platform.pixel_apps if getattr(app,'input_role',None) in ('first-person','game') and app._active()),None) if platform else None
    def release_capture(self):
        target=getattr(self,'captured_target',None)
        if target is not None:
            release=getattr(target,'release_pointer',None)
            if release:release()
            if getattr(target,'input_role',None)=='first-person':self.controls_for(target).clear(time.monotonic())
        if self.captured:self.capture(False)
        self.captured_target=None
    def controls_for(self,room):
        if not hasattr(self,'controls'):self.controls={}
        if room not in self.controls:self.controls[room]=ExploreControls(time.monotonic())
        return self.controls[room]
    def forget_view(self,view):
        if getattr(self,'captured_target',None) is view:self.release_capture()
        control=getattr(self,'controls',{}).pop(view,None)
        if control is not None:control.clear(time.monotonic())
    def controller_scene(self):
        host=getattr(getattr(self,'platform',None),'host',None)
        if not host or host.launcher_lines:return None
        form=getattr(host,'app_forms',{}).get(host.focus)
        form=getattr(form,'owner',form)
        scene=getattr(form,'pixel_scene',None)
        if hasattr(scene,'controller_button') and not scene.album and form._active():return scene
        return None

    def events(self):
        raw=(C.c_int*6)()
        names={1073741904:'left',1073741903:'right',1073741906:'up',1073741905:'down',
            1073741898:'home',1073741901:'end',1073741899:'pageup',1073741902:'pagedown',
            1073741882:'help',1073741883:'f2',1073741884:'f3',1073741885:'f4',
            1073741886:'f5',1073741887:'f6',8:'\x7f',13:'\r',9:'\t',27:'\x1b'}
        from terminal_keys import legacy
        if self.captured and getattr(self,'captured_target',None) is not self.active_pointer():self.release_capture()
        while self.lib.pocket_window_event(raw):
            kind,x,y,button,up,repeat=raw
            room=self.active_room();target=self.active_pointer()
            if self.captured and getattr(self,'captured_target',None) is not target:self.release_capture()
            if kind==1:yield {'action':'quit'}
            elif kind in (10,12):
                if kind==10 and x==4 and self.lib.pocket_window_flight_rudder()>0:
                    if getattr(self,'pad_pointer',False) and self.pad_pressed:
                        yield dict(action='pointer',x=int(self.pad_x),y=int(self.pad_y),button=0,released=True)
                    self.release_capture()
                    self.pad_pointer=not getattr(self,'pad_pointer',False)
                    self.pad_pressed=False
                    self.pad_x,self.pad_y=(size/2 for size in self.canvas_size)
                    self.lib.pocket_window_pad_cursor(int(self.pad_x),int(self.pad_y))
                    self.pad_time=time.monotonic()
                    yield {'action':'cancel-input'}
                    continue
                if getattr(self,'pad_pointer',False):
                    if x==0:
                        self.pad_pressed=kind==10
                        yield dict(action='pointer',x=int(self.pad_x),y=int(self.pad_y),button=0,released=not self.pad_pressed)
                    elif kind==10 and x in (11,12):
                        yield dict(action='pointer',x=int(self.pad_x),y=int(self.pad_y),button=64 if x==11 else 65,released=False)
                    elif kind==10 and x==1:
                        yield dict(action='key',key='\x1b',released=False)
                        yield dict(action='key',key='\x1b',released=True)
                    continue
                if kind==12:continue
                scene=self.controller_scene()
                if scene:scene.controller_button(x)
                else:
                    key={0:'\r',1:'\x1b',11:'up',12:'down',13:'left',14:'right'}.get(x)
                    if key:
                        yield dict(action='key',key=key,released=False)
                        yield dict(action='key',key=key,released=True)
            elif kind in (2,9):
                if not self.captured and (repeat or target is None):
                    host=self.platform.host
                    registered=getattr(host,'app_forms',{}).get(getattr(host,'focus',None))
                    form=getattr(registered,'owner',registered)
                    if hasattr(form,'world_touch') and not host.launcher_lines and form._active():
                        wx,wy,ww,wh=host.bounds(host.window(form.name))
                        ox,oy=host.origin
                        if form.world_touch(repeat,x/8-wx-ox-1,y/16-wy-oy-1,ww-2,wh-3,button,bool(up)):
                            continue
                if kind==9:continue
                if repeat:
                    yield dict(action='pointer',x=x,y=y,button=button,released=bool(up))
                    continue
                if self.captured:
                    if target is not None and hasattr(target,'pointer_button'):target.pointer_button(button,bool(up))
                    elif room and button==0 and not up:
                        room.lib.pocket_game_fire.argtypes=[C.c_float]*5
                        room.lib.pocket_game_fire(room.x,room.eye_height,room.z,room.yaw,room.pitch);room.pixel_dirty=True
                elif target is not None and button==0 and not up:
                    wx,wy,ww,wh=self.platform.host.bounds(self.platform.host.window(target.name));ox,oy=self.platform.host.origin
                    if (wx+ox+1)*8<=x<(wx+ox+ww-1)*8 and (wy+oy+1)*16<=y<(wy+oy+wh-1)*16:
                        self.capture(True);self.captured_target=target
                    else:yield dict(action='pointer',x=x,y=y,button=button,released=False)
                else:yield dict(action='pointer',x=x,y=y,button=button,released=bool(up))
            elif kind==3:
                motion={1073742049:'shift-left',1073742053:'shift-right',32:'space',1073741904:'left',1073741903:'right',1073741906:'up',1073741905:'down'}
                motion_key=motion.get(x,chr(x) if 32<=x<127 else '')
                walking=self.controller_scene() if motion_key in ('space','shift-left','shift-right','w','a','s','d') else None
                if walking and hasattr(walking,'shift_keys') and not (walking.road or walking.glider or walking.bike or walking.notebook):
                    if motion_key=='space' and walking.on_city_foot():
                        if not up and not repeat:walking.jump()
                        continue
                    if motion_key.startswith('shift-'):
                        if up:walking.shift_keys.discard(motion_key)
                        else:walking.shift_keys.add(motion_key)
                        continue
                    button &= ~3
                if x==27 and not up and self.captured:
                    self.release_capture()
                    continue
                if room and x==ord('g') and not up and not repeat:
                    self.game_enabled=not getattr(self,'game_enabled',False);room.lib.pocket_game_enable(int(self.game_enabled));room.pixel_dirty=True;continue
                if room and x==ord('r') and not up and not repeat:
                    room.lib.pocket_game_reset();room.pixel_dirty=True;continue
                if room and not repeat and self.controls_for(room).key(motion_key,bool(up),time.monotonic(),room):continue
                key=names.get(x,chr(x) if 32<=x<127 else None)
                if key is not None:
                    mods=(1 if button&3 else 0)|(2 if button&768 else 0)|(4 if button&192 else 0)|(8 if button&3072 else 0)
                    if mods&1 and len(key)==1 and 32<=ord(key)<127:
                        shifted=dict(zip('`1234567890-=[]\\;\',./','~!@#$%^&*()_+{}|:"<>?'))
                        key=shifted.get(key,key.upper());mods &= ~1
                    yield dict(action='key',key=legacy(key,mods),released=bool(up))
            elif kind==4:yield {'action':'redraw'}
            elif kind==5:
                if target is not None and self.captured:
                    if hasattr(target,'pointer_motion'):target.pointer_motion(x,y)
                    elif room:self.controls_for(room).look(x,y,room)
            elif kind==6:
                self.pad_pointer=self.pad_pressed=False
                self.release_capture()
                for control in getattr(self,'controls',{}).values():control.clear(time.monotonic())
                yield {'action':'cancel-input'}
            elif kind==8:yield dict(action='resize',width=x,height=y)
        scene=self.controller_scene()
        if getattr(self,'pad_pointer',False):
            scene=None
            axes=(C.c_int*4)()
            self.lib.pocket_window_pad_sticks(axes)
            now=time.monotonic()
            dt=min(.08,now-self.pad_time)
            self.pad_time=now
            width,height=self.canvas_size
            def travel(value):
                strength=max(0.,(abs(value)/32768.-.15)/.85)
                return math.copysign(strength**2,value)*dt*max(width,height)
            position=(max(0,min(width-1,self.pad_x+travel(axes[0]))),
                      max(0,min(height-1,self.pad_y+travel(axes[1]))))
            if position!=(self.pad_x,self.pad_y):
                self.pad_x,self.pad_y=position
                self.lib.pocket_window_pad_cursor(int(self.pad_x),int(self.pad_y))
                if self.pad_pressed:
                    yield dict(action='pointer',x=int(self.pad_x),y=int(self.pad_y),button=32,released=False)
        if scene and scene.notebook:scene=None
        previous=getattr(self,'pad_scene',None)
        if previous is not None and previous is not scene:
            previous.pad_sticks=(0.,0.,0.,0.)
            if previous.glider:previous.glider.cancel_input()
        self.pad_scene=scene
        if scene:
            axes=(C.c_int*4)()
            self.lib.pocket_window_pad_sticks(axes)
            scene.pad_sticks=tuple(math.copysign(max(0.,abs(v/32768.)-.18)/.82,v) for v in axes)
            if getattr(scene,'southpaw',False):scene.pad_sticks=scene.pad_sticks[2:]+scene.pad_sticks[:2]
            if scene.road:
                trigger=self.lib.pocket_window_flight_throttle()/32767.
                if abs(trigger)>.015:
                    scene.pad_sticks=(scene.pad_sticks[0],-trigger,*scene.pad_sticks[2:])
            if scene.glider:
                dpad=self.lib.pocket_window_flight_dpad()
                scene.glider.stick=scene.pad_sticks[0]
                scene.glider.pitch_stick=-scene.pad_sticks[1]
                if getattr(scene.glider,'aircraft',None):
                    scene.glider.roll_gain=scene.roll_gain
                    scene.glider.pitch_stick=scene.pad_sticks[1]*scene.pitch_sign
                    if scene.glider.menu:
                        scene.glider.stick=scene.glider.pitch_stick=0.
                        scene.glider.rudder=scene.glider.throttle_rate=0.
                        scene.glider.look=(0.,0.)
                        return
                    scene.glider.look=(dpad or max(-1.,min(1.,scene.pad_sticks[2]*scene.look_gain)),max(-1.,min(1.,scene.pad_sticks[3]*scene.look_gain)))
                    scene.glider.rudder=self.lib.pocket_window_flight_rudder()
                    rate=self.lib.pocket_window_flight_throttle()/32767.
                    scene.glider.throttle_rate=rate if abs(rate)>.035 else 0.
                elif scene.outing=='helicopter':
                    scene.glider.look=tuple(axis*scene.look_gain for axis in scene.pad_sticks[2:])
                    lift=self.lib.pocket_window_flight_throttle()/32767.
                    scene.glider.collective=lift if abs(lift)>.035 else 0.
                    scene.glider.strafe=scene.pad_sticks[0]
                    scene.glider.stick=dpad or self.lib.pocket_window_flight_rudder()
                elif dpad:scene.glider.stick=dpad

def main():
    from pnw.terrain import use_installed_pack
    use_installed_pack()
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument('--state',type=Path,default=Path.home()/'.local/state/current-world/graphics')
    from pnw.neighborhood_visits import VISITS
    destination=p.add_mutually_exclusive_group()
    destination.add_argument('--terrain-pack',type=Path,help='Walk a local elevation pack directory containing elevation.json')
    destination.add_argument('--outing',choices=(*VISITS,'hoh','sr99-northbound','sr99-southbound','mountain-drive','olympic-drive','colman-car','pier50-bicycle','tahlequah-ferry','ferry','bremerton-ferry','vashon-ferry','southworth-vashon','bremerton-fast','vashon-water-taxi','atv','dirt-bike','dune-buggy','golf-cart','moped','pickup','electric','motorbike','kayak','agua-kayak','canoe','seaplane','helicopter','hospital-helicopter','boat','speedboat','yacht','sailboat','jet-ski','sounder','cascades','link','tline','jet','thun','hangar','scuba','market','bakery','gum','car','sports-car','scooter','motorcycle','bicycle','tacoma-car','tacoma-motorcycle','tacoma-bicycle'),help='Open directly at a regional destination or in a vehicle')
    from pnw.planned_trip import PlannedTrip,trip_rate
    from pnw.weather import SEASONS,WEATHER
    p.add_argument('--road-trip',type=Path,help='Drive an offline itinerary on autopilot')
    p.add_argument('--trip-rate',type=trip_rate,default=1.,metavar='MULTIPLIER',help='Target simulation speed, e.g. 7.5 or 30')
    p.add_argument('--season',choices=SEASONS)
    p.add_argument('--weather',choices=WEATHER)
    p.add_argument('--autopilot',action='store_true',help='Drive the selected SR 99 outing to its exit')
    p.add_argument('--tow-test',action='store_true',help='Drive the tow truck, back up to hook a sedan, then follow SR 99')
    p.add_argument('--explore',action='store_true',help='Open Rainier Walk and Northwest outings at startup')
    p.add_argument('--mobile-shell',action='store_true')
    p.add_argument('--ui-scale',type=int,choices=(1,2,3,4),default=2 if os.environ.get('POCKET_TERMUX')=='1' else 1,help='Scale desktop pixels and pointer targets together')
    p.add_argument('--seconds',type=float)
    if DEVELOPMENT:
        p.add_argument('--actions',type=Path)
    if DEVELOPMENT:
        p.add_argument('--output',type=Path);p.add_argument('--report',type=Path)
    if DEVELOPMENT:
        p.add_argument('--resize-check',action='store_true',help='exercise actual OS window-size events')
    p.add_argument('--font-mode',choices=('console','crisp','smooth'),default=os.environ.get('POCKET_GUI_FONT','smooth' if sys.platform=='darwin' else 'console'))
    p.add_argument('--effect-backend',choices=('gpu','cpu'),default='gpu' if sys.platform=='darwin' and __import__('platform').machine()=='arm64' else 'cpu')
    p.add_argument('--allow-software',action='store_true',help='explicit software-GL test mode; not GPU performance evidence')
    p.add_argument('--headless',action='store_true',help='GPU verification without the presentation window')
    p.set_defaults(actions=None,output=None,report=None,resize_check=False)
    args,extra=p.parse_known_args()
    if args.terrain_pack:
        if not (args.terrain_pack/'elevation.json').is_file():p.error('Terrain pack needs elevation.json')
        args.outing='terrain-pack'
    trip=None
    if args.road_trip:
        if args.outing not in (None,'car','sports-car') or args.autopilot or args.tow_test:
            p.error('--road-trip requires the car or sports-car outing')
        args.outing=args.outing or 'car'
        try:trip=PlannedTrip.read(args.road_trip,args.trip_rate)
        except (OSError,ValueError,KeyError,TypeError) as error:p.error(str(error))
    if args.tow_test:args.autopilot=True
    if args.autopilot and args.outing not in ('sr99-northbound','sr99-southbound'):
        p.error('--autopilot requires an SR 99 driving outing')
    state=args.state;state.mkdir(parents=True,exist_ok=True)
    window=None if args.headless else DesktopWindow(CONFIG['display_library'],mobile=args.mobile_shell)
    actions=json.loads(args.actions.read_text()) if args.actions else ()
    platform=shared.Platform(CONFIG['font'],CONFIG['gpu_library'],window,output=args.output,actions=actions,require_gpu=not args.allow_software,font_mode=args.font_mode,diagnostics=args.report is not None,ui_scale=args.ui_scale,mobile=args.mobile_shell)
    restore_effects=None
    if args.effect_backend=='gpu':
        try:import mlx.core
        except ImportError:raise SystemExit('GPU effects require requirements-graphics-macos.txt; install it or explicitly choose --effect-backend cpu.')
        effect_root=HERE/'effects'
        spec_provider=importlib.util.spec_from_file_location('graphical_gpu_effects',effect_root/'provider.py')
        provider_module=importlib.util.module_from_spec(spec_provider);spec_provider.loader.exec_module(provider_module)
        gpu_effects=provider_module.Provider();restore_effects=gpu_effects.install(platform)
    platform.state_directory=state
    if window:window.platform=platform
    start=time.monotonic();base_events=platform.events;resize_stage=0
    open_explorer=args.explore or args.outing
    def events():
        nonlocal resize_stage,open_explorer
        if open_explorer and platform.frames:
            open_explorer=False
            platform.registry.open('rainier-walk')
            if args.outing:
                view=next((v for v in platform.pixel_apps if v.name=='Rainier walk'),None)
                if view is None:raise SystemExit('Direct outings require the OpenGL renderer. Start with make gui or set SDL_RENDER_DRIVER=opengl.')
                view.start_outing(args.outing,autopilot=args.autopilot,tow_test=args.tow_test,pack=args.terrain_pack,trip=trip,rate=args.trip_rate)
                if args.season:view.season=SEASONS.index(args.season)
                if args.weather:view.weather=WEATHER.index(args.weather)
        if window:
            for room,control in list(getattr(window,'controls',{}).items()):
                control.advance(time.monotonic(),room);room.set_eye_height(340.+control.height)
                if not room._active() and window.captured:window.capture(False)
            if DEVELOPMENT and (args.resize_check and time.monotonic()-start>1+resize_stage and resize_stage<3):
                sizes=((1728,992),(640,448),(1728,992));w,h=sizes[resize_stage]
                window.lib.pocket_window_set_size.argtypes=[C.c_void_p,C.c_int,C.c_int]
                window.lib.pocket_window_set_size(window.handle,w,h);resize_stage+=1
        if args.seconds and time.monotonic()-start>=args.seconds:platform.closed=True
        return base_events()
    platform.events=events
    previous={}
    def stop(*unused):platform.closed=True
    for sig in (signal.SIGTERM,signal.SIGINT):previous[sig]=signal.signal(sig,stop)
    try:
        platform.run(['--shell','--session',str(state/('mobile.json' if args.mobile_shell else 'desktop.json')),'--app-state',str(state),
            '--station-db',str(state/'directory.sqlite3'),'--native',CONFIG['native_library'],
            *(['--mobile-shell'] if args.mobile_shell else []),
            *([] if os.environ.get('POCKET_TERMUX') == '1' else ['--no-local-services']),*extra])
    finally:
        platform.report.update(renderer=platform.report.get('renderer'),software_allowed=args.allow_software,platform=sys.platform,desktop_pty=False,desktop_ansi=False,desktop_cells=platform.size)
        platform.close()
        if restore_effects:restore_effects()
        if DEVELOPMENT and (args.report):args.report.write_text(json.dumps(platform.report,indent=2)+'\n')
        if DEVELOPMENT and (args.report or args.headless):print(json.dumps({key:platform.report.get(key) for key in ('frames','focus','opened','native','desktop_ansi','desktop_pty','desktop_cells')}),flush=True)
        for sig,handler in previous.items():signal.signal(sig,handler)
if __name__=='__main__':main()
