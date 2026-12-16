"""Private NAS control panel. The downloader is the sole writer of track records."""
import json, os, re, secrets, time, gzip, hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib import request, error, parse
from config import BASE, LX_USER, LIKED_PID
if __package__:
    from . import sources
else:
    import sources

ROOT = Path(__file__).resolve().parent/'dist'
DB = Path('/records/同步记录.json')
COMMAND = Path('/panel/actions.json')
LOCK = Lock()
sessions = {}
tokens = {}
results = {}
attempts = []
LX = BASE+'user/'
LIKED_ID = 'wy:'+LIKED_PID if LIKED_PID else None

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def login(password):
    now = time.monotonic()
    with LOCK:
        attempts[:] = [t for t in attempts if now-t<60]
        if len(attempts)>=8:
            return 429,{}
        attempts.append(now)
    http = request.build_opener(request.ProxyHandler({}),NoRedirect())
    data = json.dumps(dict(username=LX_USER,password=password)).encode()
    req = request.Request(LX+'login',data,{'Content-Type':'application/json'})
    try:
        with http.open(req,timeout=8) as r:
            token = json.load(r).get('token')
    except error.HTTPError as e:
        if e.code in (400,401,403):
            return 401,{}
        raise
    if not token:
        return 401,{}
    sid = secrets.token_urlsafe(32)
    with LOCK:
        for k in list(sessions):
            if sessions[k]<=now:
                del sessions[k]
                tokens.pop(k,None)
                results.pop(k,None)
        sessions[sid] = now+8*3600
        tokens[sid]=token
    return 200,dict(token=sid)

def search(data,sid):
    cursor=data.get('cursor')
    with LOCK:
        if sessions.get(sid,0)<=time.monotonic() or sid not in tokens:
            return 401,{}
        if cursor is None:
            q=str(data.get('query','')).strip()
            source=data.get('source')
            if not 0<len(q)<=100 or source not in ('wy','tx','kw','kg','mg'):
                return 400,{}
            batch=dict(query=q,source=source,page=1,next=None,seen=set(),choices={})
            results[sid]=batch
        else:
            batch=results.get(sid)
            if not cursor or not batch or batch['next']!=cursor:
                return 409,{}
        page=batch['page']
        source=batch['source']
        headers={'x-user-token':tokens[sid],'x-user-name':LX_USER}
    query=parse.urlencode(dict(name=batch['query'],source=source,page=page,limit=25))
    url=LX.removesuffix('user/')+'music/search?'+query
    http=request.build_opener(request.ProxyHandler({}),NoRedirect())
    with http.open(request.Request(url,headers=headers),timeout=30) as r:
        response=json.loads(r.read(4000000))
    rows=response['list'][:25]
    choices={}
    for s in rows:
        if not s.get('name') or not s.get('singer') or not (s.get('songmid') or s.get('id')):
            continue
        key=str(s.get('songmid') or s['id'])
        if key in choices:
            continue
        ident=secrets.token_hex(12)
        keep=('songmid','id','name','singer','interval','albumName','albumId','albumMid','strMediaMid','types','_types','hash','songId','copyrightId')
        row={k:s[k] for k in keep if k in s}
        row['source']=source
        choices[key]=(ident,row)
    public=[]
    with LOCK:
        if sessions.get(sid,0)<=time.monotonic():
            return 401,{}
        # A new search or a concurrent page request may have won while LX was responding.
        if results.get(sid) is not batch or batch['next']!=cursor or batch['page']!=page:
            return 409,{}
        for key,(ident,s) in choices.items():
            if key in batch['seen']:
                continue
            batch['seen'].add(key)
            batch['choices'][ident]=s
            public.append(dict(id=ident,track=track_id(s),name=s['name'],artist=s['singer'],album=s.get('albumName'),duration=s.get('interval')))
        more=public and response.get('hasMore',True)
        batch['next']=secrets.token_hex(12) if more else None
        batch['page']+=1
        return 200,dict(songs=public,next=batch['next'])

