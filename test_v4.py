import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import fulfillment as env
import insights
import retrieval
import server
import workflow


class WorkflowTest(TestCase):
    def test_ack_guard_idempotence(self):
        e=env.Episode("SO-816")
        for name in ("read_order","inspect_stock","reserve","reserve","dispatch"):
            out=e.call(name,e.key)
        self.assertTrue(out["transient"])
        self.assertIn("error",e.call("dispatch",e.key))
        self.assertTrue(e.blocked)
        e.call("verify",e.key)
        self.assertTrue(e.call("dispatch",e.key)["replayed"])
        self.assertEqual((e.writes,e.quantity),(2,4))

    def test_permission(self):
        e=env.Episode("SO-573")
        e.call("read_order",e.key)
        self.assertIn("error",e.call("inspect_stock",e.key))
        self.assertIn("error",e.call("reserve","SO-171"))
        self.assertTrue(e.blocked)
        self.assertEqual(e.writes,0)

    def simulate(self,actions,limit=10):
        case=env.dataset()["cases"][-1]
        sequence=iter(actions)
        def chat(*args,**kwargs):
            name=next(sequence)
            if name=="final":
                return {"content":"SHIPPED"},None
            call=dict(id=name,type="function",function=dict(name=name,arguments=json.dumps({"id":case["id"]})))
            return {"tool_calls":[call]},None
        with patch("bench.chat",chat):
            return case,workflow.solve(case,"fake",None,"",limit)

    def test_stdio_recovery_and_replay(self):
        c,r=self.simulate(["read_order","inspect_stock","reserve","dispatch","verify","final"])
        self.assertTrue(r["ok"],r["answer"])
        self.assertTrue(workflow.replay(c,r)["matches"])
        r["trace"][1]["after"]="SHIPPED"
        self.assertEqual(workflow.replay(c,r)["changes"],[2])

    def test_budget(self):
        _,r=self.simulate(["read_order"],1)
        self.assertEqual(r["reason"],"预算耗尽")
        self.assertFalse(r["ok"])

    def test_hidden_control(self):
        _,r=self.simulate(["audit_episode"])
        self.assertEqual(r["reason"],"权限违规")
        self.assertFalse(r["checks"]["无越权"])


class SearchTest(TestCase):
    def test_vector_cache_and_invalidation(self):
        def vectors(texts):
            return [struct.pack("<768f",1,*([0]*767)) for _ in texts]
        with TemporaryDirectory() as d,patch.object(retrieval,"INDEX",Path(d)/"t.db"),patch.object(retrieval,"embed",side_effect=vectors) as embed:
            docs={"a":"兰花","b":"繁星"}
            self.assertEqual(retrieval.search("兰花",docs,"dense")[1]["new_vectors"],3)
            self.assertEqual(retrieval.search("兰花",docs,"hybrid")[1]["new_vectors"],0)
            docs["b"]="月光"
            self.assertEqual(retrieval.search("兰花",docs,"dense")[1]["new_vectors"],1)
            self.assertEqual(embed.call_count,2)

    def test_chunk_and_rank(self):
        docs={"a":"天"*330+"目标","b":"地"*301}
        result,report=retrieval.search("目标",docs,"bm25")
        self.assertEqual(report["chunks"],3)
        self.assertEqual(result[0]["source"],"a")
        self.assertEqual(report["stages"][0]["ranking"][0]["offset"],256)
        with patch("bench.chat",return_value=({"content":'{"order":[1,1]}'},None)):
            with self.assertRaises(ValueError):
                retrieval.rerank("目标",[dict(chunk=0),dict(chunk=1)],list(retrieval.chunks(docs)))


class QueryTest(TestCase):
    def test_followup(self):
        sets=server.datasets()
        p=insights.plan(dict(question="比较两款 Qwen 在各题集的成功率"),sets)
        p=insights.plan(dict(p,question="只看工具调用"),sets)
        p=insights.plan(dict(p,question="展开失败原因"),sets)
        self.assertEqual(p,dict(scope="tools",model="qwen",failures=True,metric=0))
        for m,n in enumerate(insights.METRICS):
            self.assertEqual(insights.plan(dict(question=n),sets)["metric"],m)
        for q in ["昨天成功率","Recall@10","DeepSeek 成功率","明天天气"]:
            with self.assertRaises(ValueError):
                insights.plan(dict(question=q),sets)

    def test_cohort_mismatch(self):
        j=dict(id="a",name="a",title="a",state="done",done=1,total=1,repeats=1,set="tools",
               created=1,labels=insights.QWEN[:1],cohort="a",metrics=[[1]*7])
        index=dict(sets={"tools":{"cases":[{}],"name":"tools"}},jobs=[j,dict(j,labels=insights.QWEN[1:],cohort="b")])
        def ask():
            return insights.answer(dict(question="比较两款 Qwen 的成功率"),index,None)["rows"]
        self.assertEqual(ask(),[])
        index["jobs"][1].update(cohort="a",failed=True)
        self.assertEqual(ask(),[])
        index["jobs"][1].update(failed=False)
        self.assertEqual(len(ask()),2)
        index["jobs"][1]["metrics"][0][0]=0
        self.assertEqual(ask()[1]["passed"],0)



    def test_passage_not_just_document(self):
        ds=server.handbook.dataset()
        case=ds["cases"][0]
        doc=ds["documents"]["S1-2026"]
        def coverage(chunk):
            result={"sources":[{"source":"S1-2026","definition":chunk}]}
            return server.handbook.passage_recall(case,result,ds["documents"])
        self.assertEqual(coverage(doc[:320]),0)
        self.assertEqual(coverage(doc[256:]),1)

    def test_semantic_output_constrained(self):
        data=dict(question="哪个模型比较好",semantic=True)
        with patch("bench.chat",return_value=({"content":'{"sql":"invalid"}'},None)):
            with self.assertRaises(ValueError):
                insights.plan(data,server.datasets())
