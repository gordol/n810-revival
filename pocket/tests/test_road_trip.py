"""Planned trips drive in traffic on the same clock as the rest of the scene."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

pocket = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(pocket/'tests'), str(pocket/'graphics'), str(pocket/'shell'), str(pocket/'tools')]
from pnw.outings import StreetRide
from pnw.planned_trip import PlannedTrip
from pnw.scene import RainierView
from pnw.seattle_places import BridgeRoads
from pnw.vehicle_impact import Body


class TripTests(unittest.TestCase):
    def test_stall_snapshot_separates_merge_limits_and_wreck_recovery(self):
        from integration.road_trip import stop_snapshot
        pilot=SimpleNamespace(leg=11,lane_offset=5.4,lane_target=1.8,merge_speed=0.)
        road=SimpleNamespace(x=10.,z=10.,heading=0.,bridge_roads=None,crossing=None,autopilot=pilot)
        wreck=Body(13.,12.,0.,0.,0.,0.,1500.,2.,1.)
        traffic=SimpleNamespace(bodies={i:Body(10.,i,0.,0.,3.,0.,1500.,2.,1.) for i in range(15,60)},
                                wrecks={1:wreck},tows={1:SimpleNamespace(hauling=False,idle=6.)})
        view=SimpleNamespace(road=road,traffic=traffic)
        stop=stop_snapshot(view)
        self.assertEqual(stop["merge_limit_mps"],0.)
        self.assertEqual(len(stop["nearby"]),8)
        self.assertEqual(stop["nearby"][0]["tow_idle_s"],6.)
        self.assertEqual(stop["nearby"][0]["right_m"],3.)
        pilot.merge_speed=float("inf")
        self.assertIsNone(stop_snapshot(view)["merge_limit_mps"])
        json.dumps(stop_snapshot(view),allow_nan=False)

    def test_render_startup_and_running_stage_times_are_separate(self):
        from integration import road_trip
        frames=road_trip.FrameSample()
        view=SimpleNamespace(road=None,neighborhood=None)
        with patch.object(road_trip,'draw_stages',side_effect=[
                (0.,1800.),(0.,4.),(0.,8.)]):
            frames.record(-1.,-.98,(960,560))  # shell before first native draw
            frames.scenery(view)
            for i,ms in enumerate((2100.,12.,14.)):
                view.native_draw_ms=ms
                frames.record(i,i+.01,(960,560))
                frames.scenery(view)
        result=frames.report()
        self.assertEqual(result['first_native_draw']['stages_ms']['mirrors'],1800.)
        self.assertEqual(result['native_draw_ms']['max'],14.)
        self.assertEqual(result['native_stage_ms']['mirrors']['p50'],4.)
        self.assertEqual(result['longest_native_draw']['stages_ms']['mirrors'],8.)

    def test_gpu_budget_needs_hardware_and_complete_queries(self):
        from integration.road_trip import FrameSample, budget_failures
        frames=FrameSample()
        frames.record(0.,.01,(800,480))
        frames.record(.02,.03,(800,480))
        def probe(handle, data, size):
            self.assertEqual(size,len(data))
            data[:10]=[704,400,1,2,0,2,91,24,5_000_000,12_000_000]
            data[16]=2
            return b"Example GPU"
        probe.argtypes=None
        ctx=SimpleNamespace(handle=None,lib=SimpleNamespace(pocket_scene_rainier_gpu=probe))
        frames.sample_gpu(SimpleNamespace(context=ctx))
        report=frames.report()
        gpu=report['gpu']
        self.assertEqual(gpu['render_sizes'],{'704x400':1})
        self.assertEqual(gpu['elapsed_ms']['p95'],12.)
        self.assertEqual(gpu['samples'],2)
        self.assertEqual(gpu['direct_frames'],2)
        self.assertFalse(budget_failures(report,None,None,12.))
        self.assertIn('gpu_p95',budget_failures(report,None,None,10.))
        for key,value in [('software',True),('skipped',1),('elapsed_ms',None)]:
            bad=dict(gpu={**gpu,key:value})
            self.assertIn('gpu_p95',budget_failures(bad,None,None,20.))
        self.assertIn('gpu_p95',budget_failures({},None,None,20.))

    def test_delayed_pass_timings_do_not_count_toward_whole_frame_budget(self):
        from integration.road_trip import FrameSample
        frames=FrameSample(gpu_passes=True)
        frames.record(0.,.01,(800,480))
        frames.record(.02,.03,(800,480))
        def probe(handle,data,size):
            self.assertEqual(size,25)
            data[:11]=[704,400,1,0,0,3,91,24,1_000_000,12_000_000,4_000_000]
            data[17:20]=[5,0,6]
            return b"Example GPU"
        probe.argtypes=None
        ctx=SimpleNamespace(handle=None,lib=SimpleNamespace(pocket_scene_rainier_gpu=probe))
        frames.sample_gpu(SimpleNamespace(context=ctx))
        gpu=frames.report()['gpu']
        self.assertEqual(gpu['samples'],1)
        self.assertEqual(gpu['elapsed_ms']['p50'],12.)
        self.assertEqual(gpu['pass_ms']['city_lights']['p50'],1.)
        self.assertEqual(gpu['pass_ms']['post_effects']['p50'],4.)

    def test_optional_pacing_limits_require_measured_intervals(self):
        from integration.road_trip import budget_failures, positive_ms
        from argparse import ArgumentTypeError
        for bad in ('nan','inf','0','-1'):
            with self.assertRaises(ArgumentTypeError):
                positive_ms(bad)
        self.assertFalse(budget_failures({},None,None))
        self.assertIsNone(budget_failures({},50.,None)['p95']['measured_ms'])
        frame={'interval_ms':{'p95':33.,'max':55.}}
        self.assertFalse(budget_failures(frame,33.,55.))
        self.assertEqual(budget_failures(frame,40.,50.),
                         {'max':{'limit_ms':50.,'measured_ms':55.}})
        self.assertIn('p95',budget_failures(frame,30.,None))

    def test_frame_sample_identifies_checkout_and_live_pacing_separately_from_throughput(self):
        from integration import road_trip
        with patch.object(road_trip.subprocess, 'check_output', side_effect=FileNotFoundError):
            self.assertIsNone(road_trip.source_revision())
        frames=road_trip.FrameSample()
        frames.record(.9,1.,(800,480))
        frames.record(1.01,1.02,(800,480))
        frames.record(1.03,1.05,(800,480))
        report=frames.report(SimpleNamespace(outing_period=1/60),'abc123-dirty')
        self.assertEqual(report['source_revision'],'abc123-dirty')
        self.assertEqual(report['target_fps'],60.)
        self.assertEqual(report['average_fps'],40.)
        self.assertIsNone(report['over_50_mean_ms'])
        self.assertEqual(frames.report(SimpleNamespace(outing_period=1/45))['target_fps'],45.)
        self.assertIsNone(frames.report()['target_fps'])

    def test_frame_sample_reports_the_work_in_the_longest_interval(self):
        from integration.road_trip import FrameSample
        frames=FrameSample()
        frames.record(.8,1.,(800,480))
        self.assertEqual(frames.report(),{'intervals':0})
        frames.poll_time=.025
        frames.record(1.03,1.06,(800,480))
        frames.record(1.061,1.10,(800,480))
        result=frames.report()
        self.assertEqual(result['over_50_ms'],1)
        self.assertEqual(result['interval_ms']['p99'],60.)
        self.assertEqual(result['longest_frame_present_ms'],30.)
        self.assertEqual(result['longest_frame_poll_ms'],25.)
        self.assertEqual(result['present_ms']['max'],39.)
        self.assertEqual(result['longest_frame_outside_scene_ms'],5.)

    def test_selector_counts_completed_waits_only_in_slowest_frame(self):
        from contextlib import ExitStack
        from integration import road_trip
        frames=road_trip.FrameSample()
        selector=road_trip.selectors.DefaultSelector
        with ExitStack() as stack:
            stack.enter_context(patch.object(selector,'select',return_value=[]))
            stack.enter_context(patch.object(road_trip.time,'monotonic',side_effect=[0.,.2,1.,1.01,1.01,1.08]))
            frames.trace_phases(stack,RainierView)
            selector.select(None,.016)
            frames.record(.8,1.,(800,480))
            selector.select(None,.01)
            selector.select(None,.016)
            frames.record(1.08,1.1,(800,480))
            frames.record(1.11,1.12,(800,480))
        peak=frames.report()['longest_frame']
        self.assertEqual(peak['selector'],dict(calls=2,longest_ms=70.,requested_ms=16.))
        self.assertEqual(peak['phases_ms']['wait'],80.)

    def test_longest_frame_breakdown_includes_wait_and_swap_from_that_frame(self):
        from integration.road_trip import FrameSample
        frames=FrameSample()
        frames.wait_time=.1  # discard startup
        frames.record(.8,1.,(800,480))
        frames.wait_time=.008
        frames.poll_time=.004
        frames.draw_time=.017
        frames.swap_time=.012
        frames.record(1.02,1.06,(800,480),native_ms=5.)
        frames.record(1.061,1.10,(800,480),native_ms=0.)
        report=frames.report()
        peak=report['longest_frame']
        self.assertEqual(peak['frame'],1)
        self.assertEqual(peak['phases_ms'],dict(wait=8.,shell=8.,scene_work=12.,
                                               native=5.,composition=11.,swap=12.))
        self.assertAlmostEqual(sum(peak['phases_ms'].values())+peak['poll_ms'],peak['interval_ms'])
        self.assertEqual(report['phase_ms']['wait']['p50'],0.)
        frames.poll_time=.006
        frames.record(1.12,1.18,(800,480))
        report=frames.report()
        self.assertEqual(report['over_50_ms'],2)
        self.assertEqual(report['over_50_mean_ms'],dict(wait=4.,shell=11.,scene_work=6.,
                                                       native=2.5,composition=35.5,swap=6.,poll=5.))

    def test_collection_metrics_distinguish_worker_delays_from_cpu_and_frame_time(self):
        from integration import road_trip
        frames=road_trip.FrameSample()
        info=dict(generation=1, collected=12)
        frames.collection("start",info)
        frames.collection("stop",info)
        frames.record(.8,1.,(800,480))
        with patch.object(road_trip.time,"monotonic",side_effect=[1.01,1.04,1.05,1.055,1.11,1.12]), \
             patch.object(road_trip.time,"thread_time",side_effect=[.1,.102,.2,.204,.3,.308]), \
             patch.object(road_trip.threading,"get_ident",return_value=-1):
            for i in range(3):
                frames.collection("start",info)
                frames.collection("stop",info)
                if i==1:frames.record(1.02,1.1,(800,480))
            frames.record(1.11,1.13,(800,480))
        report=frames.report()
        self.assertEqual(report["gc_max_ms"],{1:30.})
        self.assertEqual(report["gc_max_cpu_ms"],{1:8.})
        self.assertEqual(report["longest_frame_gc_ms"],35.)
        self.assertEqual(report["longest_collection"],dict(ms=30.,cpu_ms=2.,generation=1,
                         collected=12,frame=1,render_thread=False))

    def test_frame_sample_distinguishes_scenery_handoffs_from_late_streets(self):
        from integration.road_trip import FrameSample
        frames=FrameSample()
        car=SimpleNamespace(x=-1.,z=0.,crossing=None,autopilot=SimpleNamespace(leg=6))
        hood=SimpleNamespace(cell=(-1,0,False),bore_active=None)
        view=SimpleNamespace(road=car,neighborhood=hood,elevation=object())
        def render(t):
            view.native_draw_ms=18. if car.crossing else 5.
            frames.record(t,t+.02,(800,480))
            frames.scenery(view)
        render(0.)
        car.x=511.
        render(.1)
        car.x=530.
        render(.2)
        hood.cell=(1,0,False)
        render(.3)
        view.elevation=object()
        render(.4)
        car.crossing=True
        car.x=4000.
        render(.5)
        report=frames.report()
        self.assertEqual(report['native_draw_ms']['p50'],5.)
        self.assertEqual(report['longest_native_draw'],dict(ms=18.,leg=6,frame=5,present_ms=20.,crossing=True))
        self.assertEqual(report['scenery_handoffs'],2)
        self.assertEqual(report['handoff_present_ms']['max'],20.)
        self.assertEqual(report['outside_detail_frames'],1)
        self.assertEqual(report['max_overrun_m'],18.)
        self.assertEqual(report['max_overrun_leg'],6)

    def test_handoff_measures_ground_at_the_same_positions_ahead(self):
        from integration.road_trip import FrameSample
        frames=FrameSample()
        road=SimpleNamespace(x=0.,z=0.,heading=0.,crossing=None,autopilot=None)
        hood=SimpleNamespace(cell=(0,0,False),bore_active=None)
        view=SimpleNamespace(road=road,neighborhood=hood,elevation=lambda x,z:z)
        frames.scenery(view)
        road.z=100.
        view.elevation=lambda x,z:z+(.6 if z==125. else 3. if z==160. else 8. if (x,z)==(-12.,400.) else 0.)
        frames.present.append(12.)
        frames.scenery(view)
        self.assertEqual(frames.height_changes,1)
        self.assertEqual(frames.ground_bands['far']['delta_m'],8.)
        self.assertEqual(frames.ground_bands['middle']['ahead_m'],60)
        self.assertEqual(frames.ground_bands['far']['right_m'],-12.)
        self.assertEqual(frames.worst_height_change,dict(frame=0,delta_m=.6,ahead_m=25,leg=None))

    def test_edge_speeds_ignore_junction_waits_but_preserve_ferry_time(self):
        from plan_road_trip import route_data
        decoder=SimpleNamespace(decode_polyline=lambda shape:shape)
        a,b,c,d,e=[(-122.,47.+i*.001) for i in range(5)]
        def step(shape,seconds,mode='driving',kind='turn'):
            return dict(geometry=shape,duration=seconds,mode=mode,maneuver=dict(type=kind))
        leg=dict(steps=[step([a,b,c],45),step([c,d],21),step([d,e],180,'ferry'),
                        step([e,e],0,kind='arrive')],annotation=dict(speed=[11.,12.,27.,8.]))
        with patch.dict(sys.modules,{'valhalla._valhalla':decoder}):
            data=route_data(dict(legs=[leg]))
            leg['annotation']['speed'].pop()
            fallback=route_data(dict(legs=[leg]))
        trip=PlannedTrip('Dock',data['points'],1,data['crossings'])
        for actual,expected in zip(trip.limits,(11.,12.,27.)):
            self.assertAlmostEqual(actual,1.08*expected)
        self.assertAlmostEqual(trip.crossings[3][1],180.)
        self.assertAlmostEqual(fallback['points'][-1][0],246.)

    def test_link_speeds_and_directed_fallback_for_legacy_traffic(self):
        import zlib
        from bake_traffic import connector_speed
        from pnw.traffic import mapped_paths
        tags=dict(highway='motorway_link',maxspeed='60 mph')
        limit=connector_speed(tags)
        self.assertEqual(limit,97)
        self.assertEqual(connector_speed(dict(tags,maxspeed='variable')),0)
        self.assertEqual(connector_speed(dict(tags,highway='residential')),0)
        blob=zlib.compress(b'[[0,0],[100,0]]')
        with patch('pnw.traffic.mapped_decks',return_value={}):
            new,=mapped_paths(81,(limit<<14)+(4<<2)+1,blob)
            old,=mapped_paths(81,(4<<2)+1,blob)
        self.assertEqual(new.link_speed,97/3.6)
        self.assertEqual(new[0],old[0])
        self.assertFalse(old.link_speed)
        trip=PlannedTrip('Test',[(0,-.03,0),(4,99.97,0),(14,199.97,0)],1)
        self.assertAlmostEqual(trip.traffic_pace(old[0][0],100),25.)
        for span in ((100,0,-1,0,0),(0,0,0,1,0),(0,3,1,0,0),(100,0,1,0,0)):
            self.assertIsNone(trip.traffic_pace(span,100))

    def test_only_marked_ferry_legs_carry_the_car_and_resume_on_land(self):
        from plan_road_trip import route_data
        turns=[dict(begin_shape_index=i,end_shape_index=i+1,time=t,ferry=i==1)
               for i,t in enumerate((5,20,4))]
        decoder=SimpleNamespace(decode_polyline=lambda shape:shape)
        shape=[(-122.,47.),(-122.,47.0003),(-122.,47.01),(-122.,47.0103)]
        with patch.dict(sys.modules,{'valhalla._valhalla':decoder}):
            data=route_data(dict(legs=[dict(shape=shape,maneuvers=turns)]))
        self.assertEqual(data['crossings'],[(1,2)])
        for direction in (1,-1):
            # Include a duplicate point at boarding and a sharp landward turn.
            points=[(0,-45,0),(4,0,0),(7,0,30),(7,0,30),(27,0,330),(30,0,360)]
            trip=PlannedTrip('Dock',[(t,x,direction*z) for t,x,z in points],10,[(3,4)])
            self.assertEqual(trip.crossings,{2:(3,20)})
            self.assertEqual(set(trip.slips),{1,3})
            slip=trip.loading_bridge(1,lambda x,z:5.)
            self.assertAlmostEqual(slip.floor(0,direction*30),2.3)
            self.assertIsNone(slip.floor(6,direction*15))
            view=RainierView(None)
            view.road=road=StreetRide('sports-car',planned=True)
            road.start_trip(trip)
            view.terrain_height=lambda x,z:3.
            road.autopilot.leg=2
            owner=SimpleNamespace()
            view.advance_driver=lambda *args:self.fail('car physics during ferry crossing')
            view.advance_trip(owner,.005,0.)
            self.assertEqual(road.speed,0.)
            self.assertAlmostEqual(road.streaming_speed,150.)
            self.assertEqual(view.walk_height(road.x,road.z),2.3)
            road.toggle_autopilot()
            for _ in range(10):
                if not road.crossing:break
                view.advance_trip(owner,.3,0.)
            self.assertIsNone(road.crossing)
            self.assertEqual(road.autopilot.leg,3)
            self.assertTrue(road.trip_slip.unloading)
            self.assertAlmostEqual(road.z,direction*330)
            self.assertEqual(road.damage,0.)
        with self.assertRaises(ValueError):PlannedTrip('Dock',points,1,[(0,6)])
        self.assertFalse(PlannedTrip('Dock',points,1).crossings)

    def test_streaming_uses_achieved_rate_and_stops_accelerating_after_takeover(self):
        car=StreetRide('sports-car',planned=True)
        car.start_trip(PlannedTrip('Town',[(0,0,0),(10,0,100)],13.))
        car.speed=10.
        self.assertEqual(car.streaming_speed,130.)
        car.measure_rate(1.,5.)
        self.assertEqual(car.streaming_speed,50.)
        car.measure_rate(2.,.5)
        self.assertEqual(car.streaming_speed,10.)
        car.toggle_autopilot()
        self.assertEqual(car.streaming_speed,10.)


    def test_sports_car_rounds_long_road_junction_in_its_receiving_lane(self):
        import math
        from pnw.road_autopilot import RouteDriver
        from pnw.vehicle_impact import contact
        for degrees in (70,90,105):
            with self.subTest(degrees=degrees):
                angle=math.radians(degrees)
                sn,cs=math.sin(angle),math.cos(angle)
                route=[(0.,-150.),(0.,0.),(120.*sn,120.*cs)]
                car=StreetRide('sports-car',planned=True)
                car.x,car.z,car.heading,car.speed=1.4,-130.,0.,27.
                car.shop_route=car.route=route
                pilot=RouteDriver(route,car.x,car.z,car.heading,31.)
                pilot.steering_geometry=car.steering_geometry
                car.autopilot=pilot
                # A car waiting in the opposing lane just beyond the junction.
                waiting=Body(10.*sn-1.75*cs,10.*cs+1.75*sn,angle+math.pi,
                             0.,0.,0.,1500.,2.3,.95)
                for _ in range(1000):
                    car.advance(.05,(0.,0.))
                    pose=Body(car.x,car.z,car.heading,0.,0.,0.,1500.,2.25,.95)
                    self.assertIsNone(contact(pose,waiting))
                    if not car.autopilot:break
                self.assertTrue(pilot.arrived)

    def test_empty_osmium_export_is_an_empty_layer(self):
        from geojson_sequence import geojson_features
        self.assertEqual(list(geojson_features([b'\n'])),[])
        self.assertEqual(list(geojson_features([b'\x1e{"id":1}\n',b'\n'])),[{'id':1}])
        with self.assertRaises(json.JSONDecodeError):
            list(geojson_features([b'{"id":\n']))

    def test_scenery_corridor_contains_the_whole_itinerary_in_either_direction(self):
        from trip_scenery import corridor
        from pnw.street_map import coordinates
        route = [(84000., 10000.), (84000., 98000.), (146000., 112000.), (138000., 92000.)]
        ring = corridor(route)['coordinates'][0]
        self.assertEqual(ring, corridor(route[::-1])['coordinates'][0])
        self.assertEqual(ring[0], ring[-1])
        for a, b in zip(route, route[1:]):
            for step in range(81):
                lat, lon = coordinates(*(u+(v-u)*step/80 for u,v in zip(a,b)))
                crossings = [x+(lat-y)*(u-x)/(v-y) for (x,y),(u,v) in zip(ring,ring[1:])
                             if (y>lat)!=(v>lat)]
                self.assertTrue(sum(x>lon for x in crossings)%2)

    def test_cached_corridor_can_run_after_removing_the_source_extract(self):
        from trip_scenery import for_trip
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            graph=root/'graph'
            graph.mkdir()
            source=root/'fictional.pbf'
            source.touch()
            info=source.stat()
            (graph/'source.json').write_text(json.dumps(dict(path=str(source),size=info.st_size,mtime_ns=info.st_mtime_ns)))
            points=[(100000.,0.),(104000.,4000.)]
            with patch('trip_scenery.subprocess.run') as extract, patch('prepare_region.install',side_effect=lambda target,**kwargs:target.touch()) as bake:
                first=for_trip(points,graph)
                source.unlink()
                self.assertEqual(for_trip(points,graph),first)
            bake.assert_called_once()
            self.assertEqual(extract.call_count,2)
            self.assertNotEqual(bake.call_args.kwargs['region'],bake.call_args.kwargs['road_region'])

    def test_scenery_revision_rebuilds_once_and_keeps_offline_trip(self):
        from trip_scenery import for_trip
        import prepare_region
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            graph=root/'graph'
            graph.mkdir()
            source=root/'fictional.pbf'
            source.touch()
            stat=source.stat()
            (graph/'source.json').write_text(json.dumps(dict(path=str(source),size=stat.st_size,mtime_ns=stat.st_mtime_ns)))
            points=[(100000.,0.),(104000.,4000.)]
            with patch('trip_scenery.subprocess.run'),patch('prepare_region.install',side_effect=lambda target,**kw:target.touch()) as bake:
                with patch.object(prepare_region,'SCENERY_VERSION',7):
                    old=for_trip(points,graph)
                source.rename(root/'offline')
                self.assertEqual(for_trip(points,graph),old)
                (root/'offline').rename(source)
                current=for_trip(points,graph)
                self.assertNotEqual(old,current)
                self.assertEqual(current,for_trip(points,graph))
                self.assertEqual(bake.call_count,2)

    def test_offered_alternates_and_detours_get_road_coverage(self):
        from trip_scenery import for_trip, corridor
        selected=[(100000.,0.),(140000.,0.)]
        alternate=[selected[0],(120000.,32000.),selected[-1]]
        shapes=[]
        def run(cmd,check):
            if cmd[1]=='extract':
                shapes.append(json.loads(cmd[3].read_text()))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/'map.pbf'
            source.touch()
            graph=root/'graph'
            graph.mkdir()
            with patch('trip_scenery.subprocess.run',side_effect=run) as osmium, patch('prepare_region.install') as bake:
                for_trip(selected,graph,source,alternates=[alternate])
            self.assertEqual(shapes,[corridor(selected,3),corridor(alternate,3),corridor(selected)])
            self.assertEqual(osmium.call_args.args[0][1],'merge')
            self.assertEqual(bake.call_args.kwargs['road_region'].name,'roads.pbf')

    def test_timed_file_sets_cruise_and_lane_without_moving_to_schedule(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'trip.json'
            path.write_text(json.dumps(dict(destination='Test park',points=[
                [0,0,0],[12,0,120],[12,0,120],[14,0,120],[38,240,120]])))
            trip = PlannedTrip.read(path,12)
        road = StreetRide('car')
        road.start_trip(trip)
        self.assertEqual(road.shop_route,((0,0),(0,120),(240,120)))
        for limit in road.autopilot.limits:self.assertAlmostEqual(limit,10.8)
        self.assertEqual((road.x,road.z,road.speed),(1.4,0.,0.))
        road.advance(.05,(0.,0.),0.)
        self.assertEqual(road.speed,0.)
        road.keys.add('left')
        road.advance(.05,(0.,0.))
        self.assertIsNone(road.autopilot)
        road.keys.clear()
        road.toggle_autopilot()
        self.assertEqual(road.autopilot.limits,trip.limits)
        road.toggle_accelerator()
        self.assertIsNone(road.autopilot)

    def test_switch_from_disabled_car_keeps_itinerary_at_pickup(self):
        view=RainierView(None)
        view.regional=True
        view.outing='market'
        view.road=original=StreetRide('car')
        trip=PlannedTrip('Pass',[(0,0,0),(20,0,120),(40,0,250)],30)
        original.start_trip(trip)
        original.toggle_autopilot_speed()
        original.x,original.z,original.damage=1.4,180.,.95
        other=Body(1.4,190.,0.,0.,0.,0.,1500.,2.3,.95)
        view.traffic.bodies[(50,0,9)]=other
        with (patch.object(view,'walk_height',return_value=0.),
              patch.object(view,'terrain_height',return_value=0.),
              patch.object(StreetRide,'alert_patrol')):
            self.assertTrue(view.change_car())
            self.assertIsNone(view.road)
            view.age+=2.
            view.camera=(1.4,190.,0.,0.)
            self.assertTrue(view.change_car())
        road=view.road
        self.assertIsNot(road,original)
        self.assertEqual((road.x,road.z,road.damage),(1.4,190.,0.))
        self.assertIs(road.shop_route,trip.route)
        self.assertEqual(road.poi_target,('Pass',(0,250)))
        self.assertEqual(road.simulation_rate,30)
        self.assertIsNone(road.autopilot)
        road.toggle_autopilot()
        self.assertTrue(road.autopilot.vehicle_max)
        self.assertEqual(road.autopilot.leg,1)
        self.assertEqual(road.autopilot.limits,trip.limits)

    def test_blocked_address_starts_on_first_clear_lane_nearby(self):
        trip=PlannedTrip('Clear street',[(0,0,0),(1,0,4),(2,0,12),(10,0,100)],1.)
        road=StreetRide('car')
        road.start_trip(trip,lambda leg,x,z,sn,cs:z<7.)
        self.assertEqual((road.x,road.z,road.autopilot.leg),(1.4,7.,1))
        with self.assertRaisesRegex(ValueError,'No clear departure lane'):
            StreetRide('car').start_trip(trip,lambda leg,x,z,sn,cs:z<50.)

    def test_departure_on_bridge_and_under_crossing_choose_their_own_level(self):
        bridge=(8,'motorway',5.,(0.,0.),(0.,100.),100.,8.,0.)
        flat=lambda x,z:0.
        with patch('pnw.seattle_places.bridge_spans',return_value=[bridge]):
            roads=BridgeRoads(flat)
        self.assertEqual(roads.departure_deck((.04,50.),(0.,84.)),8)
        self.assertEqual(roads.departure_deck((0.,80.),(0.,50.)),8)
        self.assertIsNone(roads.departure_deck((0.,50.),(40.,50.)))
        self.assertIsNone(roads.departure_deck((3.,50.),(3.,80.)))
        split=[(8,'motorway',5.,(0.,z),(0.,z+4.),4.,8.,0.) for z in range(0,100,4)]
        with patch('pnw.seattle_places.bridge_spans',return_value=split):
            self.assertEqual(BridgeRoads(flat).departure_deck((0.,50.),(0.,80.)),8)
        with patch('pnw.seattle_places.bridge_spans',return_value=[bridge,(9,*bridge[1:-2],16.,0.)]):
            self.assertIsNone(BridgeRoads(flat).departure_deck((0.,50.),(0.,80.)))

    def test_normal_rate_uses_the_whole_slow_frame_in_short_collision_steps(self):
        view=RainierView(None)
        view.world=(None,)
        view.regional=view.trip_roaming=True
        view.outing='sports-car'
        view.road=StreetRide(view.outing,planned=True)
        view.road.start_trip(PlannedTrip('Town',[(0,0,0),(10,0,100)],1.))
        view.last_tick=0.
        owner=SimpleNamespace(x=0.,z=0.,yaw=0.,pitch=0.,clock=lambda:.24,started=0.,paused_total=0.)
        steps=[]
        view.advance_driver=lambda owner,dt:steps.append(dt)
        view.poll(owner)
        self.assertAlmostEqual(sum(steps),.24)
        self.assertLessEqual(max(steps),.05)
        self.assertAlmostEqual(view.age,.24)

    def test_slow_trip_recovers_time_without_a_burst_or_carrying_it_to_a_new_clock(self):
        view=RainierView(None)
        view.road=road=StreetRide('car',planned=True)
        trip=PlannedTrip('Town',[(0,0,0),(10,0,100)],1.)
        road.start_trip(trip)
        ticks=[]
        view.advance_driver=lambda owner,dt:ticks.append(dt)
        def hitch():
            with patch('pnw.scene.time.monotonic',side_effect=(0.,1.)):
                return view.advance_trip(None,.6,0.)
        self.assertAlmostEqual(hitch(),.4)
        with patch('pnw.scene.time.monotonic',return_value=1.):
            recovery=[view.advance_trip(None,.1,.4+i*.15) for i in range(5)]
        self.assertAlmostEqual(sum(recovery),.7)
        self.assertLessEqual(max(recovery),.15+1e-9)
        self.assertLessEqual(max(ticks),.05)
        self.assertAlmostEqual(recovery[-1],.1)
        hitch()
        road.simulation_rate=2.
        self.assertAlmostEqual(view.advance_trip(None,.1,0.),.2)
        road.simulation_rate=1.
        hitch()
        road.toggle_autopilot()
        road.toggle_autopilot()
        self.assertAlmostEqual(view.advance_trip(None,.1,0.),.1)

    def test_fast_forward_yields_to_input_when_traffic_exhausts_the_budget(self):
        view=RainierView(None)
        view.road=road=StreetRide('car',planned=True)
        road.start_trip(PlannedTrip('Town',[(0,0,0),(10,0,100)],12.))
        ticks=[]
        view.advance_driver=lambda owner,dt:ticks.append(dt)
        with patch('pnw.scene.time.monotonic',side_effect=(0.,.042)):
            elapsed=view.advance_trip(None,.125,0.)
        self.assertEqual(len(ticks),2)
        self.assertAlmostEqual(elapsed,.1)
        self.assertAlmostEqual(view.trip_backlog[1],1.4)

    def test_hud_reports_elapsed_simulation_time_including_slow_frames(self):
        road=StreetRide('car')
        road.start_trip(PlannedTrip('Park',[(0,0,0),(20,0,150)],30.))
        self.assertIn('30× target',road.hint())
        for _ in range(2):road.measure_rate(.2,.6)
        road.measure_rate(.8,.6)
        self.assertIn('1.5× of 30×',road.hint())
        road.simulation_rate=12.
        road.measure_rate(.05,.5)
        self.assertIn('12× target',road.hint())

    def test_arrival_uses_the_final_lane_and_requires_a_driver_finish(self):
        view=RainierView(None)
        view.road=road=StreetRide('sports-car',planned=True)
        trip=PlannedTrip('Town',[(0,0,0),(10,0,100),(20,0,200)],12)
        for lane,manual,arrival in ((5.4,False,True),(1.4,True,False),(18.,False,False)):
            road.start_trip(trip)
            road.autopilot.leg=1
            road.autopilot.lane_offset=road.autopilot.lane_target=5.4
            road.x,road.z,road.speed=lane,199.,.2
            view.advance_driver=lambda owner,dt:road.advance(dt,(float(manual),0.))
            view.advance_parked=lambda dt:None
            view.advance_trip(None,.01,0.)
            self.assertIsNone(road.autopilot)
            self.assertEqual(view.photo_hint,'Arrived · Town' if arrival else 'Autopilot disengaged')

    def test_posted_cruise_brakes_before_a_sharp_bend(self):
        from pnw.road_autopilot import RouteDriver
        route=((0.,0.),(0.,80.),(10.,80.),(150.,80.))
        pilot=RouteDriver(route,1.4,0.,0.,limit=30.)
        # The 4 m steering target is still straight ahead, but braking must
        # already have started for the turn 15 m down the road.
        normal=pilot.controls(1.4,65.,0.,0.,30.)[1]
        pilot.vehicle_max=True
        self.assertAlmostEqual(normal,pilot.controls(1.4,65.,0.,0.,30.)[1])
        self.assertLess(normal,12.)

    def test_driver_turns_back_at_low_speed_after_being_spun(self):
        from pnw.road_autopilot import RouteDriver
        import math
        driver=RouteDriver(((0.,0.),(0.,200.)),1.4,40.,0.,limit=20.)
        for yaw in (math.pi-.01,-math.pi+.01):
            steer,speed=driver.controls(1.4,40.,yaw,2.,20.)
            self.assertEqual(steer,-math.copysign(1.,yaw))
            self.assertLessEqual(speed,2.5)
            self.assertEqual(driver.controls(1.4,40.,yaw,2.,0.)[1],0.)

    def test_trip_rate_rejects_invalid_clocks(self):
        for rate in (0, -1, 'inf', 'nan'):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                PlannedTrip('Trip',[(0,0,0),(10,0,100)],rate)

    def test_leader_and_bridge_follow_the_same_clock_at_custom_and_preset_rates(self):
        def drive(rate):
            view=RainierView(None)
            view.outing='market'
            view.world=(None,)
            view.road=road=StreetRide('car')
            trip=PlannedTrip('Test bridge',[(0,0,-8),(10,0,142)],rate)
            road.start_trip(trip)
            flat=lambda x,z:0.
            spans=[(1,'motorway',4.,(0,0),(0,30),30.,.055,.2),
                   (1,'motorway',4.,(0,30),(0,60),30.,6.055,-.2)]
            with patch('pnw.seattle_places.bridge_spans',return_value=spans):
                view.traffic_bridges=BridgeRoads(flat)
            view.terrain_height=flat
            view.walk_height=lambda x,z:road.bridge_roads.sample(x,z,0.) if road.bridge_roads else 0.
            # A leader travels up the bridge then stops on it. The normal
            # traffic queries, collision sweep and deck tracker all run.
            lead=Body(1.4,22.,0.,0.,2.,0.,1500.,2.3,.95)
            def traffic_tick(x,z,yaw,age,radius,terrain,altitude,deep,deck):
                lead.z=22.+min(10.,age)*2.
                lead.vz=2. if age<10. else 0.
                lead.elevation=view.traffic_bridges.lane_height(lead.x,lead.z,0.,0.,1)
                view.traffic.bodies={0:lead}
            view.step_traffic=traffic_tick
            owner=SimpleNamespace()
            peak=0.
            start=0.
            with (patch.object(RainierView,'elevation',flat),patch('pnw.inland_water.wet',return_value=False),
                  patch('pnw.scene.time.monotonic',return_value=1.)):
                for _ in range(round(24./(.025*rate))):
                    start+=view.advance_trip(owner,.025,start)
                    peak=max(peak,view.walk_height(road.x,road.z))
                    self.assertGreater(lead.z-road.z,4.5)
            self.assertAlmostEqual(start,24.)
            self.assertEqual(road.bridge_roads.deck,1)
            self.assertGreater(peak,5.)
            self.assertLess(road.speed,.1)
            self.assertGreater(road.z,25.)
            return road.z,lead.z
        normal=drive(1.)
        for rate in (7.5,12.,30.,48.):
            with self.subTest(rate=rate):
                fast=drive(rate)
                self.assertAlmostEqual(normal[0],fast[0],delta=.2)
                self.assertEqual(normal[1],fast[1])
