"""Run a prepared road trip unattended and report arrival, a stall or a disabled car."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
from unittest.mock import patch


def wrong_road_level(road, terrain, wheel_height):
    """Detect a car traveling under or over a uniquely matched stretch of its route."""
    from pnw.road_autopilot import projection
    from pnw.traffic import BODY_SIZE

    pilot, bridges = road.autopilot, road.bridge_roads
    if pilot is None or bridges is None:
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


def main():
    graphics = Path(__file__).resolve().parents[2] / "graphics"
    subprocess.run([sys.executable, str(graphics / "build.py"), "--runtime-only"], check=True)
    sys.path.insert(0, str(graphics))
    import run
    from pnw.scene import RainierView
    from pnw.street_map import coordinates

    options = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    options.add_argument("--verify-lighting", choices=("Low", "Auto", "High"))
    options.add_argument("--verify-night", action="store_true")
    settings, rest = options.parse_known_args()
    sys.argv[1:] = rest
    poll = RainierView.poll
    anchor = started = wall_started = last_progress = None
    longest_stop = 0.

    def observe(view, owner):
        nonlocal anchor, started, wall_started, last_progress, longest_stop
        if settings.verify_lighting:
            view.lighting_quality = settings.verify_lighting
        if settings.verify_night:
            view.time_mode = 2
        try:
            poll(view, owner)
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
        elif road.autopilot is None:
            result = "arrived" if view.photo_hint.startswith("Arrived") else "disengaged"
        elif stopped >= 180.:
            result = "stalled"
        else:
            return
        elapsed = time.monotonic() - wall_started
        simulated = view.age - started
        print(json.dumps(dict(result=result, destination=road.trip.name,
                              position=coordinates(*position),
                              distance_to_destination_m=round(math.dist(position, road.trip.route[-1]), 1),
                              lighting=view.lighting_quality, night=view.time_mode == 2,
                              requested_rate=road.trip.rate, wall_seconds=round(elapsed, 2),
                              achieved_rate=round(simulated / elapsed, 2) if elapsed > 0 else None,
                              simulated_seconds=round(simulated, 1),
                              longest_stop_seconds=round(longest_stop, 1),
                              damage=round(road.damage, 4), **(level_error or {}))), flush=True)
        raise SystemExit(0 if result == "arrived" else 1)

    with tempfile.TemporaryDirectory() as state, patch.object(RainierView, "poll", observe):
        sys.argv.extend(["--state", state])
        run.main()
    raise SystemExit("Road trip closed before arrival")


if __name__ == "__main__":
    main()
