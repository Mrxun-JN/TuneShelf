"""Persistent top-level library inventory, exclusions and user-confirmed file actions."""
import library as lib
import json, os, time, shutil, re, stat, hashlib
from pathlib import Path

ROTATION = Path('/triproot/state')
EXTS = {'.flac','.mp3','.m4a','.ogg','.aac','.wav','.ape','.opus'}

def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    try:
        tmp.replace(path)
    except PermissionError:
        if os.name!='nt':
            raise
        time.sleep(.08)
        tmp.replace(path)

def stamp(p):
    s=p.lstat()
    if not stat.S_ISREG(s.st_mode):
        raise ValueError('文件状态已变化')
    return f'{s.st_ino}-{s.st_size}-{s.st_mtime_ns}'

def entry(p):
    info=dict(stamp=stamp(p),size=p.stat().st_size)
    try:
        ext,secs,md,a=lib.audio(p)
        info.update(seconds=round(secs,1),md5=hex(md) if md else '',format=ext[1:].upper())
    except Exception:
        info.update(format=p.suffix[1:].upper(),seconds=0,md5='')
    return info

def scan(root,cat):
    old=cat.get('files',{})
    found={}
    for p in root.iterdir():
        if p.suffix.lower() not in EXTS or p.is_symlink() or not p.is_file():
            continue
        known=old.get(p.name,{})
        found[p.name]=known if known.get('stamp')==stamp(p) else entry(p)
    return found

def ban(cat,records,name,why,backup=None):
    matches={uid:r for uid,r in records.items() if r.get('file')==name}
    labels={lib.norm(Path(name).stem)}
    labels.update(lib.norm(r['name']) for r in matches.values())
    row=dict(name=name,why=why,labels=sorted(labels),ids=list(matches),at=int(time.time()))
    if backup:
        row['backup']=backup
    cat['blocks'][name]=row

def exclusions(cat):
    ids=set()
    labels=set()
    for row in cat['blocks'].values():
        ids.update(row['ids'])
        labels.update(row['labels'])
    return ids,labels

