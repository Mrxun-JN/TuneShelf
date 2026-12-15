"""LXServer music -> fnOS. No delete or update operation on library tracks."""
import hashlib, json, os, re, shutil, subprocess, tempfile, time, unicodedata
from pathlib import Path
from urllib import request, parse, error
from collections import Counter

APP = Path(__file__).resolve().parent
import mutagen
from mutagen.flac import FLAC
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4

LIB = Path('/library')
STATE = Path('/state')
MANUAL = Path('/manual')
BASE = 'http://lxserver.invalid:9527/api/'
HISTORY = {'wy_'+i for i in json.loads((APP/'baseline.json').read_text())}
HEADERS = {'Content-Type':'application/json','x-user-name':'music'}

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None
http = request.build_opener(request.ProxyHandler({}),NoRedirect())

def api(route, body=None, retry=True):
    payload = json.dumps(body).encode() if body is not None else None
    try:
        with http.open(request.Request(BASE+route,payload,HEADERS),timeout=30) as r:
            return json.loads(r.read(32000000))
    except error.HTTPError as exc:
        if exc.code not in (401,403) or not retry:
            raise
        HEADERS.pop('x-user-token',None)
        login = api('user/login',dict(username='music',password=(STATE/'login').read_text()),False)
        HEADERS['x-user-token'] = login['token']
        return api(route,body,False)

def key(s):
    meta = s.get('meta') or {}
    src = s.get('source','')
    sid = str(s.get('songmid') or meta.get('songmid') or meta.get('songId') or s.get('id') or '').removeprefix(src+'_')
    if src not in ('wy','tx','kg','kw','mg') or not re.fullmatch(r'[\w-]{1,100}',sid):
        raise ValueError('id')
    return src+'_'+sid

def playlist(source, playlist_id):
    if source not in ('wy','tx','kg','kw','mg') or not playlist_id:
        raise ValueError('source')
    songs = {}
    count = 0
    for page in range(1,101):
        query = parse.urlencode(dict(source=source,id=playlist_id,page=page))
        r = api('music/songList/detail?'+query)
        total = int(r.get('total',len(r['list'])))
        before = len(songs)
        for s in r['list']:
            s['source'] = s.get('source') or source
            songs[key(s)] = s
        count += len(r['list'])
        if count == total and total and len(songs)>before:
            return list(songs.values())
        if count > total or before == len(songs):
            break
        time.sleep(.5)
    raise ValueError('incomplete')

LIKED_PID = '0'  # Unconfigured placeholder

def favorites():
    return playlist('wy',LIKED_PID)

def groups():
    return [g for g in api('user/list')['userList'] if g.get('sourceListId') or g.get('name')=='点歌']

def singles():
    idx = MANUAL/'music_index.json'
    if not idx.exists():
        return []
    rows = json.loads(idx.read_text())
    results = []
    for s in rows.values():
        name = s.get('filename','')
        p = MANUAL/name
        if not name or p.name!=name or p.is_symlink() or not p.is_file():
            continue
        st = p.stat()
        if st.st_size==s.get('size') and time.time()-st.st_mtime>30:
            results.append((s,p))
    return results

def clean(v):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', v).strip().rstrip('. ')

def norm(v):
    return re.sub(r'[\s_、&/／,，;；]+','',unicodedata.normalize('NFKC',v).casefold())

def stem(s):
    title, artist = clean(s['name']),clean(s['singer'])
    if not title or not artist:
        raise ValueError('metadata')
    result = title+' - '+artist
    if len(result.encode())>245:
        raise ValueError('long')
    return result

def duration(s):
    parts = str(s.get('interval','')).split(':')
    if len(parts) not in (2,3):
        raise ValueError('duration')
    return sum(int(x)*60**i for i,x in enumerate(reversed(parts)))

def audio(p):
    a = mutagen.File(p, easy=True)
    ext = next((e for cls,e in [(FLAC,'.flac'),(MP3,'.mp3'),(MP4,'.m4a')] if isinstance(a,cls)),None)
    if not ext or not a.info.length:
        raise ValueError('format')
    md = getattr(a.info,'md5_signature',None)
    return ext, a.info.length, md, a

def files():
    names, hashes, sizes = {}, {}, {}
    for p in LIB.rglob('*'):
        if p.suffix.lower() not in ('.flac','.mp3','.m4a','.wav','.ogg','.ape','.aac','.opus') or p.is_symlink() or not p.is_file():
            continue
        names[norm(p.stem)] = p
        sizes.setdefault(p.stat().st_size,[]).append(p)
        if p.suffix.lower()=='.flac':
            with p.open('rb') as f:
                b = f.read(42)
            if b[:4]==b'fLaC' and any(b[26:42]):
                hashes[int.from_bytes(b[26:42],'big')] = p
    return names, hashes, sizes

