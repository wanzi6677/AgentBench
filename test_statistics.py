import unittest
import threading
from unittest.mock import patch
import universal as u
import analysis_metrics as a


class Statistics(unittest.TestCase):
    def test_intervals(self):
        low,high=a.wilson(5,10)
        self.assertAlmostEqual(low,.23659,places=4)
        self.assertAlmostEqual(high,.76341,places=4)
        self.assertIsNone(a.bootstrap([0,0]))
        self.assertIsNone(a.agreement([(True,True)])["kappa"])
        self.assertEqual(a.agreement([(True,True),(False,False)])["kappa"],1)
        self.assertEqual(a.agreement([(True,False),(False,True)])["kappa"],-1)

    def test_mcnemar_and_repeats(self):
        job=dict(state="done",failed=False,repeats=1,cases=[dict(id=str(i)) for i in range(8)],
                 groups=[[dict(ok=False)]*8,[dict(ok=True)]*6+[dict(ok=False)]*2])
        pair=a.report(job)["pairs"][0]
        self.assertEqual((pair["wins"],pair["losses"],pair["ties"]),(6,0,2))
        self.assertEqual(pair["p"],.03125)
        job["cases"]*=2
        job["repeats"]=2
        for g in job["groups"]:
            g.extend([dict(ok=False)]*8)
        stats=a.report(job)
        self.assertEqual(stats["scores"][1]["questions"],8)
        self.assertEqual(stats["scores"][1]["changed"],6)
        self.assertIsNone(stats["pairs"][0]["p"])
        job["state"]="stopped"
        self.assertIsNone(a.report(job))

    def test_format_diagnostic(self):
        cases=[dict(value=12)]*4
        group=[dict(status="answered",ok=False,answer=s) for s in ["x\n**12**","y\n12","12 or 3","120"]]
        self.assertEqual(a.diagnostic(cases,group),[0,1])
        self.assertFalse(any(r["ok"] for r in group))

    def test_retrieval(self):
        docs={"1":"青岛苹果汁","2":"黑莓汁","3":"草莓汁"}
        self.assertEqual(u.retrieve("青岛苹果",docs,"bm25")[0]["source"],"1")
        r=a.retrieval([{"sources":["2"]}],[{"sources":[{"source":"1"},{"source":"2"}]}])
        self.assertEqual(r["mrr"],0.5)
        self.assertEqual(r["precision"],0.5)
        self.assertAlmostEqual(r["ndcg"],0.63092975)

    def test_panel_resumes(self):
        stop=threading.Event()
        r={"answer":"x"}
        def grade(model,case,review):
            review.update(ok=model!="B",judge={"reason":model})
        with patch.object(u,"grade",side_effect=grade) as mock:
            self.assertFalse(u.panel(["A","B","C"],{},r,stop.set,stop))
            self.assertEqual(len(r["votes"]),1)
            stop.clear()
            self.assertTrue(u.panel(["A","B","C"],{},r,lambda:None,stop))
            self.assertEqual(mock.call_count,3)
            self.assertTrue(r["judge"]["disputed"])
            self.assertTrue(r["ok"])