def subscription_id(source, value):
    if source not in ('wy','tx'):
        return ''
    raw = value.strip()
    if not raw.isascii() or len(raw)>500:
        return ''
    if not raw.isdigit():
        u = parse.urlsplit(raw.replace('/#/','/'))
        if u.scheme not in ('http','https'):
            return ''
        if source=='wy' and u.hostname in ('music.163.com','y.music.163.com') and u.path.rstrip('/').endswith('/playlist'):
            raw = parse.parse_qs(u.query).get('id',[''])[0]
        elif source=='tx' and u.hostname=='y.qq.com':
            match = re.search(r'/playlist/([0-9]+)(?:\.html)?/?$',u.path)
            raw = match[1] if match else parse.parse_qs(u.query).get('disstid',[''])[0]
        else:
            return ''
    return source+':'+raw if re.fullmatch('[1-9][0-9]{0,19}',raw) else ''

def subscription_key(ident):
    # Remember exclusions without retaining a deleted link or its display name.
    return hashlib.sha256(ident.encode()).hexdigest()

def edit_subscription(action,data,db,settings):
    paused=settings.setdefault('pausedSubs',{})
    removed=settings.setdefault('removedSubs',[])
    subs=settings.setdefault('subs',{})
    active=db.get('订阅',{})
    if action=='subscribe':
        ident=subscription_id(data.get('source'),str(data.get('value','')))
        title=data.get('title','')
        if not ident or not isinstance(title,str) or len(title.strip())>64:
            return 400
        title=title.strip()
        key=subscription_key(ident)
        if key in removed:
            removed.remove(key)
        elif ident==LIKED_ID or ident in active or ident in subs or ident in paused:
            return 409
        if ident!=LIKED_ID:
            subs[ident]=title or ident
        if title:
            settings.setdefault('subNames',{})[ident]=title
        return 200
    ident=data.get('id','')
    key=subscription_key(ident)
    if key in removed or not (ident==LIKED_ID or ident in subs or ident in active or ident in paused):
        return 409
    if action=='renameSub':
        title=data.get('title')
        if not isinstance(title,str) or not 1<=len(title.strip())<=64:
            return 400
        settings.setdefault('subNames',{})[ident]=title.strip()
    elif action=='unsubscribe':
        if ident in paused:
            return 409
        paused[ident]=active.get(ident,{}).get('name') or subs.get(ident) or ident
    elif action=='resumeSub':
        if ident not in paused:
            return 409
        name=paused.pop(ident)
        if ident!=LIKED_ID:
            subs.setdefault(ident,name)
    elif action=='deleteSub':
        paused.pop(ident,None)
        subs.pop(ident,None)
        settings.get('subNames',{}).pop(ident,None)
        removed.append(key)
    return 200

def subscription_view(db,settings):
    removed=set(settings.pop('removedSubs',[]))
    paused=settings.get('pausedSubs',{})
    # Hide stale worker snapshots immediately, even while the downloader is paused.
    for key in ('订阅','异常'):
        db[key]={k:v for k,v in db.get(key,{}).items()
                 if k not in paused and subscription_key(k) not in removed and k!=LIKED_ID}
    liked=None if not LIKED_ID or subscription_key(LIKED_ID) in removed else LIKED_ID
    settings['likesEnabled']=bool(liked and liked not in paused)
    if not settings['likesEnabled']:
        db['异常'].pop('网易云',None)
    return liked

def track_id(song):
    prefix=song['source']+'_'
    return prefix+str(song.get('songmid') or song['id']).removeprefix(prefix)

def waiting(settings,cat):
    # Only the panel writes actions.json. The worker acknowledges IDs in 曲库.json.
    jobs=settings.get('jobs',[]) or ([settings['job']] if settings.get('job') else [])
    done=set(cat.get('finished',[]))
    done.add(cat.get('done'))
    return [job for job in jobs if job['nonce'] not in done]

