"""PID 1 for the three NAS jobs. Run with the bind mounts in compose.yaml."""
import os
import runpy
import shutil
import signal
import subprocess
import sys
import sysconfig
import time
from pathlib import Path


def isolated(root, script):
    # Load native dependencies before dropping the container filesystem.
    import bz2, encodings.idna, hashlib, http.server, lzma, ssl, unicodedata, zipfile
    stdlib = Path(sysconfig.get_path('stdlib'))
    target = Path(root) / stdlib.relative_to('/')
    if not (target / '.ready').exists():
        shutil.copytree(stdlib, target, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('site-packages', '__pycache__'))
        (target / '.ready').touch()
    os.chroot(root)
    os.chdir('/')
    sys.path.insert(0, '/app')
    runpy.run_path('/app/'+script, run_name='__main__')


def supervise():
    children = []
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        for args in (['/app/main.py'], [__file__,'web'], [__file__,'commute']):
            children.append(subprocess.Popen([sys.executable,*args], start_new_session=True))
        while not stopping:
            for child in children:
                if child.poll() is not None:
                    # Docker's restart policy restores all three together.
                    raise SystemExit(f'{child.args} exited with {child.returncode}')
            time.sleep(.5)
    finally:
        for child in children:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for child in children:
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__=='__main__':
    if len(sys.argv)==1:
        supervise()
    elif sys.argv[1]=='web':
        isolated('/webroot','server.py')
    elif sys.argv[1]=='commute':
        isolated('/triproot','rotate.py')
    else:
        raise SystemExit('unknown service')
