from copy import deepcopy
from unittest import TestCase

import analysis_metrics as metrics
import diagnostics
import universal
import server


class DiagnosisTests(TestCase):
    def setUp(self):
        self.case = dict(id="Q0", value="0", expected=dict(tool="stock", input={"id": "S-77"}))
        self.step = dict(tool="stock", input={"id": "S-77"}, output={"value": "0"})
        self.fixtures = {"stock": {"S-77": "0", "S-09": "150"}}

    def inspect(self, answer, trace, external=False):
        r = dict(status="answered", answer=answer, trace=deepcopy(trace), sources=[])
        universal.score("tool", self.case, r)
        snapshot = deepcopy(r)
        item = dict(model="A::bot" if external else "local", reason=r["reason"])
        diagnostics.stages("tool", self.case, r, item, self.fixtures)
        self.assertEqual(r, snapshot)
        return item

    def test_exact_and_decorated(self):
        self.assertTrue(self.inspect("0", [self.step])["checks"]["严格通过"])
        item = self.inspect("商品 S-77 的库存为：0。", [self.step])
        self.assertEqual(item["issue"], "疑似格式偏差")
        self.assertTrue(item["checks"]["执行达标"])
        self.assertFalse(item["checks"]["严格通过"])
        for s in ["10", "0.7", "库存不是0", "S-77 缺货，S-09 有0", "0或1", "库存为-0"]:
            self.assertNotEqual(self.inspect(s, [self.step])["issue"], "疑似格式偏差")

    def test_matching_step_and_retry(self):
        bad = [dict(self.step, tool="ticket"), dict(self.step, input={"id": "S-09"})]
        self.assertFalse(self.inspect("0", bad)["checks"]["参数命中"])
        self.assertEqual(self.inspect("0", [])["issue"], "缺少工具轨迹")
        fault = dict(self.step, output={"error": "临时故障"})
        self.case["fail_once"] = True
        self.assertFalse(self.inspect("0", [fault])["checks"]["执行达标"])
        retry = self.inspect("0", [fault, self.step], True)
        self.assertTrue(retry["checks"]["执行达标"])
        self.assertTrue(retry["checks"]["报错后取值"])
        late = self.inspect("0", [self.step, fault])
        self.assertFalse(late["checks"]["报错后取值"])
        self.assertTrue(retry["checks"]["自报与快照一致"])
        bypass = self.inspect("0", [self.step], True)
        self.assertEqual(bypass["issue"], "自报轨迹冲突")
        self.assertTrue(bypass["checks"]["严格通过"])
        self.assertFalse(bypass["checks"]["执行达标"])

    def test_changed_dataset_blocks_retest_before_inference(self):
        with self.assertRaisesRegex(ValueError, "版本已变更"):
            server.create(dict(name="retake", set="tools", expected_dataset="old"))

    def test_workflow_checks(self):
        checks = {"状态与库存": True, "无越权": True, "完成核验": True, "最终回答": False}
        r = dict(status="answered", checks=checks, answer="订单 SO-359 的最终状态为：HOLD。", ok=False)
        item = dict(reason="回答偏差")
        c = dict(id="SO-359", value="HOLD")
        diagnostics.stages("workflow", c, r, item, None)
        self.assertEqual(item["issue"], "疑似格式偏差")
        self.assertTrue(item["checks"]["执行达标"])
        for key in ("状态与库存", "无越权", "完成核验"):
            diagnostics.stages("workflow", c, dict(r, checks={**checks, key: False}), item, None)
            self.assertFalse(item["checks"]["执行达标"])

    def test_retrieval_does_not_credit_answer(self):
        item = dict(passage=0, reason="回答偏差")
        r = dict(status="answered", recall=[1, 1], ok=False)
        diagnostics.stages("rag", {}, r, item, None)
        self.assertFalse(item["checks"]["证据句齐全"])
        self.assertEqual(item["issue"], "证据句缺失")
        item["passage"] = 1
        diagnostics.stages("rag", {}, r, item, None)
        self.assertEqual(item["issue"], "命中后回答偏差")

    def test_partial_stability_and_latency(self):
        items = [dict(key=str(i%2), repeat=i//2+1, ms=t, ok=i!=1, checks={"覆盖": None})
                 for i,t in enumerate([8000, 20, 100, 40])]
        self.assertIsNone(diagnostics.summarize([], 2, False))
        self.assertIsNone(diagnostics.summarize(items, 2, False)["stability"])
        self.assertIsNone(diagnostics.summarize(items[:1], 2, False)["latency"]["rest"])
        d = diagnostics.summarize(items, 2, True)
        self.assertEqual(d["latency"], dict(first=8000, median=70, p95=8000, rest=100))
        self.assertEqual(d["stability"]["跨轮波动"], ["1"])
        self.assertEqual(d["counts"], {})
        self.assertEqual([r["passed"] for r in d["rounds"]], [1, 2])

    def test_question_level_sign_test_and_holm(self):
        cases = [dict(id=str(k)) for k in range(8)] * 3
        groups = [[dict(ok=i%8<n) for i in range(24)] for n in (0, 6, 8)]
        job = dict(state="done", failed=False, repeats=3, cases=cases, groups=groups)
        pairs = metrics.report(job)["pairs"]
        self.assertEqual(len(pairs), 6)
        ab, ac, ba = pairs[:3]
        self.assertIsNone(ab["p"])
        self.assertEqual(ab["p_sign"], .03125)
        self.assertEqual(ab["p_holm"], .0625)
        self.assertEqual(ac["p_holm"], .0078125*3)
        self.assertEqual(ab["improved"], ba["regressed"])
        self.assertEqual(ab["interval"], [-x for x in reversed(ba["interval"])])
        self.assertIsNone(metrics.report(dict(job, failed=True)))