def summary(job):
    song=job.get('song')
    return dict(nonce=job['nonce'],op=job['op'],name=job.get('name'),
                track=track_id(song) if song else None,
                label=job.get('label') or job.get('name') or (song['name'] if song else '确认批量移除'))

def conflicts(a,b):
    return (a['op']==b['op']=='accept' or
            a.get('name') and a['name']==b.get('name') or
            a.get('song') and b.get('song') and track_id(a['song'])==track_id(b['song']))

def update(data,db,settings,sid='',cat=None):
    action = data.get('action')
    uid = data.get('id','')
    if not isinstance(uid,str):
        return 400
    if action=='job':
        if not cat or (cat.get('alert') and data.get('op')!='accept'):
            return 409
        op=data.get('op')
        if op not in ('block','trash','replace','upgrade','unblock','restore','download','version','accept'):
            return 400
        job=dict(op=op,nonce=secrets.token_hex(16))
        if op in ('trash','replace','upgrade','accept') and data.get('confirm') is not True:
            return 400
        if op in ('block','trash','replace','upgrade'):
            if uid not in cat['files'] or cat['files'][uid]['stamp']!=data.get('stamp'):
                return 409
            job.update(name=uid,stamp=data['stamp'])
        if op in ('unblock','restore'):
            if uid not in cat['blocks']:
                return 409
            job['name']=uid
            job['label']=cat['blocks'][uid]['name']
        if op=='accept':
            if not cat.get('alert') or uid!=cat['alert']['signature'] or cat['alert']['empty']:
                return 409
            job['signature']=uid
        if op in ('download','replace','upgrade','version'):
            song=results.get(sid,{}).get('choices',{}).get(data.get('choice'))
            if not song:
                return 409
            quality='flac' if op=='upgrade' else data.get('quality','auto')
            if quality not in ('flac','320k','128k','auto'):
                return 400
            job.update(song=song,quality=quality)
        if settings.get('paused') and op in ('download','replace','upgrade'):
            return 409
        if job.get('song') and not job.get('name'):
            job['label']=song['name']+' - '+song['singer']
        pending=waiting(settings,cat)
        if any(conflicts(job,other) for other in pending):
            return 409
        settings.pop('job',None)
        settings['jobs']=pending+[job]
    elif action=='preferences':
        if type(data.get('hour'))!=int or not 0<=data['hour']<=23 or data.get('quality') not in ('auto','flac','320k','128k'):
            return 400
        settings.update(hour=data['hour'],quality=data['quality'])
    elif action=='rotate':
        settings['rotate']=str(time.time_ns()//1000)
    elif action=='pause' and isinstance(data.get('paused'),bool):
        settings['paused'] = data['paused']
    elif action=='refresh':
        settings['refresh'] = time.time_ns()//1000
    elif action=='retry':
        if not db['tracks'].get(uid,{}).get('status','').startswith('failed'):
            return 409
        settings.setdefault('retry',{})[uid] = time.time_ns()//1000
    elif action in ('subscribe','unsubscribe','resumeSub','deleteSub','renameSub'):
        code=edit_subscription(action,data,db,settings)
        if code!=200:
            return code
    else:
        return 400
    tmp = COMMAND.with_suffix('.tmp')
    tmp.write_text(json.dumps(settings,ensure_ascii=False),encoding='utf8')
    tmp.replace(COMMAND)
    return 200

class Panel(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self,*args):
        pass

    def reply(self,code,data,mime='application/json'):
        if not isinstance(data,bytes):
            data = json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        policy="default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
        if mime=='text/html':
            # Allow only this page's component-generated style tags.
            nonce=secrets.token_urlsafe(18)
            data=data.replace(b'<script ',f'<script nonce="{nonce}" '.encode(),1)
            policy+=f"; style-src 'self' 'nonce-{nonce}'"
        if len(data)>4096 and 'gzip' in self.headers.get('Accept-Encoding',''):
            data=gzip.compress(data,compresslevel=2)
            self.send_header('Content-Encoding','gzip')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',policy)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.partition('?')[0]
        if path in ('/','/index.html'):
            return self.reply(200,(ROOT/'index.html').read_bytes(),'text/html')
        if re.fullmatch(r'/assets/[\w-]+\.(js|css)',path) and (ROOT/path[1:]).is_file():
            return self.reply(200,(ROOT/path[1:]).read_bytes(),'text/javascript' if path.endswith('js') else 'text/css')
        self.reply(404,{})

    def do_POST(self):
        try:
            if self.path not in ('/api','/sources') or self.headers.get_content_type()!='application/json' or self.headers.get('X-Panel')!='1':
                return self.reply(403,{})
            size = int(self.headers.get('Content-Length','0'))
            if self.path=='/sources':
                sid=self.headers.get('X-Session','')
                with LOCK:
                    token=tokens.get(sid)
                    if not token or sessions.get(sid,0)<=time.monotonic():
                        return self.reply(401,{})
                if not 0<size<=sources.MAX_BODY:
                    return self.reply(413,{})
                self.request.settimeout(90)
                data=json.loads(self.rfile.read(size))
                if not isinstance(data,dict):
                    return self.reply(400,{})
                http=request.build_opener(request.ProxyHandler({}),NoRedirect())
                call=sources.client(http,LX.removesuffix('user/'),token)
                try:
                    return self.reply(200,sources.handle(data,call))
                except sources.Problem as exc:
                    return self.reply(400,dict(message=str(exc)))
            if not 0<size<=4096:
                return self.reply(400,{})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                return self.reply(400,{})
            if data.get('action')=='login':
                password = data.get('password')
                if not isinstance(password,str) or not 0<len(password)<=256:
                    return self.reply(400,{})
                return self.reply(*login(password))
            sid = self.headers.get('X-Session','')
            if data.get('action')=='search':
                return self.reply(*search(data,sid))
            token=None
            with LOCK:
                if sessions.get(sid,0)<=time.monotonic():
                    code,result = 401,{}
                elif data.get('action')=='logout':
                    sessions.pop(sid,None)
                    token=tokens.pop(sid,None)
                    results.pop(sid,None)
                    code,result = 200,{}
                else:
                    path=DB.with_name('曲库.json')
                    rev=','.join(str(p.stat().st_mtime_ns) if p.exists() else '-' for p in (DB,path,COMMAND))
                    if data.get('action')=='state' and data.get('revision')==rev:
                        code,result=200,dict(same=True,revision=rev,now=time.time())
                    else:
                        db = json.loads(DB.read_text(encoding='utf8')) if DB.exists() else {'tracks':{}}
                        settings = json.loads(COMMAND.read_text(encoding='utf8')) if COMMAND.exists() else {}
                        cat=json.loads(path.read_text('utf8')) if path.exists() else {}
                        code = 200 if data.get('action')=='state' else update(data,db,settings,sid,cat)
                        result={}
                        if code==200 and data.get('action')=='job' and data.get('ack'):
                            result=dict(accepted=summary(settings['jobs'][-1]))
                        elif code==200:
                            jobs=[summary(j) for j in waiting(settings,cat)]
                            settings.pop('job',None)
                            settings.pop('jobs',None)
                            liked_id=subscription_view(db,settings)
                            result=dict(db=db,settings=settings,likedId=liked_id,now=time.time(),cat=cat,revision=rev,
                                        jobs=jobs,pending=bool(jobs))
            if token:
                try:
                    http=request.build_opener(request.ProxyHandler({}),NoRedirect())
                    http.open(request.Request(LX+'logout',b'',{'x-user-token':token,'x-user-name':LX_USER}),timeout=4).close()
                except OSError:
                    pass
            self.reply(code,result)
        except (ValueError,TypeError,KeyError):
            self.reply(400,{})
        except OSError:
            self.reply(503,{})

if __name__=='__main__':
    os.umask(0o077)
    if os.getuid()==0:
        raise SystemExit('Run the web server via suite.py')
    ThreadingHTTPServer(('0.0.0.0',9528),Panel).serve_forever()
