"""Start a manual SR 99 drive with a temporary save."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direction", choices=("northbound", "southbound"))
    args, game_args = parser.parse_known_args()
    gui = Path(__file__).resolve().parents[1] / "graphics" / "gui.py"
    env = os.environ.copy()
    if sys.platform == "darwin":
        env.setdefault("SDL_RENDER_DRIVER", "opengl")
    with tempfile.TemporaryDirectory() as state:
        return subprocess.call(
            [sys.executable, str(gui), "--outing", f"sr99-{args.direction}",
             "--state", state, "--no-local-services", *game_args],
            env=env,
        )


if __name__ == "__main__":
    sys.exit(main())
