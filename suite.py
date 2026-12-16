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
from config import PASSWORD_FILE


def identity():
    uid, gid = int(os.getenv('PUID','1000')), int(os.getenv('PGID','1000'))
    if not (0 < uid < 2**31 and 0 < gid < 2**31):
        raise ValueError('PUID 和 PGID 必须是非 root 用户和组的正整数 ID')
    return uid,gid


def prepare():
    uid,gid=identity()
    if not os.path.ismount('/library'):
        raise SystemExit('请检查曲库挂载目录 /library')
    for path in ('/state','/triproot/state','/webroot/records','/webroot/panel','/triproot/music'):
        if not os.path.ismount(path):
            raise SystemExit('缺少数据挂载 '+path)
    for path in ('/state','/state/records','/state/panel','/triproot/state'):
        if not Path(path).is_dir() or Path(path).is_symlink():
            raise SystemExit('无效数据目录 '+path)
        if os.stat(path).st_uid==0:
            os.chown(path,uid,gid,follow_symlinks=False)
    if not PASSWORD_FILE.is_file() or not PASSWORD_FILE.read_text('utf8').rstrip('\r\n'):
        raise SystemExit('请提供非空的 LXServer 密码文件')


def isolated(root, script):
    # Load native dependencies before dropping the container filesystem.
    import bz2, encodings.idna, hashlib, http.server, lzma, ssl, unicodedata, zipfile
    stdlib = Path(sysconfig.get_path('stdlib'))
    target = Path(root) / stdlib.relative_to('/')
    if not (target / '.ready').exists():
        shutil.copytree(stdlib, target, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('site-packages', '__pycache__'))
        if script=='rotate.py':
            import mutagen
            shutil.copytree(Path(mutagen.__file__).parent, target/'mutagen', dirs_exist_ok=True)
        (target / '.ready').touch()
    if script=='server.py':
        for name in ('/etc/hosts','/etc/resolv.conf','/etc/ssl/certs/ca-certificates.crt'):
            dest=Path(root)/name.lstrip('/')
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(name,dest)
        os.environ['SSL_CERT_FILE']='/etc/ssl/certs/ca-certificates.crt'
    uid,gid=identity()
    os.chroot(root)
    os.chdir('/')
    os.setgroups([])
    os.setgid(gid)
    os.setuid(uid)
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
        uid,gid=identity()
        children.append(subprocess.Popen([sys.executable,'/app/main.py'],start_new_session=True,
                                         user=uid,group=gid,extra_groups=[]))
        for args in ([__file__,'web'], [__file__,'commute']):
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
        prepare()
        supervise()
    elif sys.argv[1]=='web':
        isolated('/webroot','server.py')
    elif sys.argv[1]=='commute':
        isolated('/triproot','rotate.py')
    else:
        raise SystemExit('unknown service')
