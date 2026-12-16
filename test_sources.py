import base64,io,json,unittest,zipfile
from unittest.mock import patch
from web import sources
import main

def archive(entries):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,raw in entries:
            z.writestr(name,raw)
    return dict(name='test.zip',content=base64.b64encode(out.getvalue()).decode())

class SourcesTest(unittest.TestCase):
    def test_old_retries(self):
        t=main.datetime(2026,12,15,10,tzinfo=main.BEIJING).timestamp()
        old=dict(status='failed-source',time=main.local_time(t),retry=t+3600)
        db=dict(tracks={'old':old,'manual':dict(old,retry=0),'daily':dict(old,retry=t+86400)})
        main.migrate_retries(db)
        main.migrate_retries(db)
        self.assertEqual([r['retry'] for r in db['tracks'].values()],[t+86400,0,t+86400])

    def test_archive(self):
        data=archive([('folder/音源.js','测试'),('note.txt','note'),('a.JS','test')])
        self.assertEqual(sources.unpack([data]),[('音源.js','测试'),('a.JS','test')])
        for items in [[('../a.js','bad')],[('audio.mp3','hi')],[('x.js',b'a'*(2*1024*1024+1))],
                      [(f'{i}.js','test') for i in range(33)]]:
            with self.assertRaises(sources.Problem):
                sources.unpack([archive(items)])

    @patch.object(sources,'LX_USER','listener')
    def test_private_only_and_partial_failure(self):
        rows=[dict(owner='open',id='open.js',isPublic=True)]
        def call(route,**args):
            if route=='upload':
                if args['filename']=='old.js':
                    raise sources.Problem('同名音源已存在，未覆盖')
                rows.append(dict(owner='listener',id='new.js',enabled=False))
                return {'id':'new.js'}
            if route=='toggle':
                self.assertEqual(args['id'],'new.js')
                rows[1]['enabled']=args['enabled']
                return rows[1]
            self.assertEqual(route,'list?username=listener')
            return rows
        with patch.object(sources,'batch',dict(items=[],total=2,running=True)):
            sources.process(call,[('old.js','test'),('new.js','test')])
            self.assertEqual([i['ok'] for i in sources.progress()['items']],[False,True])
            self.assertTrue(rows[1]['enabled'])
            self.assertEqual(len(sources.listing(call)),1)
            with self.assertRaises(sources.Problem):
                sources.handle(dict(action='toggle',id='open.js',enabled=False),call)
            sources.handle(dict(action='toggle',id='new.js',enabled=False),call)
            self.assertFalse(rows[1]['enabled'])
