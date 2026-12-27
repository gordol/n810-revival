"""Run a prepared road trip unattended and report arrival, a stall or a disabled car."""
import argparse
from array import array
from contextlib import ExitStack
import ctypes
import gc
import json
import math
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from unittest.mock import patch


def wrong_road_level(road, terrain, wheel_height):
    """Detect a car traveling under or over a uniquely matched stretch of its route."""
    from pnw.road_autopilot import projection
    from pnw.traffic import BODY_SIZE

    pilot, bridges = road.autopilot, road.bridge_roads
    if pilot is None or bridges is None or getattr(road,'crossing',None):
        return None
    a, b = pilot.route[pilot.leg:pilot.leg+2]
    u, v, remaining = projection(a, b, road.x, road.z)
    if remaining < 1.:
        return None
    deck = bridges.departure_deck((u, v), b)
    if deck is None or deck == bridges.deck or not bridges.on_footprint(deck, road.x, road.z):
        return None
    half_length = BODY_SIZE.get(road.actor_kind, (2.2, 1.45))[0]
    if bridges.end_distance(deck, u, v) <= half_length:
        return None
    expected = bridges.lane_height(road.x, road.z, road.heading, terrain(road.x, road.z),
                                   deck, survey=terrain)
    difference = wheel_height(road.x, road.z) - expected
    if abs(difference) > 2.7:
        return dict(expected_deck=deck, occupied_deck=bridges.deck, height_error_m=round(difference, 2))
    return None


def stop_snapshot(view):
    """Record the final approach once, without rerunning steering or physics."""
    road, traffic = view.road, view.traffic
    pilot = road.autopilot
    sn, cs = math.sin(road.heading), math.cos(road.heading)
    near = []
    for kind, group in (("traffic", traffic.bodies), ("wreck", traffic.wrecks)):
        for key, body in group.items():
            x, z = body.x - road.x, body.z - road.z
            distance = math.hypot(x, z)
            if distance > 40.:
                continue
            car = dict(kind=kind, ahead_m=round(x*sn + z*cs, 2), right_m=round(x*cs - z*sn, 2),
                       height_m=round(body.elevation, 2), speed_mps=round(math.hypot(body.vx, body.vz), 2))
            if kind == "wreck" and key in traffic.tows:
                tow = traffic.tows[key]
                car.update(hauling=tow.hauling, tow_idle_s=round(tow.idle, 1))
            near.append((distance, car))
    near.sort(key=lambda pair: pair[0])
    return dict(leg=pilot.leg, deck=road.bridge_roads.deck if road.bridge_roads else None,
                lane_m=round(pilot.lane_offset, 2), target_m=round(pilot.lane_target, 2),
                merge_limit_mps=round(pilot.merge_speed, 2) if math.isfinite(pilot.merge_speed) else None,
                ferry=bool(road.crossing), nearby=[car for _, car in near[:8]])


GPU_PASSES = ('frame', 'terrain', 'neighborhood', 'roadbed_and_imagery', 'sky_and_glass',
              'city_lights', 'post_effects')
STAGES = ('setup', 'mirrors', 'camera', 'terrain', 'neighborhood', 'roadbed_and_imagery',
          'sky_and_lights', 'actors', 'weather_and_finish')


def draw_stages(view, times=None):
    """Read native CPU clocks without a GL wait or pixel readback."""
    ctx = getattr(view, 'context', None)
    if ctx is None:
        return None
    read = getattr(ctx.lib, 'pocket_scene_rainier_times', None)
    if read is None:
        return None
    if not read.argtypes:
        read.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_double), ctypes.c_uint]
    if times is None:
        times = (ctypes.c_double * len(STAGES))()
    if read(ctx.handle, times, len(times)) == 0:
        return times


def stage_snapshot(times):
    if times is not None:
        return {stage: round(ms, 2) for stage, ms in zip(STAGES, times)}


def source_revision():
    """Identify the verifier checkout before timing starts, including local edits."""
    try:
        return subprocess.check_output(
            ["git", "describe", "--always", "--abbrev=12", "--dirty", "--exclude=*"],
            cwd=Path(__file__).resolve().parent, text=True, stderr=subprocess.DEVNULL, timeout=2
        ).strip() or None
    except (OSError, subprocess.SubprocessError):
        return None  # Also support exported trees without Git metadata.


