"""LXServer private sources for the signed-in music account. Never execute JS here."""
import base64, io, json, re, stat, threading, zipfile
from urllib import request, error, parse
from config import LX_USER

MB=1024*1024
MAX_BODY=12*MB
LOCK=threading.Lock()
batch=dict(running=False,items=[],total=0)

class Problem(Exception):
    pass

def unpack(files):
    if not isinstance(files,list) or not 1<=len(files)<=32:
        raise Problem('一次请选择 1 至 32 个文件')
    scripts=[]
    packed=expanded=0
    def add(name,raw):
        nonlocal expanded
        expanded+=len(raw)
        if not raw or len(raw)>2*MB or expanded>12*MB or len(scripts)>=32:
            raise Problem('每批最多 32 个非空脚本，单个不超过 2 MB，解压后合计不超过 12 MB')
        if len(name.encode())>240 or re.search(r'[/\\:\x00-\x1f]',name):
            raise Problem('脚本文件名无效')
        try:
            text=raw.decode('utf-8-sig')
        except UnicodeError:
            raise Problem('请使用 UTF-8 编码的 JS 文件')
        if '\0' in text or not text.strip():
            raise Problem('脚本内容无效')
        scripts.append((name,text))

    for file in files:
        name=file['name']
        raw=base64.b64decode(file['content'],validate=True)
        packed+=len(raw)
        if packed>8*MB:
            raise Problem('上传文件合计不能超过 8 MB')
        if name.lower().endswith('.js'):
            add(name,raw)
            continue
        if not name.lower().endswith('.zip'):
            raise Problem('只支持 ZIP 压缩包和 JS 文件')
        start=len(scripts)
        try:
            with zipfile.ZipFile(io.BytesIO(raw),metadata_encoding='gb18030') as z:
                if len(z.infolist())>512:
                    raise Problem('压缩包内文件太多')
                for item in z.infolist():
                    path=item.filename.replace('\\','/')
                    leaf=path.split('/')[-1]
                    if not leaf.lower().endswith('.js') or '__MACOSX' in path.split('/') or leaf.startswith('._'):
                        continue
                    if (path.startswith('/') or '..' in path.split('/') or ':' in path or
                            stat.S_ISLNK(item.external_attr>>16) or item.flag_bits & 1):
                        raise Problem('请移除加密文件、链接或异常路径')
                    if item.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED):
                        raise Problem('请使用普通 ZIP 压缩格式')
                    if item.file_size>2*MB:
                        raise Problem('单个脚本不能超过 2 MB')
                    with z.open(item) as src:
                        add(leaf,src.read(2*MB+1))
        except Problem:
            raise
        except Exception:
            raise Problem('无法读取 ZIP，请检查压缩包格式及完整性')
        if len(scripts)==start:
            raise Problem('压缩包中没有 JS 文件')
    return scripts

def client(http,base,token):
    def call(route,**args):
        body=json.dumps(dict(username=LX_USER,allowUnsafeVM=False,**args),ensure_ascii=False).encode() if args else None
        req=request.Request(base+'custom-source/'+route,body,{'Content-Type':'application/json',
                            'x-user-name':LX_USER,'x-user-token':token})
        try:
            try:
                resp=http.open(req,timeout=45)
            except error.HTTPError as exc:
                resp=exc
            with resp:
                data=json.loads(resp.read(2*MB))
                if resp.status==200 and (isinstance(data,list) if not args else data.get('success')):
                    return data
                if isinstance(data,dict):
                    if '已存在' in str(data.get('error','')):
                        raise Problem('同名音源已存在，未覆盖')
                    if data.get('requireUnsafe') or data.get('disabledVM'):
                        raise Problem('需要额外运行权限，已跳过')
                if resp.status in (401,403):
                    raise Problem('登录失效或脚本需要更高权限')
                raise Problem('LXServer 未接受请求，请检查脚本')
        except (OSError,ValueError,AttributeError):
            raise Problem('LXServer 响应异常，请刷新列表核对')
    return call

def listing(call):
    keys=('id','name','version','author','enabled','status')
    return [{k:item.get(k) for k in keys} for item in call('list?'+parse.urlencode({'username':LX_USER}))
            if item.get('owner')==LX_USER and not item.get('isPublic') and item.get('id')]

def switch(call,ident,enabled):
    result=call('toggle',id=ident,enabled=enabled)
    if result.get('enabled') is not enabled:
        raise Problem('音源状态未更新')
    row=next((r for r in listing(call) if r['id']==ident),None)
    if not row or row['enabled'] is not enabled or (enabled and row['status']=='failed'):
        raise Problem('启停未生效或加载失败，请刷新列表核对')

def process(call,scripts):
    try:
        for name,text in scripts:
            uploaded=False
            try:
                result=call('upload',filename=name,content=text)
                uploaded=True
                switch(call,result['id'],True)
                row=dict(name=name,ok=True,message='已导入并启用')
            except Exception as exc:
                message=str(exc) if isinstance(exc,Problem) else '响应异常，请刷新核对'
                row=dict(name=name,ok=False,message=('已导入，' if uploaded else '')+message)
            with LOCK:
                batch['items'].append(row)
    finally:
        with LOCK:
            batch['running']=False

def progress():
    with LOCK:
        return dict(batch,items=list(batch['items']))

def handle(data,call):
    action=data.get('action')
    if action=='status':
        return dict(batch=progress())
    if action=='list':
        return dict(rows=listing(call),batch=progress())
    if action=='toggle':
        enabled=data.get('enabled')
        if type(enabled)!=bool:
            raise Problem('状态无效')
        with LOCK:
            if batch['running']:
                raise Problem('请等本批音源导入完成')
            if not any(s['id']==data.get('id') for s in listing(call)):
                raise Problem('个人音源不存在，请刷新')
            switch(call,data['id'],enabled)
        return dict(rows=listing(call),batch=progress())
    if action!='import':
        raise Problem('不支持的操作')
    scripts=unpack(data['files'])
    with LOCK:
        if batch['running']:
            raise Problem('已有音源正在导入')
        batch.update(running=True,total=len(scripts),items=[])
    threading.Thread(target=process,args=(call,scripts),daemon=True).start()
    return dict(batch=progress())
