"""Keep snow visible as a delayed aerial tile replaces the town's bundled ground."""
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
from unittest.mock import patch


def main():
    graphics = Path(__file__).resolve().parents[2] / 'graphics'
    subprocess.run([sys.executable, str(graphics / 'build.py'), '--runtime-only'], check=True)
    sys.path.insert(0, str(graphics))
    import run
    from PIL import Image, ImageStat
    from pnw import terrain, town_walk
    from pnw.weather import SEASONS

    area = town_walk.TOWNS['leavenworth']
    position = terrain.location('sound', area.latitude, area.longitude)
    key = tuple(2 * round(v/terrain.PATCH_WIDTH) for v in position)
    slot = (key[0]//2)%5 + 5*((key[1]//2)%5)
    tile_allowed = Event()

    def aerial(request, field, source, pixels):
        if request != key or not tile_allowed.wait(timeout=30):
            raise OSError('No fixture at this location')
        relief = terrain.relief_mesh(key, field, [356]*(129*129))
        return bytes((44, 110, 42)) * (512*512), relief

    present = run.shared.Platform.present
    measured = []

    def sample(platform, complete):
        result = present(platform, complete)
        view = next((v for v in platform.pixel_apps if v.name == 'Rainier walk'), None)
        if not result or not view or view.outing != 'leavenworth' or not view.frame_camera:
            return result
        if measured and slot not in view.elevation.tiles:
            return result
        w, h = platform.renderer.size
        image = Image.frombytes('RGB', (w*8, h*16), bytes(platform.gpu_context.capture()), 'raw', 'BGR;16')
        # The foreground below the gazebo is open park ground.
        lawn = image.crop((image.width*.35, image.height*.70, image.width*.60, image.height*.83))
        rgb = ImageStat.Stat(lawn).median
        measured.append(rgb)
        if len(measured) == 1:
            assert slot not in view.elevation.tiles and min(rgb) > 140, measured
            tile_allowed.set()
        elif len(measured) == 2:
            assert max(abs(a-b) for a,b in zip(measured[0], rgb)) < 35, measured
            view.season = SEASONS.index('Summer')
        else:
            assert rgb[1] > 1.5*rgb[0] and rgb[2] < 100, measured
            print('Winter before and after tile upload, then summer:', measured)
            raise SystemExit(0)
        return result

    with tempfile.TemporaryDirectory() as state, patch.object(terrain, 'load_surface', aerial), \
            patch.object(run.shared.Platform, 'present', sample), patch.dict(
                'os.environ', POCKET_TERRAIN_OFFLINE='1'):
        sys.argv.extend(['--mobile-shell', '--outing', 'leavenworth', '--season', 'Winter',
                         '--allow-software', '--no-local-services', '--state', state, '--seconds', '70'])
        run.main()
    raise SystemExit('Timed out waiting for the winter ground checks')


if __name__ == '__main__':
    main()