class FrameSample:
    """Time completed presentations during a trip, including streaming stalls."""
    def __init__(self, gpu_passes=False):
        self.last = self.collection_start = None
        self.frame = array("d")
        self.present = array("d")
        self.update = array("d")
        self.native = array("d")
        self.first_draw = None
        self.times = (ctypes.c_double * len(STAGES))()
        self.stages = [array("f") for _ in STAGES]
        self.worst_draw = None
        self.poll_time = 0.
        self.wait_time = self.draw_time = self.swap_time = 0.
        self.wait_count = 0
        self.max_wait = self.max_requested = 0.
        self.peak_wait = None
        self.phases = {key: array("f") for key in
                       ("wait", "shell", "scene_work", "native", "composition", "swap")}
        self.gc_max = {}
        self.gc_cpu_max = {}
        self.worst_collection = None
        self.render_thread = threading.get_ident()
        self.collection_cpu = None
        self.gc_wall = 0.
        self.previous_gc_wall = 0.
        self.gc_intervals = array("d")
        self.size = None
        self.scene_key = None
        self.handoffs = array("d")
        self.last_surface = None
        self.height_changes = 0
        self.worst_height_change = None
        self.ground_bands = {}
        self.outside_detail = 0
        self.max_overrun = 0.
        self.overrun_leg = None
        self.gpu = {}
        self.gpu_ms = array("d")
        self.pass_ms = {}
        # Eight counters, eight draw slots, direct frame count and optional pass IDs.
        self.gpu_data = (ctypes.c_uint64 * (25 if gpu_passes else 17))()
        self.render_sizes = {}

    def sample_gpu(self, view):
        ctx = getattr(view, 'context', None)
        read = getattr(ctx.lib, 'pocket_scene_rainier_gpu', None) if ctx else None
        if read is None:
            return
        if not read.argtypes:
            read.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint64), ctypes.c_uint]
            read.restype = ctypes.c_char_p
        data = self.gpu_data
        name = read(ctx.handle, data, len(data))
        if not name:
            return
        width, height, supported, pending, skipped, ready = data[:6]
        if not self.gpu:
            renderer = name.decode(errors="replace")
            software = any(key in renderer.lower() for key in
                           ("llvmpipe", "softpipe", "swrast", "swiftshader", "software", "gdi generic"))
            self.gpu = dict(renderer=renderer, software=software, timer_supported=bool(supported))
        self.gpu.update(pending=pending, skipped=skipped, grid_rows=data[6], grid_triangles=data[7],
                        direct_frames=data[16])
        size = f"{width}x{height}"
        self.render_sizes[size] = self.render_sizes.get(size, 0) + 1
        for i, ns in enumerate(data[8:8+ready]):
            stage = data[17+i] if len(data) > 17 else 0
            if stage:
                self.pass_ms.setdefault(GPU_PASSES[stage], []).append(ns / 1e6)
            else:
                self.gpu_ms.append(ns / 1e6)

    def scenery(self, view):
        """Correlate presents with survey and street changes, excluding open water and bores."""
        road, neighborhood = view.road, view.neighborhood
        draw = getattr(view, 'native_draw_ms', None)
        if draw is not None:
            self.sample_gpu(view)
        if draw is not None and self.first_draw is None:
            self.first_draw = dict(ms=round(draw, 2), stages_ms=stage_snapshot(draw_stages(view, self.times)))
        elif draw is not None and self.present:
            times = draw_stages(view, self.times)
            if times is not None:
                for values, ms in zip(self.stages, times):
                    values.append(ms)
            self.native.append(draw)
            if self.worst_draw is None or draw > self.worst_draw['ms']:
                self.worst_draw = dict(ms=draw, leg=getattr(getattr(road, 'autopilot', None), 'leg', None),
                                       frame=len(self.frame), present_ms=round(self.present[-1], 2),
                                       crossing=bool(road and road.crossing))
                if times is not None:
                    self.worst_draw['stages_ms'] = stage_snapshot(times)
        if not road or road.crossing or not neighborhood or neighborhood.bore_active or not neighborhood.cell:
            self.scene_key = self.last_surface = None
            return
        surface = view.elevation
        key = neighborhood.cell, id(surface)
        if self.scene_key is not None and key != self.scene_key and self.present:
            self.handoffs.append(self.present[-1])
            previous = self.last_surface
            if getattr(surface, 'height', surface) is not getattr(previous, 'height', previous):
                self.height_changes += 1
                # Sample identical world positions on both snapshots. This
                # measures ground under the sightline, including below bridges.
                if callable(surface) and callable(previous):
                    sn, cs = math.sin(road.heading), math.cos(road.heading)
                    def survey(grid, x, z):
                        for slot in (110, 109):
                            tile = getattr(grid, 'tiles', {}).get(slot)
                            if tile and max(abs(x-tile[0]), abs(z-tile[1])) <= tile[2]:
                                return tuple(round(k) for k in (*tile[:2], tile[2]*2))
                        return None
                    for ahead in (0, 10, 25, 40, 60, 80, 120, 160, 300, 450):
                        for side in (0, -12, 12):
                            x = road.x + ahead*sn + side*cs
                            z = road.z + ahead*cs - side*sn
                            delta = round(abs(surface(x,z) - previous(x,z)), 3)
                            change = dict(frame=len(self.frame), delta_m=delta, ahead_m=ahead,
                                          leg=getattr(road.autopilot, 'leg', None))
                            if side == 0 and ahead <= 40 and (
                                    not self.worst_height_change or delta > self.worst_height_change['delta_m']):
                                self.worst_height_change = change
                            band = 'near' if ahead <= 40 else 'middle' if ahead <= 160 else 'far'
                            if band not in self.ground_bands or delta > self.ground_bands[band]['delta_m']:
                                self.ground_bands[band] = dict(change, right_m=side, before=survey(previous,x,z),
                                                               after=survey(surface,x,z))
        self.last_surface = surface
        self.scene_key = key
        i, j = neighborhood.cell[:2]
        # The detailed street mesh covers the center cell and its eight neighbors.
        overrun = max(abs(road.x - (i + .5)*512), abs(road.z - (j + .5)*512)) - 768.
        if overrun > 0.:
            self.outside_detail += 1
            if overrun > self.max_overrun:
                self.max_overrun = overrun
                self.overrun_leg = getattr(road.autopilot, "leg", None)

    def collection(self, phase, info):
        if self.last is None:
            return
        if phase == "start":
            self.collection_start = time.monotonic()
            self.collection_cpu = time.thread_time()
        elif self.collection_start is not None:
            elapsed = 1000 * (time.monotonic() - self.collection_start)
            # A collection can run on a scenery worker. Wall time includes
            # scheduler delays and may overlap a native draw on another thread.
            cpu = 1000 * (time.thread_time() - self.collection_cpu)
            self.gc_wall += elapsed
            generation = info["generation"]
            self.gc_cpu_max[generation] = max(self.gc_cpu_max.get(generation, 0.), round(cpu, 2))
            if self.worst_collection is None or elapsed > self.worst_collection['ms']:
                self.worst_collection = dict(ms=elapsed, cpu_ms=round(cpu, 2), generation=generation,
                                             collected=info["collected"], frame=len(self.frame)+1,
                                             render_thread=threading.get_ident()==self.render_thread)
            self.gc_max[generation] = max(self.gc_max.get(generation, 0.), round(elapsed, 2))
            self.collection_start = None

    def trace_phases(self, stack, view_type):
        """Time the selector and presentation boundaries only during verification."""
        select = selectors.DefaultSelector.select
        draw = view_type.draw_rainier

        def timed_select(selector, timeout=None):
            if threading.get_ident() != self.render_thread:
                return select(selector, timeout)
            start = time.monotonic()
            events = select(selector, timeout)
            elapsed = time.monotonic() - start
            self.wait_time += elapsed
            self.wait_count += 1
            if elapsed > self.max_wait:
                self.max_wait, self.max_requested = elapsed, timeout
            return events

        def timed_draw(view, ctx):
            start = time.monotonic()
            result = draw(view, ctx)
            self.draw_time += time.monotonic() - start
            return result

        stack.enter_context(patch.object(selectors.DefaultSelector, "select", timed_select))
        stack.enter_context(patch.object(view_type, "draw_rainier", timed_draw))

    def record(self, before, after, size, native_ms=0.):
        if self.last is not None:
            self.frame.append(1000 * (after - self.last))
            self.present.append(1000 * (after - before))
            self.update.append(1000 * self.poll_time)
            self.gc_intervals.append(self.gc_wall - self.previous_gc_wall)
            # Split the interval into non-overlapping wall-clock measurements.
            # Keep these aligned with frame[], even when no 3D scene was drawn.
            wait, draw, swap = 1000*self.wait_time, 1000*self.draw_time, 1000*self.swap_time
            if self.peak_wait is None or self.frame[-1] > self.peak_wait[0]:
                self.peak_wait = (self.frame[-1], dict(
                    calls=self.wait_count, longest_ms=round(self.max_wait*1000, 2),
                    requested_ms=None if self.max_requested is None else round(self.max_requested*1000, 2)))
            self.phases["wait"].append(wait)
            self.phases["shell"].append(max(0., self.frame[-1]-self.update[-1]-self.present[-1]-wait))
            self.phases["scene_work"].append(max(0., draw-native_ms))
            self.phases["native"].append(native_ms)
            self.phases["composition"].append(max(0., self.present[-1]-draw-swap))
            self.phases["swap"].append(swap)
        self.wait_time = self.draw_time = self.swap_time = 0.
        self.wait_count = 0
        self.max_wait = self.max_requested = 0.
        self.previous_gc_wall = self.gc_wall
        self.size = size
        self.last = after
        self.poll_time = 0.

    def report(self, owner=None, revision=None):
        if not self.frame:
            return {"intervals": 0, **({"first_native_draw": self.first_draw} if self.first_draw else {})}
        def summary(values):
            data = sorted(values)
            return {name: round(data[math.ceil(len(data) * p) - 1], 2)
                    for name, p in (("p50", .5), ("p95", .95), ("p99", .99), ("max", 1.))}
        peak = self.frame.index(max(self.frame))
        outside = [max(0., total - update - present)
                   for total, update, present in zip(self.frame, self.update, self.present)]
        seconds = sum(self.frame)/1000
        period = getattr(owner, "outing_period", None)
        slow = [i for i, ms in enumerate(self.frame) if ms > 50]
        # Use the same intervals for every phase. Independent maxima can be
        # from entirely different frames and hide the cost of recurring hitches.
        slow_mean = {key: round(sum(values[i] for i in slow)/len(slow), 2)
                     for key, values in dict(self.phases, poll=self.update).items()} if slow else None
        return dict(intervals=len(self.frame), seconds=round(seconds, 3),
                    source_revision=revision, target_fps=round(1/period, 2) if period else None,
                    average_fps=round(len(self.frame)/seconds, 2) if seconds else None,
                    last_canvas_px=self.size, interval_ms=summary(self.frame),
                    present_ms=summary(self.present), poll_ms=summary(self.update),
                    gpu=dict(self.gpu, render_sizes=self.render_sizes, samples=len(self.gpu_ms),
                             pass_ms={name: dict(summary(v), samples=len(v)) for name, v in self.pass_ms.items()},
                             elapsed_ms=summary(self.gpu_ms) if self.gpu_ms else None),
                    first_native_draw=self.first_draw,
                    native_stage_ms={key: summary(values) for key, values in zip(STAGES, self.stages) if values},
                    native_draw_ms=summary(self.native) if self.native else None,
                    longest_native_draw=dict(self.worst_draw, ms=round(self.worst_draw['ms'], 2)) if self.worst_draw else None,
                    phase_ms={key: summary(values) for key, values in self.phases.items()},
                    longest_frame=dict(frame=peak+1, interval_ms=round(self.frame[peak], 2),
                                       poll_ms=round(self.update[peak], 2), selector=self.peak_wait[1],
                                       phases_ms={key: round(values[peak], 2) for key, values in self.phases.items()}),
                    outside_scene_ms=summary(outside), longest_frame_outside_scene_ms=round(outside[peak], 2),
                    longest_frame_poll_ms=round(self.update[peak], 2),
                    longest_frame_present_ms=round(self.present[peak], 2),
                    scenery_handoffs=len(self.handoffs), height_handoffs=self.height_changes,
                    worst_ground_change=self.worst_height_change, ground_bands=self.ground_bands,
                    handoff_present_ms=summary(self.handoffs) if self.handoffs else None,
                    outside_detail_frames=self.outside_detail, max_overrun_m=round(self.max_overrun, 1),
                    max_overrun_leg=self.overrun_leg,
                    gc_max_ms=self.gc_max, gc_max_cpu_ms=self.gc_cpu_max,
                    longest_collection=(dict(self.worst_collection, ms=round(self.worst_collection['ms'], 2))
                                        if self.worst_collection else None),
                    longest_frame_gc_ms=round(self.gc_intervals[peak], 2),
                    over_50_ms=len(slow), over_50_mean_ms=slow_mean)