def reconcile(root,cat,records,approve=''):
    old=cat.get('files',{})
    found=scan(root,cat)
    missing=set(old)-set(found)
    moved={i['stamp'] for i in found.values()}
    missing={n for n in missing if old[n]['stamp'] not in moved}
    cat.pop('alert',None)
    if len(missing)>=max(5,min(20,len(old)//20)):
        signature=hashlib.sha256(json.dumps(sorted(missing)).encode()).hexdigest()
        if not found or signature!=approve:
            cat['alert']=dict(count=len(missing),sample=sorted(missing)[:5],signature=signature,empty=not found)
            return False
    for name in missing:
        if name not in cat['blocks']:
            ban(cat,records,name,'文件已移除')
    for name,row in list(cat['blocks'].items()):
        if row['why']=='文件已移除' and name in found:
            del cat['blocks'][name]
    cat['files']=found
    return True

def verify(root,cat,job):
    name=job['name']
    if not name or Path(name).name!=name or name not in cat['files']:
        raise ValueError('找不到原文件')
    p=root/name
    if job['stamp']!=cat['files'][name]['stamp'] or stamp(p)!=job['stamp']:
        raise ValueError('文件已变化，请重新选择')
    return p

def archive(p,job,trash):
    ident=job['nonce']
    if not re.fullmatch('[0-9a-f]{32}',ident):
        raise ValueError('操作编号无效')
    folder=trash/ident
    folder.mkdir(parents=True,exist_ok=False)
    saved=folder/p.name
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as src,saved.open('xb') as dest:
        shutil.copyfileobj(src,dest)
        dest.flush()
        os.fsync(dest.fileno())
    if lib.digest(saved)!=lib.digest(p) or stamp(p)!=job['stamp']:
        raise ValueError('原件校验失败，保留原文件')
    return saved

def restore(p,backup):
    if backup.is_symlink() or not backup.is_file():
        raise ValueError('回收目录中的原件不可用')
    lib.publish(backup,p)

def perform(job,cat,records,root,trash):
    op=job['op']
    name=job.get('name','')
    blocks=cat['blocks']
    if op in ('block','trash','replace','upgrade'):
        p=verify(root,cat,job)
        if op=='block':
            ban(cat,records,name,'手动屏蔽')
            return '已屏蔽，保留原件'
        if op=='trash':
            saved=archive(p,job,trash)
            ban(cat,records,name,'移至回收目录',job['nonce'])
            if stamp(p)!=job['stamp']:
                raise ValueError('文件已变化')
            p.unlink()
            del cat['files'][name]
            return '已移除并屏蔽，可从黑名单恢复'
    if op=='unblock' or op=='restore':
        row=blocks[name]
        if op=='restore' and row.get('backup'):
            if Path(name).name!=name or not re.fullmatch('[0-9a-f]{32}',row['backup']):
                raise ValueError('回收记录无效')
            restore(root/name,trash/row['backup']/name)
            cat['files'][name]=entry(root/name)
        del blocks[name]
        if op=='restore' and not row.get('backup'):
            cat.setdefault('allow',[]).extend(row['labels'])
            return '已解除，仍在订阅的歌曲将重新检查'
        return '已恢复原件' if op=='restore' else '已解除屏蔽'
    if op=='accept':
        return '已确认移除，相关歌曲不再自动下载'
    song=job['song']
    uid=lib.key(song)
    label=lib.stem(song)
    if op=='version':
        blocks['id:'+uid]=dict(name=label,why='仅屏蔽此平台版本',ids=[uid],labels=[],at=int(time.time()))
        return '已屏蔽此版本'
    ids,labels=exclusions(cat)
    if uid in ids or lib.norm(label) in labels:
        raise ValueError('歌曲已屏蔽，请先从黑名单解除')
    if op=='download':
        result,dest=lib.obtain(song,None,lib.files(),quality=job['quality'])
        if not dest:
            raise ValueError(result)
        if dest.parent==root:
            cat['files'][dest.name]=entry(dest)
    elif op in ('replace','upgrade'):
        if op=='upgrade' and (lib.norm(p.stem)!=lib.norm(label) or not cat['files'][name]['seconds'] or abs(cat['files'][name]['seconds']-lib.duration(song))>2.5):
            raise ValueError('升级需歌名、歌手和时长一致')
        result,dest=lib.obtain(song,None,lib.files(),quality=job['quality'],replace=(p,job,trash))
        if result!='added':
            raise ValueError(result if not dest else '目标版本已经存在，原件未变化')
        cat.setdefault('replaced',{})[job['nonce']]=dict(original=name,current=dest.name)
        if lib.norm(p.stem)!=lib.norm(dest.stem):
            ban(cat,records,name,'已换版',job['nonce'])
        cat['files'].pop(name,None)
        cat['files'][dest.name]=entry(dest)
    else:
        raise ValueError('无效操作')
    records[uid]=dict(name=label,status=result,origin='网页点歌',manual=True,time=time.strftime('%F %T'),file=str(dest.relative_to(root)))
    return '已入库' if result=='added' else '已有相同歌曲，已跳过'

def manage(data,root,records,settings,controls=None):
    path=data/'曲库.json'
    cat=json.loads(path.read_text('utf8')) if path.exists() else dict(files={},blocks={})
    jobs=settings.get('jobs',[]) or ([settings['job']] if settings.get('job') else [])
    # Keep acknowledgements only while their requests are in the panel's snapshot.
    finished=set(cat.get('finished',[]))
    finished.add(cat.get('done'))
    cat['finished']=[j['nonce'] for j in jobs if j['nonce'] in finished]
    pending=[j for j in jobs if j['nonce'] not in finished]
    if not os.path.ismount(root):
        raise RuntimeError('library mount')
    approval=next((j['signature'] for j in pending if j['op']=='accept'),'')
    ok=reconcile(root,cat,records,approval)
    for job in pending:
        op=job['op']
        interrupted=cat.get('active')==job['nonce']
        if not interrupted and settings.get('paused') and op in ('download','replace','upgrade'):
            continue
        if controls and controls()!=settings:
            break
        # Persist the start before any destructive action. Never replay it after a crash.
        cat['active']=job['nonce']
        save(path,cat)
        try:
            if interrupted:
                raise ValueError('服务曾中断，请核对曲库后再试')
            if not ok:
                raise ValueError('大量文件缺失，已暂停操作')
            if op=='accept' and job['signature']!=approval:
                raise ValueError('缺失清单已变化，请核对')
            cat['result']=perform(job,cat,records,root,data.parent/'回收站')
            success=True
        except Exception as e:
            cat['result']='操作未完成 · '+(str(e)[:100] if type(e)==ValueError else lib.reason(e))
            success=False
        cat['done']=cat.pop('active')
        cat['finished'].append(job['nonce'])
        label=job.get('label') or job.get('name') or job.get('song',{}).get('name') or '确认批量移除'
        item=dict(nonce=job['nonce'],op=op,label=label,success=success,result=cat['result'],at=int(time.time()))
        cat['history']=[item]+cat.get('history',[])[:29]
        save(path,cat)
    if ROTATION.is_dir():
        ids,labels=exclusions(cat)
        skip={n for n in cat['files'] if lib.norm(Path(n).stem) in labels}
        skip.update(r.get('file') for uid,r in records.items() if uid in ids and r.get('file'))
        preferences=dict(skip=sorted(skip),refresh=settings.get('rotate',''),hold=not ok)
        save(ROTATION/'preferences.json',preferences)
        batch=ROTATION/'rotation.json'
        if batch.is_file():
            raw=json.loads(batch.read_text('utf8'))
            cat['batch']={k:raw.get(k) for k in ('slot','tracks','seconds','refresh')}
            cat['batch']['error']=(ROTATION/'rotation-error').exists()
    save(path,cat)
    return cat

def swap(tmp,dest,replace):
    old,job,trash=replace
    if dest!=old and os.path.lexists(dest):
        raise ValueError('已有同名文件')
    saved=archive(old,job,trash)
    if dest==old:
        if stamp(old)!=job['stamp']:
            raise ValueError('原件变化，取消换版')
        old.unlink()
        try:
            lib.publish(tmp,dest)
        except Exception:
            if not os.path.lexists(old):
                restore(old,saved)
            raise
    else:
        lib.publish(tmp,dest)
        if stamp(old)!=job['stamp']:
            raise ValueError('新版本已保存，旧文件发生变化，已保留')
        old.unlink()
