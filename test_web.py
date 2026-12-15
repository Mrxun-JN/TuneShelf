import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib import request,error

import main
from web import server


class PanelTest(unittest.TestCase):
    def test_default_likes_subscription(self):
        self.assertEqual(server.LIKED_ID,'wy:'+main.LIKED_PID)
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(server,'COMMAND',Path(tmp)/'actions.json'),
              patch.object(server,'LIKED_ID','wy:555'),
              patch.object(main,'LIKED_PID','555')):
            settings={'subs':{'tx:42':'保留'}}
            def update(action,**args):
                return server.update(dict(action=action,**args),{},settings)
            uid=server.LIKED_ID
            self.assertEqual(update('unsubscribe',id=uid),200)
            self.assertIn(uid,json.loads(server.COMMAND.read_text('utf8'))['pausedSubs'])
            self.assertEqual(settings['subs'],{'tx:42':'保留'})
            self.assertEqual(update('resumeSub',id=uid),200)
            self.assertNotIn(uid,settings['pausedSubs'])
            self.assertEqual(update('unsubscribe',id=uid),200)
            self.assertEqual(update('deleteSub',id=uid),200)
            self.assertNotIn(uid,server.COMMAND.read_text('utf8'))
            self.assertEqual(update('resumeSub',id=uid),409)
            self.assertEqual(update('subscribe',source='wy',value=main.LIKED_PID),200)
            self.assertFalse(settings['removedSubs'])
            self.assertEqual(settings['subs'],{'tx:42':'保留'})

    def test_subscription_modes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server,'COMMAND',Path(tmp)/'actions.json'):
            for managed in (True,False):
                settings={'subs':{'tx:42':'保留'} if managed else {}}
                db={'订阅':{'tx:42':{'name':'保留'}}}
                def update(action,**args):
                    return server.update(dict(action=action,id='tx:42',**args),db,settings)
                self.assertEqual(update('unsubscribe'),200)
                self.assertEqual(settings['pausedSubs']['tx:42'],'保留')
                self.assertEqual(update('resumeSub'),200)
                self.assertNotIn('tx:42',settings['pausedSubs'])
                self.assertEqual(update('deleteSub'),200)
                self.assertNotIn('tx:42',server.COMMAND.read_text('utf8'))
                view=json.loads(json.dumps(db))
                server.subscription_view(view,dict(settings))
                self.assertNotIn('tx:42',view['订阅'])
                self.assertEqual(update('subscribe',source='tx',value='42'),200)
                self.assertIn('tx:42',settings['subs'])
                self.assertFalse(settings['removedSubs'])

    def test_subscription_display_names(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(server,'COMMAND',Path(tmp)/'actions.json'):
            db={'订阅':{'tx:42':{'name':'原歌单'}}}
            def update(action,**args):
                settings=json.loads(server.COMMAND.read_text('utf8')) if server.COMMAND.exists() else {}
                return server.update(dict(action=action,**args),db,settings)
            def names():
                return json.loads(server.COMMAND.read_text('utf8'))['subNames']
            self.assertEqual(update('subscribe',source='wy',value='42',title=' 新歌 '),200)
            self.assertEqual(update('renameSub',id=server.LIKED_ID,title='红心'),200)
            self.assertEqual(update('unsubscribe',id='tx:42'),200)
            self.assertEqual(update('renameSub',id='tx:42',title=' 出行 '),200)
            self.assertEqual(update('resumeSub',id='tx:42'),200)
            for bad in ('  ','名'*65,123,None):
                self.assertEqual(update('renameSub',id='tx:42',title=bad),400)
            self.assertEqual(update('renameSub',id='tx:99',title='未知'),409)
            self.assertEqual(names(),{'wy:42':'新歌',server.LIKED_ID:'红心','tx:42':'出行'})
            self.assertEqual(db['订阅']['tx:42']['name'],'原歌单')
            self.assertEqual(update('deleteSub',id='tx:42'),200)
            self.assertEqual(update('renameSub',id='tx:42',title='过期页面'),409)
            self.assertEqual(names(),{'wy:42':'新歌',server.LIKED_ID:'红心'})
            self.assertEqual(update('subscribe',source='tx',value='42',title='晚风'),200)
            self.assertEqual(names()['tx:42'],'晚风')

    def test_parallel_job_submissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            db=root/'同步记录.json'
            db.write_text('{"tracks":{}}',encoding='utf8')
            files={str(i):dict(stamp=str(i)) for i in range(16)}
            (root/'曲库.json').write_text(json.dumps(dict(files=files,blocks={})),encoding='utf8')
            http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Panel)
            threading.Thread(target=http.serve_forever,daemon=True).start()
            self.addCleanup(http.server_close)
            self.addCleanup(http.shutdown)
            def call(data):
                url='http://127.0.0.1:%d/api'%http.server_port
                headers={'Content-Type':'application/json','X-Panel':'1','X-Session':'test'}
                with request.urlopen(request.Request(url,json.dumps(data).encode(),headers),timeout=6) as r:
                    return json.load(r)
            with patch.multiple(server,DB=db,COMMAND=root/'actions.json',sessions={'test':time.monotonic()+60}):
                with ThreadPoolExecutor(max_workers=6) as pool:
                    responses=list(pool.map(call,[dict(action='job',id=i,op='block',stamp=i,ack=True) for i in files]))
                ids={r['accepted']['nonce'] for r in responses}
                self.assertEqual(len(ids),16)
                view=call(dict(action='state'))
                self.assertNotIn('jobs',view['settings'])
                self.assertEqual({j['nonce'] for j in view['jobs']},ids)
                self.assertEqual({j['name'] for j in view['jobs']},set(files))

    def test_scroll_search(self):
        def page(*ids):
            songs=[dict(songmid=i,name=str(i),singer='artist') for i in ids]
            return io.BytesIO(json.dumps(dict(list=songs,hasMore=True)).encode())

        first=dict(query='song',source='wy')
        with (patch.multiple(server,sessions={'s':time.monotonic()+60},tokens={'s':'token'},results={}),
              patch.object(server.request,'build_opener') as opener, tempfile.TemporaryDirectory() as tmp,
              patch.object(server,'COMMAND',Path(tmp)/'actions.json')):
            fetch=opener.return_value.open
            fetch.side_effect=[page(1,2),TimeoutError(),page(2,3,3),page(2,3),page(4)]
            code,a=server.search(first,'s')
            self.assertEqual(code,200)
            choice=a['songs'][0]['id']
            cursor=dict(cursor=a['next'])
            with self.assertRaises(TimeoutError):
                server.search(cursor,'s')
            code,b=server.search(cursor,'s')
            self.assertIn('page=2',fetch.call_args.args[0].full_url)
            self.assertEqual([s['name'] for s in b['songs']],['3'])
            self.assertEqual(server.search(cursor,'s')[0],409)
            self.assertEqual(server.search(dict(cursor=b['next']),'s'),(200,dict(songs=[],next=None)))
            job=dict(action='job',op='download',choice=choice)
            settings={}
            self.assertEqual(server.update(job,{},settings,'s',{'files':{}}),200)
            self.assertEqual(settings['jobs'][0]['song']['songmid'],1)
            server.search(dict(first,source='tx'),'s')
            self.assertEqual(server.update(job,{}, {},'s',{'files':{}}),409)

    def test_panel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root/'records'
            data.mkdir()
            (root/'music').mkdir()
            (root/'panel').mkdir()
            db = data/'同步记录.json'
            db.write_text(json.dumps({'tracks':{'wy_1':{'status':'failed-source','retry':time.time()+3600}}}))
            http = server.ThreadingHTTPServer(('127.0.0.1',0),server.Panel)
            threading.Thread(target=http.serve_forever,daemon=True).start()
            self.addCleanup(http.server_close)
            self.addCleanup(http.shutdown)

            def call(action,**kwargs):
                url = 'http://127.0.0.1:%d/api'%http.server_port
                headers = {'Content-Type':'application/json','X-Panel':'1','X-Session':'test'}
                try:
                    with request.urlopen(request.Request(url,json.dumps(dict(action=action,**kwargs)).encode(),headers),timeout=3) as response:
                        return response.status
                except error.HTTPError as exc:
                    exc.close()
                    return exc.code

            with (patch.multiple(server,DB=db,COMMAND=root/'panel/actions.json',sessions={}),
                  patch('os.path.ismount',return_value=True),
                  patch.multiple(main,DATA=data,LIB=root/'music',create=True,wait_for_change=unittest.mock.Mock(side_effect=StopIteration),
                                 singles=lambda:[],groups=lambda:[],favorites=lambda:[]),
                  patch.object(main,'playlist',return_value=[]) as playlist):
                self.assertEqual(call('state'),401)
                self.assertEqual(call('pause',paused=True),401)
                server.sessions['test'] = time.monotonic()+60
                self.assertEqual(call('state'),200)
                self.assertEqual(call('pause',paused=True),200)
                with self.assertRaises(StopIteration):
                    main.run()
                self.assertTrue(json.loads(db.read_text(encoding='utf8'))['暂停'])
                self.assertEqual(call('pause',paused=False),200)
                self.assertEqual(call('subscribe',source='wy',value='https://example.org/playlist?id=42'),400)
                self.assertEqual(call('subscribe',source='wy',value='https://music.163.com/#/playlist?id=42'),200)
                self.assertEqual(call('subscribe',source='wy',value='42'),409)
                self.assertEqual(call('retry',id='wy_1'),200)
                with self.assertRaises(StopIteration):
                    main.run()
                self.assertEqual(json.loads(db.read_text(encoding='utf8'))['tracks']['wy_1']['retry'],0)
                playlist.assert_called_once_with('wy','42')
                self.assertEqual(call('refresh'),200)
                with self.assertRaises(StopIteration):
                    main.run()
                self.assertEqual(playlist.call_count,2)
                self.assertEqual(call('unsubscribe',id='wy:42'),200)
                with self.assertRaises(StopIteration):
                    main.run()
                self.assertFalse(json.loads(db.read_text(encoding='utf8'))['订阅'])
                self.assertEqual(call('logout'),200)
                self.assertEqual(call('state'),401)
