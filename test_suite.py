import signal
import unittest
from unittest.mock import MagicMock, patch, call

import suite
import config


class SuiteTest(unittest.TestCase):
    def test_service_settings(self):
        self.assertEqual(config.api_base('https://lx.example.org/player/'),'https://lx.example.org/player/api/')
        for url in ('ftp://host','http://','http://user:pass@host','http://host:70000','http://host/?token=x'):
            with self.assertRaises(ValueError):
                config.api_base(url)
        with patch.dict(suite.os.environ,PUID='1101',PGID='1102'):
            self.assertEqual(suite.identity(),(1101,1102))
        with patch.dict(suite.os.environ,PUID='0'),self.assertRaises(ValueError):
            suite.identity()

    def test_worker_exit_stops_other_jobs(self):
        children = [MagicMock(pid=pid) for pid in (101,102,103)]
        for child in children:
            child.poll.return_value = None
        children[1].poll.return_value = 1
        with (patch.object(suite.signal,'signal'),
              patch.object(suite.os,'killpg',create=True) as kill,
              patch.object(suite.subprocess,'Popen',side_effect=children) as launch,
              self.assertRaises(SystemExit)):
            suite.supervise()
        self.assertEqual([c.args[0][-1] for c in launch.call_args_list],
                         ['/app/main.py','web','commute'])
        self.assertEqual(kill.call_args_list,[call(c.pid,signal.SIGTERM) for c in children])
        for child in children:
            child.wait.assert_called_once()
