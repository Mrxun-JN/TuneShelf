from library import *
import catalog
import traceback
import hashlib
from datetime import datetime, timedelta, timezone

BEIJING = timezone(timedelta(hours=8))
RETRY_SECONDS = 24*3600

def migrate_retries(db):
    if db.get('retryInterval')==RETRY_SECONDS:
        return
    for rec in db['tracks'].values():
        if not rec.get('status','').startswith('failed') or not rec.get('retry'):
            continue
        try:
            failed=datetime.strptime(rec['time'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=BEIJING)
        except (KeyError,ValueError,TypeError):
            continue
        rec['retry']=max(rec['retry'],failed.timestamp()+RETRY_SECONDS)
    db['retryInterval']=RETRY_SECONDS

def next_refresh(now,hour=3):
    local = datetime.fromtimestamp(now, BEIJING)
    target = local.replace(hour=hour,minute=0,second=0,microsecond=0)
    if local >= target:
        target += timedelta(days=1)
    return target.timestamp()

def local_time(now):
    return datetime.fromtimestamp(now, BEIJING).strftime('%F %T')

save = catalog.save

def controls():
    path = DATA.parent/'panel'/'actions.json'
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else {}

def wait_for_change(previous, seconds):
    end = time.monotonic()+seconds
    while time.monotonic()<end and previous==controls():
        time.sleep(min(3,max(0,end-time.monotonic())))

def mark(name):
    # Visible in the fnOS file list even without a log viewer.
    path = DATA/('status-'+name)
    path.touch()
    for old in DATA.glob('status-*'):
        if old != path:
            old.unlink()

def subscriptions(playlists, cache, now, db, issues, hour=3):
    active = {}
    songs = []
    changed = False
    for g in playlists:
        name = g.get('name','')
        if not g.get('sourceListId'):
            if name=='点歌':
                songs.extend((s,None,name) for s in g['list'])
            continue
        source, pid = g.get('source',''), str(g['sourceListId'])
        ident = f'{source}:{pid}'
        if ident in active:
            continue
        row = cache.get(ident,{})
        if now >= row.get('next',0):
            changed = True
            try:
                tracks = playlist(source,pid)
                row = dict(tracks=tracks, success=local_time(now), next=next_refresh(now,hour))
            except Exception as exc:
                row = dict(row, error=reason(exc), next=min(now+1800,next_refresh(now,hour)))
        if 'error' in row:
            issues[ident] = row['error']
        row['name'] = name
        row['managed'] = bool(g.get('panel'))
        active[ident] = row
        tracks = row.get('tracks',g.get('list',[]))
        songs.extend((s,None,name) for s in tracks)
    if changed or cache.keys()!=active.keys():
        save(DATA/'订阅快照.json',active)
        cache.clear()
        cache.update(active)
    db['订阅'] = {k:{'name':v['name'],'managed':v['managed'],'上次成功':v.get('success'),'下次检查':local_time(v['next']),
                    '远端曲目数':len(v.get('tracks',[]))} for k,v in active.items()}
    return songs

def run():
    dbfile = DATA/'同步记录.json'
    db = json.loads(dbfile.read_text()) if dbfile.exists() else {'tracks':{}}
    cachefile = DATA/'订阅快照.json'
    cache = json.loads(cachefile.read_text()) if cachefile.exists() else {}
    records = db['tracks']
    migrate_retries(db)
    next_wy = 0
    liked = []
    while True:
        now = time.time()
        requests = controls()
        paused_subs = requests.get('pausedSubs',{})
        removed_subs = set(requests.get('removedSubs',[]))
        def stopped(ident):
            return ident in paused_subs or hashlib.sha256(ident.encode()).hexdigest() in removed_subs
        likes_enabled = bool(LIKED_PID) and not stopped('wy:'+LIKED_PID)
        obsolete = [ident for ident in cache if stopped(ident)]
        for ident in obsolete:
            del cache[ident]
            db.get('订阅',{}).pop(ident,None)
            db.get('异常',{}).pop(ident,None)
        if obsolete:
            save(cachefile,cache)
        if not likes_enabled:
            liked = []
            next_wy = 0
            db.pop('收藏总数',None)
            db.pop('网易云上次成功',None)
            db.pop('历史已核对',None)
            db.get('异常',{}).pop('网易云',None)
        db['暂停'] = bool(requests.get('paused'))
        db['心跳'] = now
        cat=catalog.manage(DATA,LIB,records,requests,controls)
        if controls()!=requests:
            save(dbfile,db)
            continue
        blocked_ids,blocked_names=catalog.exclusions(cat)
        db['安全暂停']=cat.get('alert')
        if db['暂停'] or db['安全暂停']:
            save(dbfile,db)
            mark('paused')
            wait_for_change(requests,60)
            continue
        hour=requests.get('hour',3)
        if requests.get('refresh')!=db.get('刷新请求') or hour!=db.get('订阅时间',3):
            next_wy = 0
            for item in cache.values():
                item['next'] = 0
            db['刷新请求'] = requests.get('refresh')
        db['订阅时间']=hour
        for uid,stamp in requests.get('retry',{}).items():
            rec = records.get(uid,{})
            if rec.get('status','').startswith('failed') and stamp!=db.setdefault('重试请求',{}).get(uid):
                rec['retry'] = 0
                db['重试请求'][uid] = stamp
        boundary = next_refresh(now,hour)
        db['下次每日更新'] = local_time(boundary)
        issues = {}
        wanted = []
        try:
            wanted.extend((s,p,'单曲') for s,p in singles())
        except Exception as e:
            issues['单曲'] = reason(e)
        try:
            playlists = groups()
            for ident,name in requests.get('subs',{}).items():
                source,pid = ident.split(':',1)
                if source in ('wy','tx') and re.fullmatch(r'[0-9]{1,20}',pid):
                    playlists.append(dict(source=source,sourceListId=pid,name=name,panel=True,list=[]))
            # The hourly subscription owns this ID, including copies saved in LXServer.
            playlists = [g for g in playlists if not g.get('sourceListId') or (
                not (g.get('source')=='wy' and str(g.get('sourceListId'))==LIKED_PID)
                and not stopped(f"{g.get('source')}:{g['sourceListId']}"))]
            db['歌单数'] = len(playlists)
            playlists.sort(key=lambda x:x.get('name')!='点歌')
            wanted.extend(subscriptions(playlists,cache,now,db,issues,hour))
        except Exception as e:
            issues['歌单'] = reason(e)
        if likes_enabled and now >= next_wy:
            try:
                liked = favorites()
                next_wy = now+3600
                db['网易云上次成功'] = time.strftime('%F %T')
                db['收藏总数'] = len(liked)
                db['历史已核对'] = len(HISTORY.intersection(map(key,liked)))
            except Exception as e:
                issues['网易云'] = reason(e)
                liked = []
        wanted.extend((s,None,'网易云我喜欢') for s in liked)
        queue = {}
        counts = Counter()
        for s,p,origin in wanted:
            try:
                uid = key(s)
                label = stem(s)
                rec = records.get(uid,{})
                if uid in blocked_ids or norm(label) in blocked_names:
                    counts['blocked']+=1
                elif uid in HISTORY and norm(label) not in cat.get('allow',[]):
                    counts['history']+=1
                elif rec.get('file') and (LIB/rec['file']).is_file():
                    counts['known']+=1
                elif rec.get('retry',0)>now:
                    counts['waiting']+=1
                elif uid not in queue:
                    queue[uid] = (s,p,origin,label)
            except Exception:
                counts['invalid']+=1
        db['异常'] = issues
        db['检查时间'] = time.strftime('%F %T')
        db['排队'] = len(queue)
        db['正在处理'] = None
        save(dbfile,db)
        index = None
        for uid,(s,p,origin,label) in queue.items():
            if time.time()>=boundary or requests!=controls():
                break
            if index is None:
                if not os.path.ismount(LIB):
                    raise RuntimeError('library mount')
                index = files()
            db['正在处理'] = dict(id=uid,name=label,origin=origin)
            db['心跳'] = time.time()
            save(dbfile,db)
            try:
                if recfile:=records.get(uid,{}).get('file'):
                    if recfile in cat['files'] and not (LIB/recfile).is_file():
                        break
                result,dest = obtain(s,p,index,quality=requests.get('quality','auto'))
            except Exception as e:
                result,dest = 'failed-'+reason(e),None
            rec = dict(name=label,status=result,origin=origin,time=time.strftime('%F %T'),manual=bool(p))
            if dest:
                rec['file'] = str(dest.relative_to(LIB))
            else:
                rec['retry'] = time.time()+RETRY_SECONDS
            records[uid] = rec
            if result=='added' and dest.parent==LIB:
                cat['files'][dest.name]=catalog.entry(dest)
                catalog.save(DATA/'曲库.json',cat)
            db['正在处理'] = None
            db['排队']-=1
            save(dbfile,db)
            print(uid,result,flush=True)
            mark(uid+'-'+result+'-left-'+str(db['排队']))
            if time.time()-now>115:
                break
        totals = Counter(x['status'].split('-')[0] for x in records.values())
        db['累计'] = dict(totals)
        db['本轮跳过'] = dict(counts)
        save(dbfile,db)
        mark(time.strftime('%Y%m%d-%H%M%S')+f'-daily{hour:02d}00-subs'+str(len(cache))+'-wy'+str(len(liked))+'-lists'+str(db.get('歌单数',0))+
             '-added'+str(totals['added'])+'-failed'+str(totals['failed'])+'-left'+str(db['排队'])+
             '-errors'+str(len(issues))+'-invalid'+str(counts['invalid']))
        end = time.time()
        wait_for_change(requests,max(0,min(boundary-end,max(3,120-(end-now)))))

if __name__=='__main__':
    DATA = STATE/'records'
    os.umask(0o077)
    if os.getuid()==0:
        raise SystemExit('Run the downloader as a non-root user via suite.py')
    if not os.access(PASSWORD_FILE,os.R_OK) or not os.access(LIB,os.R_OK|os.W_OK|os.X_OK):
        raise SystemExit('请检查运行用户对密码文件的读取权限和对曲库的读写权限')
    while True:
        try:
            run()
        except Exception as e:
            traceback.print_exc()
            line = traceback.extract_tb(e.__traceback__)[-1].lineno
            mark('error-'+reason(e)+'-'+str(line))
            time.sleep(120)
