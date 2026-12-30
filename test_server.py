import json
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import server as s


class Workbench(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = patch.object(s, "STORE", Path(temp.name))
        store.start()
        self.addCleanup(store.stop)
        s.setup()
        models = patch.object(s, "models", return_value=["A","B"])
        models.start()
        self.addCleanup(models.stop)
        self.cfg = dict(name="test", set="core", labels=["A","B"], ids=["Q01","Q05","Q06"], workers=2, repeats=2)

    def test_reference_and_validation(self):
        ds = s.datasets()["advanced"]
        s.validate_dataset(ds)
        self.assertEqual(len(ds["cases"]),24)
        self.assertEqual(ds["cases"][7]["value"],515)
        self.assertAlmostEqual(ds["cases"][12]["value"],3/12-200/1040)
        self.assertEqual(ds["cases"][-1]["value"],515/4)
        for bad in [dict(rows=[["a",-1]]),dict(cases=ds["cases"]*2),dict(cases=[])]:
            with self.assertRaises(ValueError):
                s.validate_dataset(dict(ds,**bad))
        for bad in [dict(workers=9),dict(labels=["invalid"]),dict(ids=["missing"])]:
            with self.assertRaises(ValueError):
                s.create({**self.cfg,**bad})

    def test_worker_and_cohort(self):
        job = s.create(self.cfg)
        def reply(model, messages, timeout, **kwargs):
            q=next(c["id"] for c in job["cases"] if messages[1]["content"].startswith(c["question"]))
            return s.bench.scripted(q,int(model=="B"))(messages,timeout), None
        with patch.object(s.bench,"chat",reply):
            s.execute(job,threading.Event())
        self.assertEqual(job["state"],"done")
        self.assertEqual(job["done"],12)
        self.assertEqual([r["id"] for r in job["regressions"]],["Q05","Q05"])
        self.assertEqual(s.jobs()[0]["cohort"],s.summary(job)["cohort"])
        other = s.create({**self.cfg,"ids":["Q01"]})
        self.assertNotEqual(s.summary(job)["cohort"],s.summary(other)["cohort"])
        self.assertIsNone(job["metrics"][0][5])

    def test_cancel_and_restart(self):
        job = s.create(self.cfg)
        stop=threading.Event()
        stop.set()
        s.execute(job,stop)
        self.assertEqual(job["state"],"stopped")
        self.assertEqual(job["done"],0)
        s.save(s.STORE/"runs"/"interrupted.json",s.create(self.cfg))
        s.setup()
        self.assertTrue(all(j["state"]=="stopped" for j in s.jobs()))

    def test_http_import_and_origin(self):
        with s.ThreadingHTTPServer(("127.0.0.1",0),s.Handler) as http, patch.object(s,"PORT",http.server_port):
            threading.Thread(target=http.serve_forever,daemon=True).start()
            try:
                for origin,expected in [("https://example.org",403),(f"http://127.0.0.1:{s.PORT}",200)]:
                    with closing(HTTPConnection("127.0.0.1",s.PORT,timeout=4)) as conn:
                        conn.request("POST","/api/import",json.dumps(s.datasets()["core"]),
                                     {"Origin":origin,"Content-Type":"application/json"})
                        response=conn.getresponse()
                        self.assertEqual(response.status,expected)
                        if expected==200:
                            self.assertIn(json.loads(response.read())["id"],s.datasets())
            finally:
                http.shutdown()
