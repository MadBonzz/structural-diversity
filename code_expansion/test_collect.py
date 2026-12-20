"""Offline collector checks. All source and progress files live in temporary directories."""
import unittest,sys,subprocess,tempfile,time,threading,contextlib,io
from pathlib import Path
from unittest.mock import patch
import harvest as h

class Collection(unittest.TestCase):
    def test_child_timeout(self):
        with tempfile.TemporaryDirectory(dir=h.BASE) as folder:
            start=Path(folder)/'started'
            end=Path(folder)/'finished'
            child=("from pathlib import Path; import time; "
                   f"Path({str(start)!r}).touch(); time.sleep(2.5); Path({str(end)!r}).touch()")
            code=("import sys,subprocess,time; "
                  f"subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(20)")
            with tempfile.TemporaryFile() as log,self.assertRaises(subprocess.TimeoutExpired):
                with h.fetch_process([sys.executable,'-c',code],log) as proc:
                    deadline=time.monotonic()+15
                    while not start.exists() and time.monotonic()<deadline:time.sleep(.025)
                    self.assertTrue(start.exists())
                    t=time.monotonic()
                    proc.wait(timeout=.25)
            self.assertLess(time.monotonic()-t,2.5)
            time.sleep(2.8)
            self.assertFalse(end.exists())

    def test_queue_and_resume(self):
        with tempfile.TemporaryDirectory(dir=h.BASE) as folder,patch.object(h,'BASE',Path(folder)):
            queue=['fixture/'+str(i)for i in range(25)]
            h.save(h.pool_path(queue[0]),[])
            h.save(h.BASE/'collection_errors.json',{queue[1]:'ValueError: unavailable'})
            called=[];advanced=threading.Event()
            def simulated(repo):
                called.append(repo)
                if repo==queue[2]:
                    self.assertTrue(advanced.wait(5))
                    raise subprocess.TimeoutExpired(['git'],120)
                if repo==queue[18]:
                    time.sleep(.12)
                    advanced.set()
                h.save(h.pool_path(repo),[])
                return 0
            log=io.StringIO()
            with patch.object(h,'fetch',simulated),contextlib.redirect_stdout(log):
                h.collect_queue(queue,workers=2,heartbeat=.05)
                self.assertCountEqual(called,queue[2:])
                self.assertIn('fixture/2',log.getvalue())
                self.assertIn('active',log.getvalue())
                self.assertEqual(h.load(h.BASE/'collection_complete.json')['screened'],25)
                self.assertEqual(len(h.load(h.BASE/'collection_errors.json')),2)
                called.clear()
                h.collect_queue(queue)
                self.assertEqual(called,[])
    def test_network_failure_is_resumable(self):
        with tempfile.TemporaryDirectory(dir=h.BASE)as folder,patch.object(h,'BASE',Path(folder)):
            q=['fixture/a']
            with patch.object(h,'fetch',side_effect=ConnectionError('offline')),self.assertRaises(SystemExit):
                h.collect_queue(q)
            self.assertFalse((h.BASE/'collection_complete.json').exists())
            with patch.object(h,'fetch',side_effect=lambda name:h.save(h.pool_path(name),[]))as call:
                h.collect_queue(q)
                call.assert_called_once()
            self.assertTrue((h.BASE/'collection_complete.json').exists())

if __name__=='__main__':unittest.main(verbosity=2)
