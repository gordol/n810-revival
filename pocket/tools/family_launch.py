"""Launch Pocket with staged stable releases and bounded crash recovery."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
REPO = 'https://github.com/gordol/n810-revival.git'
LATEST = 'https://api.github.com/repos/gordol/n810-revival/releases/latest'


def release_tag():
    with urlopen(Request(LATEST, headers={'User-Agent': 'Pocket-family-launcher'}), timeout=4) as reply:
        release = json.load(reply)
    tag = release['tag_name']
    if release['draft'] or release['prerelease'] or not re.fullmatch(r'v(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}', tag):
        return None
    return tag


def git(*args, cwd=ROOT):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True, timeout=90,
                                   env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'}).strip()


def record(path, state):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state))
    tmp.replace(path)


def staged(root, state, tag):
    if not tag or tag in (state.get('failed'), state.get('tag')):
        return None
    if state.get('tag') and tuple(map(int, tag[1:].split('.'))) <= tuple(map(int, state['tag'][1:].split('.'))):
        return None
    # Fetch one stable release from the project's HTTPS origin. The launcher
    # accepts descendants of the installed build, including on first adoption.
    ref = 'refs/pocket-family/releases/' + tag
    git('fetch', '--no-tags', REPO, 'refs/tags/' + tag + ':' + ref)
    commit = git('rev-parse', ref + '^{commit}')
    base = state.get('good') or git('rev-parse', 'HEAD')
    if commit == base or git('merge-base', base, commit) != base:
        return None
    path = root / commit
    if not path.exists():
        git('worktree', 'add', '--detach', str(path), commit)
    if git('rev-parse', 'HEAD', cwd=path) != commit or git('status', '--porcelain', '--untracked-files=no', cwd=path):
        raise ValueError('release checkout has local changes')
    return commit


def launch(checkout, recovery, outing):
    phone = 'com.termux' in os.environ.get('PREFIX', '') or os.getenv('POCKET_TERMUX') == '1'
    options = ['--mobile-shell'] if phone else []
    env = os.environ.copy()
    if recovery:
        options.extend(['--minimal', '--no-save', '--effect-backend', 'cpu'])
        if phone:
            env.update(GALLIUM_DRIVER='llvmpipe', LIBGL_ALWAYS_SOFTWARE='1',
                       MESA_LOADER_DRIVER_OVERRIDE='swrast')
            options.append('--allow-software')
    elif outing:
        options.extend(['--outing', outing])
    cmd = ['make', '-C', str(checkout / 'pocket'), 'termux-gui' if phone else 'gui',
           'EXTRA=' + ' '.join(options)]
    if recovery:
        cmd.append('REGIONAL_SCENERY=bundled')
    return subprocess.call(cmd, env=env)


def play(root, state, tag, candidate, outing):
    path = root / 'state.json'
    previous = root / state['good'] if state.get('good') else ROOT
    if candidate:
        state['pending'] = tag
        record(path, state)
    status = launch(root / candidate if candidate else previous, False, outing)
    if candidate:
        state.pop('pending')
        if status == 0:
            state.update(good=candidate, tag=tag)
        else:
            state['failed'] = tag
        record(path, state)
    if status:
        print('Pocket closed unexpectedly. Opening Home.', flush=True)
        return launch(previous, True, None)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--outing', type=lambda s: s if re.fullmatch('[a-z0-9-]+', s) else parser.error('invalid outing'))
    args = parser.parse_args()
    root = Path(os.getenv('XDG_DATA_HOME') or Path.home()/'.local/share') / 'pocket/family'
    root.mkdir(parents=True, exist_ok=True)
    with (root/'lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Pocket is already open.')
            return 0
        path = root/'state.json'
        state = json.loads(path.read_text()) if path.exists() else {}
        if 'pending' in state:
            state['failed'] = state.pop('pending')
            record(path, state)
        tag = candidate = None
        if not args.offline:
            try:
                tag = release_tag()
                candidate = staged(root, state, tag)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                print(f'Using installed Pocket. Release check: {error}', file=sys.stderr)
        return play(root, state, tag, candidate, args.outing)


if __name__ == '__main__':
    raise SystemExit(main())
