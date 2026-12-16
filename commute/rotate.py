"""Publish a rotation manifest, consumed by the native music playlist worker."""
import json
import os
import random
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import mutagen

TZ = timezone(timedelta(hours=8))
MUSIC = Path('/music')
STATE = Path('/state')


def period(now):
    # Local 04:00 is the start of each new delivery day.
    day = (now.astimezone(TZ)-timedelta(hours=4)).date()
    while day.weekday() not in (2,6):
        day -= timedelta(days=1)
    return day.isoformat(), 4 if day.weekday()==2 else 3


def choose(files, seen, seconds, read_duration, limit=175):
    pool = list(files)
    random.shuffle(pool)
    pool.sort(key=lambda name: seen.get(name,''))
    total = 0
    selected = []
    for name in pool:
        try:
            length = read_duration(name)
        except (OSError,mutagen.MutagenError,ValueError,AttributeError):
            continue
        if not 0 < length < 86400:
            continue
        total += length
        selected.append(name)
        if total >= seconds or len(selected)>=limit:
            return selected, round(total)
    raise RuntimeError('Not enough readable music, keeping previous selection')


def plan(slot,days,old):
    prefs=STATE/'preferences.json'
    skip=set(json.loads(prefs.read_text('utf8'))['skip']) if prefs.exists() else set()
    files = {p.name:p for p in MUSIC.iterdir()
             if p.name not in skip and p.suffix.lower() in ('.flac','.mp3','.m4a') and not p.is_symlink() and p.is_file()}
    if not files and not old:
        return None
    seen = old.get('seen',{})
    # A small library may rotate, but a missing mount must not shrink an existing list.
    limit = min(175,max(len(files),len(old.get('tracks',[]))))
    names,seconds = choose(files,seen,days*140*60,lambda n:mutagen.File(files[n]).info.length,limit)
    return dict(slot=slot,seconds=seconds,bytes=sum(files[n].stat().st_size for n in names),
                tracks=names,seen={**seen,**dict.fromkeys(names,slot)})


def save(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(path)


def refresh(now):
    slot, days = period(now)
    latest = STATE/'rotation.json'
    old = json.loads(latest.read_text('utf8')) if latest.exists() else {}
    prefs=STATE/'preferences.json'
    config=json.loads(prefs.read_text('utf8')) if prefs.exists() else {}
    if config.get('hold'):
        return
    request=config.get('refresh','')
    if old.get('slot','').split('_')[0]==slot and old.get('refresh','')==request:
        return
    if old.get('slot','').split('_')[0]==slot:
        slot+='_'+str(request)
    new = plan(slot,days,old)
    if new is None:
        return
    new['refresh']=request
    save(latest,new)
    status = STATE/('batch-{slot}-{count}-{seconds}-{bytes}'.format(count=len(new['tracks']),**new))
    status.touch()
    for p in STATE.glob('batch-*'):
        if p!=status and p.is_file() and p.stat().st_size==0:
            p.unlink()
    print(status.name,flush=True)


if __name__=='__main__':
    if os.getuid()==0:
        raise SystemExit('Run the rotation worker via suite.py')
    os.umask(0o022)
    while True:
        try:
            refresh(datetime.now(TZ))
            (STATE/'rotation-error').unlink(missing_ok=True)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            (STATE/'rotation-error').write_text(type(exc).__name__)
        time.sleep(60-time.time()%60)
