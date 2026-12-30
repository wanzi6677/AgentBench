import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import bench


class BenchTest(unittest.TestCase):
    def test_gate(self):
        with TemporaryDirectory() as folder:
            cmd = [sys.executable, str(bench.ROOT/"bench.py"), "--out", folder]
            self.assertEqual(subprocess.run(cmd).returncode, 0)
            self.assertEqual(subprocess.run(cmd+["--gate"]).returncode, 1)
            report = bench.read(Path(folder)/"results.json")
            self.assertEqual(report["regressions"], ["Q05"])
            a, b = report["metrics"]
            self.assertEqual(a[:4], [3/9, 12/18, 1, 6/7])
            self.assertEqual(b[:4], [8/9, 17/20, 1, 1])
            self.assertEqual(report["recall1"], [.9, .9])
            self.assertEqual(a[5:], [0, 0])
            self.assertEqual(b[5:], [0, 1])
            self.assertNotIn("/*DATA*/", (Path(folder)/"index.html").read_text("utf8"))

    def test_answer(self):
        for text, valid in [("33.33333%", True), ("0.333333", True), ("3", False), ("1 或 0.333333", False)]:
            result = dict(answer=text, status="answered", evidence={"rows":[[1/3]]})
            bench.score(dict(value=1/3), result)
            self.assertEqual(result["ok"], valid)

    def test_model_and_judge_contract(self):
        policy = bench.scripted("Q01", 0)
        def fake(model, messages, timeout, **options):
            if model == "judge":
                return dict(content=json.dumps(dict(supported=True, reason="一致"))), None
            return policy(messages, timeout), dict(prompt_tokens=100, completion_tokens=50)

        with TemporaryDirectory() as folder, patch.object(bench, "chat", fake):
            db = bench.orders.example_db(Path(folder))
            result, = bench.run([dict(id="Q01", question="订单笔数", value=3)], "test", 0, [1, 2], db)
            self.assertTrue(result["ok"])
            self.assertAlmostEqual(result["cost"], .0006)
            self.assertTrue(bench.judge("judge", "订单笔数", result)["supported"])
        with patch.object(bench, "chat", return_value=({"content":'{"supported":"false","reason":"x"}'}, None)):
            with self.assertRaises(ValueError):
                bench.judge("judge", "订单笔数", result)
