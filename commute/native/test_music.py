import tempfile
import unittest
from music import LIBRARY, TITLE, Path, Problem, sync, refresh_missing


class TestPlaylist(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'managed.json'
        self.exists=False
        self.fail=False
        self.ids=set()
        self.writes=[]
        self.rows=[dict(guid=str(i),audioSpec=dict(path=f'{LIBRARY}/{i}.flac')) for i in range(240)]

    def api(self,route,p=None,write=False):
        if write:
            self.writes.append(route)
        if route=='user/me':
            return dict(guid='user')
        if route=='folder-view/list':
            return dict(folder=dict(tracks=self.rows))
        if route=='playlist/list':
            return dict(list=[dict(name=TITLE,guid='ours')] if self.exists else [])
        if route=='playlist/create':
            assert not self.exists
            self.exists=True
            return dict(guid='ours')
        if route=='track/playlist-detail/list':
            assert p['playlistGUID']=='ours'
            start=(p['page']-1)*p['size']
            return dict(list=[dict(guid=x) for x in sorted(self.ids)[start:start+p['size']]],total=len(self.ids))
        assert p['guid']=='ours' and len(p['trackGUIDs'])<=50
        if route=='playlist/add-track':
            if not self.fail:
                self.ids.update(p['trackGUIDs'])
        elif route=='playlist/remove-track':
            self.ids.difference_update(p['trackGUIDs'])
        else:
            raise AssertionError(route)

    def run_batch(self,start):
        return sync(self.api,dict(slot=str(start),tracks=[f'{i}.flac' for i in range(start,start+104)]),'user',self.path)

    def test_two_batches(self):
        self.assertEqual(self.run_batch(0),104)
        self.writes.clear()
        self.run_batch(0)
        self.assertEqual(self.writes,[])
        self.ids.add('manual')
        before=self.ids.copy()
        self.fail=True
        with self.assertRaisesRegex(Problem,'add-check'):
            self.run_batch(104)
        self.assertEqual(self.ids,before)
        self.fail=False
        self.run_batch(104)
        self.assertEqual(self.ids,{'manual'}|{str(k) for k in range(104,208)})

    def test_unchanged(self):
        self.exists=True
        with self.assertRaisesRegex(Problem,'name-conflict'):
            self.run_batch(0)
        with self.assertRaisesRegex(Problem,'unmatched'):
            self.run_batch(200)
        with self.assertRaisesRegex(Problem,'account-mismatch'):
            sync(self.api,{},'other',self.path)
        self.assertEqual(self.writes,[])

    def test_scan_once(self):
        calls=[]
        tasks=[{'done':False}]
        def scan(method, args=None, write=False):
            if write:
                calls.append((method,args))
                return {}
            if method=='shared-library/list':
                return {'list':[dict(path=LIBRARY,guid='yes'),dict(path='/elsewhere',guid='no')]}
            return {'list':tasks}
        refresh_missing(scan,'sun',self.path)
        self.assertFalse(calls)
        tasks.clear()
        for _ in range(2):
            refresh_missing(scan,'sun',self.path)
        self.assertEqual(calls,[('shared-library/scan',{'guid':'yes'})])

if __name__=='__main__':
    unittest.main()
