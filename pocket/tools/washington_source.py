"""Persistent statewide source shared by map and scenery builders."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

SOURCE = 'https://download.geofabrik.de/north-america/us/washington-latest.osm.pbf'
MAP_DATA = Path(__file__).resolve().parents[1] / 'data'


def saved_map_source(url):
    """Find a completed pre-cache maps download, including a configured path."""
    selected = MAP_DATA / 'map-area.json'
    source = MAP_DATA / 'downloads/region.osm.pbf'
    try:
        if selected.is_file():
            source = Path(json.loads(selected.read_text()).get('source', source))
        receipt = json.loads(source.with_suffix(source.suffix + '.source.json').read_text())
        if receipt.get('url') == url and source.is_file():
            with source.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest() == receipt.get('sha256'):
                    return source
    except (OSError, TypeError, ValueError):
        pass
    return None


def cached_state(source=None, existing=None, *, region='washington'):
    """Retain the statewide source independently of derived pack versions."""
    supplied=os.environ.get('WASHINGTON_PBF') if region == 'washington' else None
    if supplied:
        path=Path(supplied).expanduser().resolve()
        if not path.is_file():raise SystemExit(f'Washington extract does not exist: {path}')
        return path
    if source is None:
        if region == 'washington':
            source = os.environ.get('POCKET_WASHINGTON_PBF_URL') or SOURCE
        else:
            source = f'https://download.geofabrik.de/north-america/us/{region}-latest.osm.pbf'
    cache=Path(os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache')/'pocket/rainier-walk'
    cache.mkdir(parents=True,exist_ok=True)
    key=hashlib.sha256(source.encode()).hexdigest()[:16]
    target=cache/f'{region}-{key}.osm.pbf'
    partial=target.with_suffix('.part')
    with target.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if target.is_file():
            print(f'Reusing statewide OpenStreetMap source from {target}',flush=True)
            return target
        if existing is None:existing=saved_map_source(source)
        if existing is not None and existing.is_file():
            # The caller has verified the source receipt matches this URL.
            try:os.link(existing.resolve(),target)
            except OSError:
                shutil.copyfile(existing,partial)
                partial.replace(target)
            return target
        print(f'Caching statewide OpenStreetMap source at {target}',flush=True)
        command=['curl','--fail','--location','--retry','3','--output',str(partial)]
        if partial.exists() and partial.stat().st_size:
            result=subprocess.run(command+['--continue-at','-',source])
            if result.returncode==33:  # Server declined a range request.
                subprocess.run(command+[source],check=True)
            else:result.check_returncode()
        else:subprocess.run(command+[source],check=True)
        # Scan before publishing: an interrupted transfer may span upstream updates.
        result=subprocess.run(['osmium','fileinfo','-e',partial,'-F','pbf'],stdout=subprocess.DEVNULL)
        if result.returncode:
            partial.unlink(missing_ok=True)
            raise SystemExit(f'Incomplete {region} source; retry to download a fresh copy.')
        partial.replace(target)
    return target