def positive_ms(value):
    ms = float(value)
    if not math.isfinite(ms) or ms <= 0:
        raise argparse.ArgumentTypeError("expected a positive number of milliseconds")
    return ms


def budget_failures(report, p95, maximum, gpu_p95=None):
    """Keep failed pacing checks distinct from navigation failures."""
    failures = {}
    for key, limit in (("p95", p95), ("max", maximum)):
        if limit is None:
            continue
        value = report.get("interval_ms", {}).get(key)
        if value is None or value > limit:
            failures[key] = dict(limit_ms=limit, measured_ms=value)
    if gpu_p95 is not None:
        gpu = report.get("gpu", {})
        value = (gpu.get("elapsed_ms") or {}).get("p95")
        if gpu.get("software"):
            reason = "software renderer"
        elif not gpu.get("timer_supported") or not value:
            reason = "no hardware timing data"
        elif gpu.get("skipped"):
            reason = "skipped GPU queries"
        else:
            reason = "over budget" if value > gpu_p95 else None
        if reason:
            failures["gpu_p95"] = dict(limit_ms=gpu_p95, measured_ms=value, reason=reason)
    return failures


def main():
    graphics = Path(__file__).resolve().parents[2] / "graphics"
    subprocess.run([sys.executable, str(graphics / "build.py"), "--runtime-only"], check=True)
    sys.path.insert(0, str(graphics))
    import run
    from pnw.scene import RainierView
    from pnw.street_map import coordinates
    from pnw import vehicle_impact
    from pnw.traffic import Traffic

    options = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    options.add_argument("--verify-lighting", choices=("Low", "Auto", "High"))
    options.add_argument("--verify-night", action="store_true")
    options.add_argument("--verify-frames", action="store_true",
                         help="report presentation intervals, update time and longest GC pauses in ms")
    options.add_argument("--verify-p95-ms", type=positive_ms,
                         help="fail when the 95th percentile presentation interval exceeds this budget")
    options.add_argument("--verify-max-ms", type=positive_ms,
                         help="fail when any presentation interval exceeds this budget")
    options.add_argument("--verify-gpu-passes", action="store_true",
                         help="rotate GPU samples between whole scenes and individual rendering passes")
    options.add_argument("--verify-gpu-p95-ms", type=positive_ms,
                         help="require hardware scene timer samples within this p95 budget")
    options.add_argument("--verify-frame-limit", type=int,
                         help="end with a sample result after this many presentation intervals")
    settings, rest = options.parse_known_args()
    if settings.verify_frame_limit is not None and settings.verify_frame_limit < 1:
        options.error("--verify-frame-limit must be positive")
    if settings.verify_p95_ms or settings.verify_max_ms or settings.verify_gpu_p95_ms or settings.verify_frame_limit:
        settings.verify_frames = True
    frames = FrameSample(settings.verify_gpu_passes) if settings.verify_frames or settings.verify_gpu_passes else None
    revision = source_revision() if frames else None
    sys.argv[1:] = rest
    poll = RainierView.poll
    anchor = started = wall_started = last_progress = None
    longest_stop = 0.
    impacts = []
    active_view = None

    def trace_contact(function, index, source):
        # Capture the actual collision substep, before the pilot disengages.
        def contact(*args, **kwargs):
            road = args[index]
            damage, speed = road.damage, road.speed
            hit = function(*args, **kwargs)
            if road.damage > damage:
                impacts.append(dict(source=source, position=coordinates(road.x, road.z),
                                    speed_mps=round(speed, 2), leg=getattr(road.autopilot, 'leg', None),
                                    deck=getattr(road.bridge_roads, 'deck', None),
                                    damage_added=round(road.damage - damage, 4)))
                del impacts[:-8]
            return hit
        return contact

    def observe(view, owner):
        nonlocal anchor, started, wall_started, last_progress, longest_stop, active_view
        active_view = view
        if settings.verify_lighting:
            view.lighting_quality = settings.verify_lighting
        if settings.verify_night:
            view.time_mode = 2
        driver = view.road
        manual = driver and driver.autopilot and not driver.crossing and (
            bool(driver.keys) or any(abs(v) > .12 for v in (*driver.drag, *view.pad_sticks[:2])))
        try:
            if frames:
                before = time.monotonic()
            poll(view, owner)
            if frames:
                frames.poll_time += time.monotonic() - before
        except Exception:
            traceback.print_exc()
            raise SystemExit("Road trip failed during the scene update")
        if view.travel_error:
            raise SystemExit(view.travel_error)
        road = view.road
        if not road or not road.trip:
            return
        position = road.x, road.z
        if started is None:
            wall_started = time.monotonic()
            started = last_progress = view.age
            anchor = position
        if math.dist(anchor, position) > 4.:
            anchor, last_progress = position, view.age
        stopped = view.age - last_progress
        longest_stop = max(longest_stop, stopped)
        level_error = wrong_road_level(road, view.terrain_height, view.walk_height)
        if road.disabled:
            result = "disabled"
        elif level_error:
            result = "wrong road level"
        elif road.autopilot is None and manual:
            result = "manual takeover"
        elif road.autopilot is None:
            result = "arrived" if view.photo_hint.startswith("Arrived") else "disengaged"
        elif stopped >= 180.:
            result = "stalled"
        elif settings.verify_frame_limit and len(frames.frame) >= settings.verify_frame_limit:
            result = "sampled"
        else:
            return
        elapsed = time.monotonic() - wall_started
        simulated = view.age - started
        report = frames.report(owner, revision) if frames else {}
        failures = budget_failures(report, settings.verify_p95_ms, settings.verify_max_ms, settings.verify_gpu_p95_ms)
        if failures:
            report["budget_failures"] = failures
        print(json.dumps(dict(result=result, destination=road.trip.name,
                              position=coordinates(*position),
                              distance_to_destination_m=round(math.dist(position, road.trip.route[-1]), 1),
                              lighting=view.lighting_quality, night=view.time_mode == 2,
                              requested_rate=road.trip.rate, wall_seconds=round(elapsed, 2),
                              achieved_rate=round(simulated / elapsed, 2) if elapsed > 0 else None,
                              simulated_seconds=round(simulated, 1),
                              longest_stop_seconds=round(longest_stop, 1),
                              damage=round(road.damage, 4), impacts=impacts, **(level_error or {}),
                              **({"stop": stop_snapshot(view)} if result == "stalled" else {}),
                              **({"frames": report} if frames else {}))), flush=True)
        raise SystemExit(0 if result in ("arrived", "sampled") and not failures else 1)

    with tempfile.TemporaryDirectory() as state, patch.object(RainierView, "poll", observe), ExitStack() as stack:
        stack.enter_context(patch.object(Traffic, 'strike', trace_contact(Traffic.strike, 1, 'traffic')))
        stack.enter_context(patch.object(vehicle_impact, 'strike_scenery',
                                         trace_contact(vehicle_impact.strike_scenery, 0, 'scenery')))
        if frames:
            frames.trace_phases(stack, RainierView)
            present = run.shared.Platform.present
            traced_context = None
            def timed_present(platform, complete):
                nonlocal traced_context
                ctx = platform.gpu_context
                if ctx is not traced_context:
                    traced_context = ctx
                    swap = ctx.present
                    def timed_swap(text):
                        start = time.monotonic()
                        result = swap(text)
                        frames.swap_time += time.monotonic() - start
                        return result
                    stack.enter_context(patch.object(ctx, "present", timed_swap))
                before = time.monotonic()
                if active_view is not None:
                    active_view.native_draw_ms = None
                rendered = present(platform, complete)
                if rendered and started is not None:
                    columns, rows = platform.renderer.size
                    native = getattr(active_view, "native_draw_ms", None)
                    frames.record(before, time.monotonic(), (columns*8, rows*16), native or 0.)
                    frames.scenery(active_view)
                return rendered
            stack.enter_context(patch.object(run.shared.Platform, "present", timed_present))
            gc.callbacks.append(frames.collection)
            stack.callback(gc.callbacks.remove, frames.collection)
        sys.argv.extend(["--state", state])
        run.main()
    raise SystemExit("Road trip closed before arrival")


if __name__ == "__main__":
    main()
