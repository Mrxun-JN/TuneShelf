from datetime import datetime
from pathlib import Path
import unittest
import tempfile
from unittest.mock import patch

from rotate import TZ, period, choose
import rotate


class Rotation(unittest.TestCase):
    def test_first_start(self):
        with tempfile.TemporaryDirectory() as d, patch.multiple(rotate,STATE=Path(d),MUSIC=Path(d)):
            now=datetime(2026,12,13,5,tzinfo=TZ)
            latest=Path(d)/'rotation.json'
            rotate.refresh(now)
            self.assertFalse(latest.exists())
            (Path(d)/'one.mp3').touch()
            with patch.object(rotate.mutagen,'File') as read:
                read.return_value.info.length=180
                rotate.refresh(now)
                rotate.refresh(datetime(2026,12,16,5,tzinfo=TZ))
            self.assertEqual(rotate.json.loads(latest.read_text('utf8'))['slot'],'2026-12-16')
            self.assertEqual(rotate.json.loads(latest.read_text('utf8'))['tracks'],['one.mp3'])

    def test_period(self):
        for day,hour,slot,days in [(13,3,9,4),(13,4,13,3),(14,16,13,3),
                                   (16,3,13,3),(16,4,16,4),(19,12,16,4),(20,4,20,3)]:
            self.assertEqual(period(datetime(2026,12,day,hour,tzinfo=TZ)),
                             (f'2026-12-{slot:02d}',days))

    def test_cycle(self):
        seen = {}
        for n in range(8):
            batch, seconds = choose(range(100),seen,3000,lambda k:250)
            self.assertEqual(seconds,3000)
            self.assertTrue(set(batch).isdisjoint(seen))
            seen.update(dict.fromkeys(batch,str(n+1)))
        batch,_ = choose(range(101),seen,3000,lambda k:250)
        self.assertIn(100,batch[:5])
        self.assertEqual(len(set(batch)-set(seen)),5)
        self.assertTrue(all(seen.get(k,'1')=='1' for k in batch))
        self.assertEqual(len(choose(range(200),{},3000,lambda k:10)[0]),175)
        with self.assertRaises(RuntimeError):
            choose(range(10),{},3000,lambda k:10)

    def test_manual_rotation(self):
        with tempfile.TemporaryDirectory() as d, patch.object(rotate,'STATE',Path(d)), patch.object(rotate,'plan') as plan:
            plan.side_effect=lambda slot,days,old:dict(slot=slot,tracks=['one'],seconds=1,bytes=1)
            now=datetime(2026,12,13,5,tzinfo=TZ)
            rotate.refresh(now)
            rotate.save(Path(d)/'preferences.json',dict(skip=[],refresh='567'))
            rotate.refresh(now)
            rotate.refresh(now)
            self.assertEqual(plan.call_count,2)
            self.assertEqual(plan.call_args.args[0],'2026-12-13_567')
            rotate.save(Path(d)/'preferences.json',dict(hold=True,skip=[],refresh='999'))
            rotate.refresh(now)
            self.assertEqual(plan.call_count,2)

    def test_replacement(self):
        with tempfile.TemporaryDirectory() as d, patch.object(rotate,'STATE',Path(d)), patch.object(rotate,'plan') as plan:
            sun=datetime(2026,12,13,4,tzinfo=TZ)
            wed=datetime(2026,12,16,4,tzinfo=TZ)
            plan.return_value=dict(slot='2026-12-13',tracks=['one','three'],seconds=1,bytes=8)
            rotate.refresh(sun)
            rotate.refresh(sun)
            self.assertEqual(plan.call_count,1)
            latest=Path(d)/'rotation.json'
            saved=latest.read_bytes()
            plan.side_effect=RuntimeError
            with self.assertRaises(RuntimeError):
                rotate.refresh(wed)
            self.assertEqual(latest.read_bytes(),saved)
            plan.side_effect=None
            plan.return_value=dict(slot='2026-12-16',tracks=['two'],seconds=1,bytes=3)
            rotate.refresh(wed)
            self.assertEqual(rotate.json.loads(latest.read_text('utf8'))['tracks'],['two'])


if __name__=='__main__':
    unittest.main()
