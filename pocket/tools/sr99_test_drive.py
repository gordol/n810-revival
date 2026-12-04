"""Start a manual SR 99 drive with the installed Puget Sound scenery."""
import argparse
import sys
import tempfile
from pathlib import Path

# Positions on the incoming lane, 17 m before the approach used by the replay.
STARTS = {
    "northbound": (-11812.0285, 40503.0690, -0.06925324),
    "southbound": (-12519.7806, 43763.9897, -2.87064580),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direction", choices=STARTS)
    args, game_args = parser.parse_known_args()
    graphics = Path(__file__).resolve().parents[1] / "graphics"
    sys.path.insert(0, str(graphics))
    import run
    from pnw.scene import RainierView

    normal_poll = RainierView.poll

    def start_at_approach(view, owner):
        if view.road and view.regional and view.world and view.traffic_bridges and not view.travel_job:
            car = view.road
            car.x, car.z, car.heading = STARTS[args.direction]
            car.chase_heading = car.heading
            car.speed = 0.0
            car.bridge_roads = None
            owner.x, owner.z = car.x, car.z
            RainierView.poll = normal_poll
            print(f"Ready to drive SR 99 {args.direction}.", flush=True)
        return normal_poll(view, owner)

    RainierView.poll = start_at_approach
    try:
        with tempfile.TemporaryDirectory() as state:
            sys.argv = ["run.py", "--outing", "tacoma-car", "--state", state,
                        "--no-local-services", *game_args]
            run.main()
    finally:
        RainierView.poll = normal_poll


if __name__ == "__main__":
    main()
