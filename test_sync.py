import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import library
import main


class SyncTest(unittest.TestCase):
    def setUp(self):
        from web import server
        for module,field,value in [(server,'LIKED_ID','wy:555'),(main,'LIKED_PID','555'),(library,'LIKED_PID','555')]:
            self.enterContext(patch.object(module,field,value))

    def test_missing_likes_id(self):
        from web import server
        settings={}
        with patch.object(server,'LIKED_ID',None):
            self.assertIsNone(server.subscription_view({},settings))
            self.assertFalse(settings['likesEnabled'])
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('records','music','panel'):
                (root/name).mkdir()
            with (patch.multiple(main,DATA=root/'records',LIB=root/'music',LIKED_PID='',create=True,
                                 singles=lambda:[],groups=lambda:[]),
                  patch('os.path.ismount',return_value=True),patch.object(main,'favorites') as likes,
                  patch.object(main,'wait_for_change',side_effect=StopIteration),
                  self.assertRaises(StopIteration)):
                main.run()
            likes.assert_not_called()
            saved=json.loads((root/'records'/'同步记录.json').read_text('utf8'))
            self.assertEqual(saved['订阅'],{})
            self.assertNotIn('收藏总数',saved)

    def test_deleted_playlist_is_not_rediscovered_after_restart(self):
        from web import server
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for d in ('records','music','panel'):
                (root/d).mkdir()
            command=root/'panel'/'actions.json'
            cache=root/'records'/'订阅快照.json'
            cache.write_text(json.dumps({'tx:42':{'name':'old','tracks':[]}}))
            settings={'subs':{'tx:42':'old'}}
            copies=[dict(source='wy',sourceListId=main.LIKED_PID,name='红心'),
                    dict(source='tx',sourceListId='42',name='old')]
            with (patch.object(server,'COMMAND',command),
                  patch.multiple(main,DATA=root/'records',LIB=root/'music',create=True,
                                 singles=lambda:[],groups=lambda:list(copies),
                                 wait_for_change=unittest.mock.Mock(side_effect=StopIteration)),
                  patch('os.path.ismount',return_value=True),
                  patch.object(main,'favorites',return_value=[]) as likes,
                  patch.object(main,'playlist',return_value=[]) as other):
                for ident in [server.LIKED_ID,'tx:42']:
                    self.assertEqual(server.update(dict(action='deleteSub',id=ident),{},settings),200)
                for _ in range(2):
                    with self.assertRaises(StopIteration):
                        main.run()
                likes.assert_not_called()
                other.assert_not_called()
                self.assertEqual(json.loads(cache.read_text('utf8')),{})
                self.assertEqual(server.update(dict(action='subscribe',source='tx',value='42'),{},settings),200)
                with self.assertRaises(StopIteration):
                    main.run()
                other.assert_called_once_with('tx','42')
                likes.assert_not_called()

    def test_unsubscribe_clears_cached_likes_and_restores(self):
        liked=dict(source='wy',songmid=123,name='A',singer='B')
        copies=[dict(source='wy',sourceListId=int(library.LIKED_PID),name='红心',list=[liked]),
                dict(source='tx',sourceListId='42',name='保留',list=[])]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=root/'records'
            for d in (data,root/'music',root/'panel'):
                d.mkdir()
            original=root/'music'/'本地.mp3'
            original.write_bytes(b'keep')
            snapshots=[]
            def advance(previous,seconds):
                db=json.loads((data/'同步记录.json').read_text('utf8'))
                snapshots.append((db.get('收藏总数'),db['本轮跳过'].get('known',0)))
                self.assertEqual(list(db['订阅']),['tx:42'])
                if len(snapshots)==3:
                    raise StopIteration
                (root/'panel'/'actions.json').write_text(json.dumps({'pausedSubs':{'wy:'+library.LIKED_PID:'暂停'}} if len(snapshots)==1 else {}))
            with (patch.multiple(main,DATA=data,LIB=root/'music',create=True,wait_for_change=advance,
                                 singles=lambda:[],groups=lambda:list(copies),files=lambda:None),
                  patch('os.path.ismount',return_value=True),patch.object(main,'playlist',return_value=[]) as other,
                  patch.object(main,'favorites',return_value=[liked]) as likes,
                  patch.object(main,'obtain',return_value=('existing',original)) as fetch):
                with self.assertRaises(StopIteration):
                    main.run()
                self.assertEqual(snapshots,[(1,0),(None,0),(1,1)])
                self.assertEqual(likes.call_count,2)
                other.assert_called_once_with('tx','42')
                fetch.assert_called_once()
                self.assertEqual(original.read_bytes(),b'keep')

    def test_daily_download_retry(self):
        song=dict(source='wy',songmid=123,name='A',singer='B',interval='02:00')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for d in ('records','music','panel'):
                (root/d).mkdir()
            with (patch.multiple(main,DATA=root/'records',LIB=root/'music',create=True,
                                 singles=lambda:[],favorites=lambda:[song],groups=lambda:[],
                                 files=lambda:None,wait_for_change=unittest.mock.Mock(side_effect=StopIteration)),
                  patch('os.path.ismount',return_value=True),
                  patch.object(main,'obtain',return_value=('failed-source',None)) as fetch):
                t=main.time.time()
                for offset,calls in [(0,1),(3601,1),(86399,1),(86400,2)]:
                    with patch('time.time',return_value=t+offset),self.assertRaises(StopIteration):
                        main.run()
                    self.assertEqual(fetch.call_count,calls)

    def test_subscribe(self):
        t = main.datetime(2026,12,15,2,59,tzinfo=main.BEIJING).timestamp()
        self.assertEqual(main.next_refresh(t),t+60)
        self.assertEqual(main.next_refresh(t+60),t+60+86400)
        a,b = [dict(source='tx',songmid=str(i)) for i in (1,2)]
        g = dict(source='tx',sourceListId='42',name='订阅',list=[a])
        cache,db = {},{}
        with tempfile.TemporaryDirectory() as folder, patch.object(main,'DATA',Path(folder),create=True), patch.object(main,'playlist') as remote:
            def read(now,groups=(g,)):
                issues = {}
                songs = main.subscriptions(groups,cache,now,db,issues)
                return [s for s,_,_ in songs],issues
            remote.return_value = [a]
            self.assertEqual(read(t),([a],{}))
            cache = json.loads((Path(folder)/'订阅快照.json').read_text(encoding='utf8'))
            read(t+59)
            remote.assert_called_once_with('tx','42')
            remote.return_value = [a,b]
            self.assertEqual(read(t+60),([a,b],{}))
            self.assertEqual(read(t+300),([a,b],{}))
            self.assertEqual(remote.call_count,2)
            remote.side_effect = TimeoutError()
            late = t+86400+3600
            self.assertEqual(read(late),([a,b],{'tx:42':'TimeoutError'}))
            read(late+120)
            self.assertEqual(remote.call_count,3)
            remote.side_effect = None
            remote.return_value = [b]
            self.assertEqual(read(late+1800),([b],{}))
            self.assertEqual(read(late+1900,[]),([],{}))
            self.assertFalse(cache)
            self.assertEqual(read(late+2000),([b],{}))
            self.assertEqual(remote.call_count,5)

    def test_pages(self):
        a,b = [dict(songmid=i) for i in (1,2)]
        with patch.object(library,'api',side_effect=[dict(total=3,list=[a,a]),dict(total=3,list=[b])]) as api, patch('time.sleep'):
            self.assertEqual(library.playlist('wy','42'),[a,b])
            self.assertIn('source=wy&id=42&page=2',api.call_args.args[0])
        with patch.object(library,'api',return_value=dict(total=3,list=[a])),patch('time.sleep'):
            with self.assertRaisesRegex(ValueError,'incomplete'):
                library.playlist('wy','42')

    @patch.object(main,'HISTORY',{'wy_789'})
    def test_poll(self):
        a = dict(source='wy', songmid=123, name='A', singer='B', interval='02:00')
        b = dict(source='tx', meta={'songmid':'abc'}, name='Ａ', singer='B', interval='02:00')
        c = dict(source='tx', meta={'songmid':'other'}, name='A (Live)', singer='B', interval='02:30')
        d = dict(a, songmid=456, name='D')
        old = dict(a, songmid=789, name='Old')
        lists = [{'name':'外部','source':'tx','sourceListId':'123','list':[b]},
                 {'name':'点歌','source':'webplayer','list':[a,d]},
                 {'name':'普通自建','source':'webplayer','list':[dict(a,songmid=999)]}]
        def mock_api(route):
            if route=='user/list':
                return {'userList':lists}
            if 'source=tx' in route:
                return {'list':[b,c],'total':2}
            return {'list':[a,old],'total':2}
        def download(s,q,tmp):
            tmp.write_bytes(s['name'].encode())
        def publish(src,dest):
            # The real Linux hard-link publish is tested on the NAS.
            with dest.open('xb') as f:
                f.write(src.read_bytes())
        def stop(_):
            raise StopIteration
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base/'records').mkdir()
            (base/'D - B.mp3').write_bytes(b'original')
            with (patch.multiple(library, STATE=base, LIB=base, MANUAL=base, api=mock_api,
                                 check=lambda *args:('.flac',None),fetch=download,publish=publish),
                  patch.multiple(main, LIB=base, DATA=base/'records',create=True),
                  patch('os.path.ismount',return_value=True), patch('time.sleep',stop)):
                for _ in range(2):
                    with self.assertRaises(StopIteration):
                        main.run()
                records = json.loads((base/'records'/'同步记录.json').read_text(encoding='utf8'))['tracks']
                self.assertEqual(len(records),4)
                self.assertEqual(len(list(base.glob('*.flac'))),2)
                self.assertEqual(records['tx_abc']['status'],'existing')
                self.assertEqual(records['wy_456']['status'],'existing')
                lists.clear()
                with self.assertRaises(StopIteration):
                    main.run()
                self.assertEqual((base/'D - B.mp3').read_bytes(),b'original')
                self.assertTrue((base/'A (Live) - B.flac').exists())


if __name__=='__main__':
    unittest.main()