def fetch(s,quality,target):
    data = api('music/url',dict(songInfo=s,quality=quality,enableAutoSwitchApiSource=True))
    u = parse.urlsplit(data.get('url') or '')
    allowed = ('.music.126.net','.music.163.com','.qq.com','.qqmusic.com','.kuwo.cn','.kugou.com','.kugou.net')
    if u.scheme not in ('http','https') or not (u.hostname or '').endswith(allowed) or u.port or u.username or u.password:
        raise ValueError('source')
    with http.open(u._replace(scheme='https').geturl(),timeout=40) as r:
        size = int(r.headers.get('Content-Length',0))
        if r.status!=200 or not 100000 < size <= 200000000:
            raise ValueError('size')
        with target.open('wb') as f:
            shutil.copyfileobj(r,f,256*1024)
        if target.stat().st_size!=size:
            raise ValueError('partial')

def check(p,s,quality):
    ext, seconds, md, a = audio(p)
    if quality=='flac' and ext!='.flac':
        raise ValueError('lossy')
    if seconds<10 or abs(seconds-duration(s))>2.5:
        raise ValueError('length')
    for tag,k in [('title','name'),('artist','singer')]:
        value = norm(''.join(a.get(tag,[])))
        if value and value!=norm(s[k]):
            raise ValueError(tag)
    if key(s) in STRICT and (not a.get('artist') or not a.get('title') or
                             (a.get('album') and s.get('albumName') and norm(a['album'][0])!=norm(s['albumName']))):
        raise ValueError('untagged')
    fmt = {'.flac':'flac','.mp3':'mp3','.m4a':'mov'}[ext]
    subprocess.run([str(STATE/'ffmpeg'),'-nostdin','-v','error','-xerror','-protocol_whitelist','file',
                    '-f',fmt,'-i',str(p),'-map','0:a:0','-f','null','-'],
                   capture_output=True,check=True,timeout=100)
    return ext, md

def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').digest()

def publish(src,dest):
    if dest.parent!=LIB or src.is_symlink():
        raise ValueError('unsafe')
    # A hard link exposes a fully verified file and fails if any target exists.
    with tempfile.NamedTemporaryFile(dir=LIB,prefix='.lx-',suffix='.part',delete=False) as f:
        tmp = Path(f.name)
        try:
            with src.open('rb') as r:
                shutil.copyfileobj(r,f)
            f.flush()
            os.fsync(f.fileno())
            if digest(src)!=digest(tmp):
                raise ValueError('copy')
            if os.getuid()==0:
                os.fchown(f.fileno(),1000,1000)
            os.fchmod(f.fileno(),0o644)
            os.link(tmp,dest)
        finally:
            tmp.unlink()

def reason(e):
    if isinstance(e,error.HTTPError):
        return 'http'+str(e.code)
    if isinstance(e,ValueError) and str(e) in ('length','lossy','title','artist','untagged','source','size','partial','metadata','id','duration','format','long','incomplete'):
        return str(e)
    return type(e).__name__

def obtain(s,p,index,live=True,quality='auto',replace=None):
    names, hashes, sizes = index
    label = stem(s)
    match=names.get(norm(label))
    if match and (not replace or match!=replace[0]):
        return 'existing',match
    choices = ['server'] if p else (['flac','320k','128k'] if quality=='auto' else [quality])
    failures = []
    with tempfile.TemporaryDirectory(dir=STATE/'records') as working:
        tmp = Path(working)/'track'
        for quality in choices:
            try:
                if p:
                    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as r,tmp.open('wb') as f:
                        shutil.copyfileobj(r,f)
                    if tmp.stat().st_size!=s['size']:
                        raise ValueError('partial')
                else:
                    fetch(s,quality,tmp)
                ext,md = check(tmp,s,quality)
            except Exception as e:
                failures.append(reason(e))
                continue
            if md and md in hashes:
                return 'duplicate', hashes[md]
            size = tmp.stat().st_size
            for existing in sizes.get(size,[]):
                if digest(existing)==digest(tmp):
                    return 'duplicate',existing
            dest = LIB/(label+ext)
            if live:
                if replace:
                    from catalog import swap
                    swap(tmp,dest,replace)
                else:
                    publish(tmp,dest)
                names[norm(label)] = dest
                if md:
                    hashes[md] = dest
                sizes.setdefault(size,[]).append(dest)
            return 'added' if live else 'checked',dest
    return 'failed-'+'-'.join(failures),None

STRICT = set()  # No private recording IDs in the development snapshot.
