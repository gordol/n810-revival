"""Open and use the mobile floatplane wheel while a mapped merge sign is visible."""
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch


def main():
    graphics = Path(__file__).resolve().parents[2] / 'graphics'
    subprocess.run([sys.executable, str(graphics / 'build.py'), '--runtime-only'], check=True)
    sys.path.insert(0, str(graphics))
    import run
    from pnw.scene import RainierView

    poll = RainierView.poll
    step_traffic = RainierView.step_traffic
    touches = iter((('wheel', True), ('fast', False), ('wheel', True), ('wheel', False)))

    def traffic_with_sign(view, x, z, *args):
        frame = step_traffic(view, x, z, *args)
        view.traffic.merge_signs = [((x+5, z), x, z, -.4, None, 1)]
        return frame

    def tap_wheel(view, owner):
        poll(view, owner)
        if view.error or view.travel_error:
            raise SystemExit(view.error or view.travel_error)
        if not view.glider or view.frame_camera is None:
            return
        action, expected = next(touches, (None, None))
        if action is None:
            raise SystemExit(0)
        _, _, w, h = view.host.bounds(view.host.window(view.name))
        width, height = w-2, h-3
        box = next(box for key, _, box in view.glider.controls(width, height) if key == action)
        x, y, bw, bh = box
        view.scene_tap(x+bw/2, y+bh/2, width, height)
        assert view.glider.menu == expected, action

    with tempfile.TemporaryDirectory() as state, patch.object(RainierView, 'poll', tap_wheel), \
            patch.object(RainierView, 'step_traffic', traffic_with_sign):
        sys.argv.extend(['--mobile-shell', '--outing', 'seaplane', '--allow-software',
                         '--no-local-services', '--state', state, '--seconds', '70'])
        run.main()
    raise SystemExit('Timed out waiting for the floatplane menu')


if __name__ == '__main__':
    main()
