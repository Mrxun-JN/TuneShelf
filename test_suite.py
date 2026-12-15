import signal
import unittest
from unittest.mock import MagicMock, patch, call

import suite


class SuiteTest(unittest.TestCase):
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
