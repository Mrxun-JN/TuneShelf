import unittest, tempfile, json, os
from pathlib import Path
from unittest.mock import patch
import library, catalog, main
from web import server

class Catalog(unittest.TestCase):
    def setUp(self):
        if os.name=='nt':
            self.enterContext(patch.object(os,'O_NOFOLLOW',os.O_BINARY,create=True))
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.lib=self.root/'music'
        self.data=self.root/'records'
        self.panel=self.root/'panel'
        for d in (self.lib,self.data,self.panel):
            d.mkdir()
        self.p=self.lib/'A - B.mp3'
        self.p.write_bytes(b'old')
        self.records={'wy_111':dict(name='A - B',file=self.p.name,status='added')}
        self.cat={'files':{},'blocks':{}}
        self.job=dict(name=self.p.name,stamp=catalog.stamp(self.p),nonce='1'*32)
        self.settings={}
        self.song=dict(source='wy',songmid=111,name='A',singer='B',interval='02:00')
        self.reconcile()

    def reconcile(self,sig=''):
        return catalog.reconcile(self.lib,self.cat,self.records,sig)

    def test_removed(self):
        self.p.unlink()
        self.assertTrue(self.reconcile())
        ids,names=catalog.exclusions(self.cat)
        self.assertIn('wy_111',ids)
        self.assertIn(library.norm('Ａ - B'),names)
        self.assertNotIn(library.norm('A (Live) - B'),names)
        self.p.write_bytes(b'back')
        self.reconcile()
        self.assertFalse(self.cat['blocks'])

    def test_safety(self):
        files=[self.lib/(str(i)+'.mp3') for i in range(6)]
        for p in files:p.write_bytes(b'sample')
        self.reconcile()
        for p in files:p.unlink()
        self.assertFalse(self.reconcile())
        self.assertFalse(self.cat['blocks'])
        self.assertTrue(self.reconcile(self.cat['alert']['signature']))
        self.assertEqual(len(self.cat['blocks']),6)

    @patch.object(main,'LIKED_PID','555')
    def test_paused_then_removed(self):
        def run_once():
            with self.assertRaises(StopIteration):
                main.run()
        with (patch.multiple(main,DATA=self.data,LIB=self.lib,create=True,singles=lambda:[],groups=lambda:[],
                            favorites=lambda:[self.song,dict(self.song,source='tx')],wait_for_change=unittest.mock.Mock(side_effect=StopIteration)),
              patch.object(library,'LIB',self.lib),patch('os.path.ismount',return_value=True),
              patch.object(library,'fetch') as fetch):
            run_once()
            self.p.unlink()
            run_once()
            info=json.loads((self.data/'同步记录.json').read_text('utf8'))
            self.assertEqual(info['本轮跳过']['blocked'],2)
            fetch.assert_not_called()
            self.assertFalse(self.p.exists())

    def test_old_request_cannot_remove_new_version(self):
        self.p.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.perform(dict(self.job,op='trash'))
        self.assertEqual(self.p.read_bytes(),b'changed')

    def test_version_scope_and_blocked_manual_download(self):
        self.perform(dict(op='version',song=self.song))
        ids,labels=catalog.exclusions(self.cat)
        self.assertIn('wy_111',ids)
        self.assertNotIn('tx_111',ids)
        self.assertFalse(labels)
        with self.assertRaisesRegex(ValueError,'屏蔽'):
            self.perform(dict(op='download',song=self.song,quality='auto'))
        self.perform(dict(self.job,op='block'))
        with self.assertRaisesRegex(ValueError,'屏蔽'):
            self.perform(dict(op='download',song=dict(self.song,source='tx'),quality='auto'))
        self.assertEqual(self.p.read_bytes(),b'old')

    def test_upgrade_mismatch_preserves_original(self):
        with self.assertRaisesRegex(ValueError,'升级'):
            self.perform(dict(self.job,op='upgrade',song=dict(self.song,name='A (Live)'),quality='flac'))
        self.assertEqual(self.p.read_bytes(),b'old')

    def perform(self,job):
        return catalog.perform(job,self.cat,self.records,self.lib,self.root/'trash')

    def test_confirmation(self):
        with patch.object(server,'COMMAND',self.panel/'actions.json'):
            args=dict(action='job',op='trash',id=self.p.name,stamp=self.job['stamp'])
            self.assertEqual(server.update(args,{},self.settings,cat=self.cat),400)
            self.assertEqual(server.update(dict(args,confirm=True),{},self.settings,cat=self.cat),200)
            self.assertEqual(server.update(dict(args,confirm=True),{},self.settings,cat=self.cat),409)
            self.assertEqual(server.update(dict(args,id='../login',confirm=True),{},{},cat=self.cat),409)

    @patch('os.path.ismount',return_value=True)
    def test_queue_restart_and_failure(self,_):
        a,b,c=[self.lib/(title+' - B.mp3') for title in 'ABC']
        b.write_bytes(b'b')
        c.write_bytes(b'c')
        self.reconcile()
        catalog.save(self.data/'曲库.json',self.cat)
        command=self.panel/'actions.json'
        with patch.object(server,'COMMAND',command):
            for p in [a,b,c]:
                args=dict(action='job',op='block',id=p.name,stamp=catalog.stamp(p))
                self.assertEqual(server.update(args,{},self.settings,cat=self.cat),200)
            self.assertEqual(server.update(args,{},self.settings,cat=self.cat),409)
            b.write_bytes(b'changed')
            def run():
                settings=json.loads(command.read_text('utf8'))
                return catalog.manage(self.data,self.lib,self.records,settings)
            cat=run()
            self.assertEqual(list(cat['blocks']),[a.name,c.name])
            self.assertEqual([j['success'] for j in cat['history']],[True,False,True])
            self.assertFalse(server.waiting(self.settings,cat))
            self.assertEqual(run()['history'],cat['history'])
            self.assertEqual(server.update(dict(action='job',op='unblock',id=a.name),{},self.settings,cat=cat),200)
            self.assertEqual(len(self.settings['jobs']),1)
            self.assertEqual(list(run()['blocks']),[c.name])

    @patch('os.path.ismount',return_value=True)
    def test_migrate_pending_and_interrupted(self,_):
        legacy=dict(self.job,op='trash')
        self.settings['job']=legacy
        self.cat['active']=legacy['nonce']
        catalog.save(self.data/'曲库.json',self.cat)
        b=self.lib/'B.mp3'
        b.write_bytes(b'b')
        self.reconcile()
        with patch.object(server,'COMMAND',self.panel/'actions.json'):
            args=dict(action='job',op='block',id=b.name,stamp=catalog.stamp(b))
            self.assertEqual(server.update(args,{},self.settings,cat=self.cat),200)
            self.assertEqual(len(self.settings['jobs']),2)
            cat=catalog.manage(self.data,self.lib,self.records,self.settings)
            self.assertTrue(self.p.exists())
            self.assertEqual(list(cat['blocks']),[b.name])
            self.assertIn('中断',cat['history'][1]['result'])
            self.assertFalse(server.waiting(self.settings,cat))
            self.assertFalse(server.waiting(dict(job=legacy),dict(done=legacy['nonce'])))

    def test_trash_and_restore(self):
        with patch.object(library,'publish',side_effect=lambda p,t:t.write_bytes(p.read_bytes())):
            self.perform(dict(self.job,op='trash'))
            self.assertFalse(self.p.exists())
            self.assertIn(self.p.name,self.cat['blocks'])
            self.perform(dict(self.job,op='restore'))
            self.assertEqual(self.p.read_bytes(),b'old')

    def test_swap(self):
        tmp=self.root/'incoming'
        tmp.write_bytes(b'new')
        def publisher(src,dest):
            if src==tmp:raise OSError('full')
            dest.write_bytes(src.read_bytes())
        with patch.object(library,'publish',side_effect=publisher),self.assertRaises(OSError):
            catalog.swap(tmp,self.p,(self.p,self.job,self.root/'trash'))
        self.assertEqual(self.p.read_bytes(),b'old')

if __name__=='__main__':
    unittest.main()
