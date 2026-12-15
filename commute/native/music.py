"""Update only our own playlist on this NAS. No song-file operations."""
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from urllib.request import HTTPRedirectHandler
from transport import ApiClient

HOST = 'https://nas.invalid/music/'
CONFIG = Path('/config')
LIBRARY = '/example/music'
TITLE = '每日通勤'


class StopRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


class Problem(Exception):
    pass


def client(token):
    api = ApiClient(SimpleNamespace(base_url=HOST,verify_tls=True,timeout=30,cookie=None))
    api.opener.add_handler(StopRedirect())
    api.set_music_token(token)

    def call(route, params=None, write=False):
        if write and route not in ('playlist/create','playlist/add-track','playlist/remove-track','shared-library/scan'):
            raise Problem('write-denied')
        response = api.request('POST' if write else 'GET','/api/v1/'+route,
                               query=None if write else params, json_body=params if write else None,
                               max_body=32*1024*1024)
        if response.status in (401,403):
            raise Problem('login-required')
        if response.status not in (200,201,204):
            raise Problem('http-'+str(response.status))
        if not response.body:
            return {}
        obj = response.json()
        if obj.get('code')!=0:
            raise Problem('api-'+str(int(obj.get('code',-1))))
        return obj.get('data') or {}
    return call


def store(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(path)


def refresh_missing(call, slot, stamp):
    # Limit rescans to the configured music directory, once per rotation.
    if stamp.exists() and json.loads(stamp.read_text('utf8'))['slot']==slot:
        return
    folders = [f for f in call('shared-library/list')['list'] if f['path'].rstrip('/')==LIBRARY]
    if len(folders)!=1:
        raise Problem('library-check')
    if any(not t.get('done') and not t.get('canceled') for t in call('task/list')['list']):
        return
    call('shared-library/scan',{'guid':folders[0]['guid']},True)
    store(stamp,dict(slot=slot))


def match(rows,names):
    by_name = {}
    for row in rows:
        spec = row.get('audioSpec') or {}
        path = PurePosixPath(spec.get('path') or '')
        if str(path.parent)!=LIBRARY or not row.get('guid') or row.get('isAdminDeleted'):
            continue
        by_name.setdefault(path.name,set()).add(row['guid'])
    missing = [n for n in names if len(by_name.get(n,()))!=1]
    if missing:
        raise Problem('unmatched-'+str(len(missing)))
    ids = [next(iter(by_name[n])) for n in names]
    if not ids or len(ids)!=len(set(ids)):
        raise Problem('ambiguous')
    return ids


def members(call, guid):
    result = set()
    for page in range(1,101):
        data = call('track/playlist-detail/list',dict(playlistGUID=guid,page=page,size=100))
        prev = len(result)
        result.update(t['guid'] for t in data['list'])
        if len(result)==int(data['total']):
            return result
        if len(result)==prev:
            break
    raise Problem('incomplete')


def sync(call, batch, account, statefile):
    me = call('user/me')
    if not account or me.get('guid')!=account:
        raise Problem('account-mismatch')
    names = batch['tracks']
    if not 1<=len(names)<=175:
        raise Problem('selection')
    rows = call('folder-view/list',dict(parentPath=LIBRARY,sort='title,asc'))['folder']['tracks']
    target = match(rows,names)
    state = json.loads(statefile.read_text('utf8')) if statefile.exists() else {}
    if state and state['account']!=account:
        raise Problem('wrong-owner')
    lists = call('playlist/list')['list']
    if not state:
        if any(p['name']==TITLE for p in lists):
            raise Problem('name-conflict')
        created = call('playlist/create',dict(name=TITLE,coverId='playlist_default_1'),True)
        guid = created.get('guid') if isinstance(created,dict) else None
        if not guid:
            found = [p['guid'] for p in call('playlist/list')['list'] if p['name']==TITLE]
            if len(found)!=1:
                raise Problem('create-check')
            guid = found[0]
        state = dict(account=account,guid=guid,managed=[])
        store(statefile,state)
    else:
        guid = state['guid']
        if not any(p['guid']==guid and p['name']==TITLE for p in lists):
            raise Problem('playlist-changed')

    current = members(call,guid)
    added = [uid for uid in target if uid not in current]
    managed = set(state['managed']) | set(added)
    store(statefile,dict(state,managed=sorted(managed)))
    for i in range(0,len(added),50):
        call('playlist/add-track',dict(guid=guid,trackGUIDs=added[i:i+50]),True)
    current = members(call,guid)
    if not set(target)<=current:
        raise Problem('add-check')
    remove = sorted((managed & current)-set(target))
    for i in range(0,len(remove),50):
        call('playlist/remove-track',dict(guid=guid,trackGUIDs=remove[i:i+50]),True)
    final = members(call,guid)
    if not set(target)<=final or final.intersection(remove):
        raise Problem('final-check')
    store(statefile,dict(account=account,guid=guid,managed=sorted(managed.intersection(target)),
                         slot=batch['slot'],count=len(target)))
    return len(target)
