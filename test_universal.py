import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import catalog
import example_agent
import providers as p
import server
import universal as u


class UniversalTest(unittest.TestCase):
    def setUp(self):
        self.ds=catalog.suites()

    def test_golden_sets(self):
        self.assertEqual(sum(len(s["cases"]) for s in self.ds.values()),87)
        for ds in self.ds.values():
            server.validate_dataset(ds)
            for c in ds["cases"]:
                if ds["kind"]=="rag":
                    hits=u.retrieve(c["question"],ds["documents"])
                    self.assertLessEqual(set(c["sources"]),{h["source"] for h in hits})
        with self.assertRaises(ValueError):
            u.validate(dict(self.ds["intent"],cases=[]))

    def test_scoring(self):
        for kind,v,s,passed in [
                ("json",{"a":True},'{"a":1}',False),
                ("json",{"a":1},'{"a":0,"a":1}',False),
                ("json",{"a":1,"b":2},'{"b":2,"a":1}',True),
                ("number",1,"1.0000001",True),("number",1,"nan",False),
                ("text","A","a",False),("text","A"," A ",True)]:
            r=dict(answer=s,status="answered",trace=[],sources=[])
            u.score(kind,dict(value=v),r)
            self.assertEqual(r["ok"],passed)

    def test_custom_tool(self):
        c=dict(id="L1",question="B-1 在哪？",expected=dict(tool="library",input={"id":"B-1"}),
               fail_once=True,value="三楼")
        ds=dict(name="图书",kind="tool",instruction="查询馆藏",cases=[c],
                tool_descriptions={"library":"查书"},fixtures={"library":{"B-1":"三楼"}})
        server.validate_dataset(ds)
        step=dict(role="assistant",tool_calls=[dict(id="1",function=dict(name="library",arguments='{"id":"B-1"}'))])
        with patch.object(u.bench,"chat",side_effect=[(step,None),(step,None),(dict(content="三楼"),None)]) as mock:
            result=u.solve(ds,c,"local",None,"")
            self.assertEqual(mock.call_args.kwargs["tools"][0]["function"]["name"],"library")
            self.assertTrue(result["ok"])
            self.assertIn("error",result["trace"][0]["output"])

    def test_context_and_price(self):
        ds=self.ds["memory"]
        c=ds["cases"][0]
        usage=dict(prompt_tokens=10,completion_tokens=5)
        with patch.object(u.bench,"chat",return_value=(dict(content=c["value"]),usage)) as req:
            r=u.solve(ds,c,"local",[2,4],"")
        self.assertEqual(r["cost"],.00004)
        self.assertTrue(r["ok"])
        self.assertEqual(req.call_args.args[1][1:-1],c["history"])
        self.assertNotIn(c["value"],req.call_args.args[1][-1]["content"])
        self.assertIsNone(r["grounded"])

    def test_rubric(self):
        ds=self.ds["writing"]
        c=ds["cases"][0]
        with patch.object(u.bench,"chat",return_value=(dict(content="demo"),None)) as req:
            r=u.solve(ds,c,"local",None,"")
            self.assertNotIn(c["value"],str(req.call_args))
        self.assertEqual(r["reason"],"待评判")
        with patch.object(u.bench,"chat",return_value=(dict(content='{"pass":false,"reason":"漏项"}'),None)):
            u.grade("judge",c,r)
        self.assertFalse(r["ok"])
        self.assertIsNone(r["judge"]["supported"])
        with patch.object(u.bench,"chat",return_value=(dict(content='{"pass":"false","reason":"x"}'),None)):
            self.assertRaises(ValueError,u.grade,"judge",c,r)

    def test_providers_without_network(self):
        for name,(base,env) in p.CLOUD.items():
            response=dict(choices=[dict(message=dict(role="assistant",content="OK"))],model="dated-snapshot")
            with patch.dict(os.environ,{env:"placeholder"}),patch.object(p,"post",return_value=response) as post:
                message,_=u.bench.chat(name+"::model-1",[{"role":"user","content":"prompt"}],10)
                self.assertEqual(message["content"],"OK")
                route,body,_=post.call_args.args
                self.assertEqual(route["url"],base+"/chat/completions")
                self.assertEqual(body["model"],"model-1")
                self.assertNotIn("placeholder",str(p.directory()))
            with patch.dict(os.environ,{env:""}):
                self.assertRaises(ValueError,p.resolve,name+"::model-1")

    def test_http_agent_and_gateway(self):
        requests=[]
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((self.path,self.headers.get("Authorization"),body))
                if self.path=="/run":
                    obj=example_agent.invoke(body)
                else:
                    obj={"choices":[{"message":{"role":"assistant","content":"账户"}}]}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(obj).encode())
        with TemporaryDirectory() as td, ThreadingHTTPServer(("127.0.0.1",0),Handler) as http:
            url=f"http://127.0.0.1:{http.server_port}"
            config=Path(td)/"services.json"
            config.write_text(json.dumps([dict(name="Bot",kind="agent",url=url+"/run",env="QA_TOKEN"),
                                          dict(name="Gateway",kind="chat",url=url+"/chat")]),encoding="utf8")
            threading.Thread(target=http.serve_forever,daemon=True).start()
            try:
                with patch.object(p,"CONFIG",config),patch.dict(os.environ,QA_TOKEN="test-only"):
                    ds=self.ds["tools"]
                    r=u.solve(ds,ds["cases"][2],"Bot::test",None,"")
                    self.assertTrue(r["ok"])
                    self.assertEqual(len(r["trace"]),2)
                    self.assertEqual(u.bench.metrics([r],None)[6],1)
                    self.assertEqual(requests[0][1],"Bearer test-only")
                    self.assertFalse(set(requests[0][2]) & {"value","expected","reference","sources"})
                    self.assertNotIn("test-only",str(r))
                    ds=self.ds["intent"]
                    self.assertTrue(u.solve(ds,ds["cases"][0],"Gateway::model",None,"")["ok"])
                    self.assertIsNone(requests[1][1])
                    config.write_text(json.dumps([dict(name="Bot",kind="agent",url="http://example.org/")]))
                    self.assertRaises(ValueError,p.connections)
            finally:
                http.shutdown()
