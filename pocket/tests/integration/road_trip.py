"""Run a prepared road trip unattended and report arrival, a stall or a disabled car."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import traceback
from unittest.mock import patch


def main():
    graphics = Path(__file__).resolve().parents[2] / "graphics"
    subprocess.run([sys.executable, str(graphics / "build.py"), "--runtime-only"], check=True)
    sys.path.insert(0, str(graphics))
    import run
    from pnw.scene import RainierView
    from pnw.street_map import coordinates

    poll = RainierView.poll
    anchor = started = last_progress = None
    longest_stop = 0.

    def observe(view, owner):
        nonlocal anchor, started, last_progress, longest_stop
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
            started = last_progress = view.age
            anchor = position
        if math.dist(anchor, position) > 4.:
            anchor, last_progress = position, view.age
        stopped = view.age - last_progress
        longest_stop = max(longest_stop, stopped)
        if road.disabled:
            result = "disabled"
        elif road.autopilot is None:
            result = "arrived" if view.photo_hint.startswith("Arrived") else "disengaged"
        elif stopped >= 180.:
            result = "stalled"
        else:
            return
        print(json.dumps(dict(result=result, destination=road.trip.name,
                              position=coordinates(*position),
                              distance_to_destination_m=round(math.dist(position, road.trip.route[-1]), 1),
                              simulated_seconds=round(view.age-started, 1),
                              longest_stop_seconds=round(longest_stop, 1),
                              damage=round(road.damage, 4))), flush=True)
        raise SystemExit(0 if result == "arrived" else 1)

    with tempfile.TemporaryDirectory() as state, patch.object(RainierView, "poll", observe):
        sys.argv.extend(["--state", state])
        run.main()
    raise SystemExit("Road trip closed before arrival")


if __name__ == "__main__":
    main()
