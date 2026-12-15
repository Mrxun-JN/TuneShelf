"""Follow the existing rotation. Authenticate as the explicitly bound music user."""
from music import CONFIG, Problem, client, refresh_missing, sync
from pathlib import Path
import json
import os
import time
import traceback


def flag(status):
    current=CONFIG/('status-'+status)
    if not current.exists():
        current.touch()
    for old in CONFIG.glob('status-*'):
        if old!=current and old.is_file() and old.stat().st_size==0:
            old.unlink()


def once():
    binding=CONFIG/'binding.json'
    if not binding.is_file() or binding.is_symlink():
        raise Problem('login-required')
    if binding.stat().st_mode & 0o077:
        binding.chmod(0o600)
    auth=json.loads(binding.read_text('utf8'))
    batch=json.loads(Path('/rotation/rotation.json').read_text('utf8'))
    state=CONFIG/'managed.json'
    if state.exists():
        known=json.loads(state.read_text('utf8'))
        if known.get('slot')==batch['slot'] and known.get('account')==auth['account']:
            return batch['slot']+'-synced-'+str(known['count'])
    api=client(auth['token'])
    try:
        count=sync(api,batch,auth['account'],state)
    except Problem as exc:
        if str(exc).startswith('unmatched-'):
            refresh_missing(api,batch['slot'],CONFIG/'rescan.json')
        raise
    return batch['slot']+'-synced-'+str(count)


if __name__=='__main__':
    os.setgroups([])
    os.setgid(1000)
    os.setuid(1000)
    os.umask(0o077)
    CONFIG.chmod(0o700)
    while True:
        try:
            flag(once())
            time.sleep(40)
        except Problem as exc:
            flag(str(exc))
            time.sleep(60 if str(exc).startswith('unmatched-') else 600)
        except Exception as exc:
            flag('failed-'+type(exc).__name__+'-'+str(traceback.extract_tb(exc.__traceback__)[-1].lineno))
            time.sleep(300)
