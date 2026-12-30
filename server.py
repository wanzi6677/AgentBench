"""Local single-GPU evaluation workbench. Python 3.10+."""
import hashlib
import json
import math
import re
import sqlite3
import sys
import threading
import time
import uuid
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import analysis_metrics as stats
import diagnostics
import bench
import orders
import providers
import catalog
import fulfillment
import handbook
import workflow
import universal
import retrieval
from bench import ROOT, read

STORE = ROOT / "workspace"
PORT = 8786
lock = threading.Lock()
active = {}
errors = (HTTPException, OSError, ValueError, KeyError, TypeError, IndexError, AttributeError)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf8")
    for retry in range(5):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if retry==4:
                raise
            time.sleep(0.04)


def datasets():
    small = dict(name="订单分析 · 基础", rows=orders.CORE, cases=read(ROOT/"gold.json"))
    return {"fulfill":fulfillment.dataset(),"core": small, "advanced": orders.dataset(), **catalog.suites(),
            "handbook":handbook.dataset(),"gsm128":read(ROOT/"benchmarks/gsm128.json"),
            **{p.stem: read(p) for p in (STORE/"sets").glob("*.json")}}


def string(s, limit=80):
    if not isinstance(s, str) or not 0 < len(s.strip()) <= limit:
        raise ValueError(f"文本不能为空或超过 {limit} 字符")
    return s.strip()


def validate_dataset(data):
    string(data["name"])
    if data.get("kind")=="workflow":
        if data!=fulfillment.dataset():
            raise ValueError("流程沙箱只接受内置固定场景")
        return
    if data.get("kind","sql")!="sql":
        return universal.validate(data)
    rows, cases = data["rows"], data["cases"]
    if not isinstance(rows, list) or not isinstance(cases, list) or not 1 <= len(rows) <= 1000 or not 1 <= len(cases) <= 200:
        raise ValueError("请提供 1–1000 行订单和 1–200 道题")
    for status, amount in rows:
        string(status, 32)
        if type(amount) != int or not 0 <= amount <= 10**9:
            raise ValueError("金额必须是 0 至 10 亿的整数")
    ids = set()
    for c in cases:
        if not isinstance(c,dict) or not set(c)<=set("id tag question value source sources reference".split()):
            raise ValueError("题目字段不符合模板")
        ident = string(c["id"], 32)
        string(c["question"], 350)
        if ident in ids or type(c["value"]) not in (int,float) or not math.isfinite(c["value"]):
            raise ValueError("题号重复或标准值不是有限数")
        ids.add(ident)
        if "reference" in c:
            string(c["reference"], 5000)
        if "tag" in c:
            string(c["tag"], 30)
        refs = c.get("sources", [])
        if not isinstance(refs, list) or not set(refs + ([c["source"]] if "source" in c else [])) <= set(bench.agent.knowledge.BY_ALIAS.values()):
            raise ValueError("来源须使用 QueryLab 词条 ID")
    json.dumps(data, allow_nan=False)


def local_models():
    with closing(HTTPConnection("127.0.0.1", 1234, timeout=4)) as client:
        client.request("GET","/v1/models")
        return [m["id"] for m in json.loads(client.getresponse().read(500000))["data"]
                if "embed" not in m["id"].lower() and "::" not in m["id"]]


def models():
    try:
        return local_models()
    except errors:
        return []


def setup():
    for kind in ("runs","sets"):
        (STORE/kind).mkdir(parents=True,exist_ok=True)
    for path in (STORE/"runs").glob("*.json"):
        job = read(path)
        if job["state"] in ("running","stopping"):
            job.update(state="stopped", note="服务重新启动，已保留完成的样本")
            save(path,job)


def summary(job):
    info = {k:v for k,v in job.items() if k not in ("groups","cases","rows","prompts","context")}
    info["cohort"] = digest([job["dataset"],job["cases"],job["workers"],job["judge"],*job.get("panel",[])])
    methods=job.get("retrievers",[job.get("retriever","overlap")]*len(job["labels"]))
    extra=[job["max_steps"]] if job.get("max_steps",10)!=10 else []
    info["variants"] = [digest([m,p,*([a] if a!="overlap" else []),*extra])[:8]
                        for m,p,a in zip(job["labels"],job["prompts"],methods)]
    return info


def jobs():
    result = []
    for p in (STORE/"runs").glob("*.json"):
        result.append(summary(read(p)))
    return sorted(result,key=lambda j:j["created"],reverse=True)


def create(cfg):
    name = string(cfg["name"])
    ds = datasets()[cfg["set"]]
    if cfg.get("expected_dataset") and cfg["expected_dataset"]!=digest(ds):
        raise ValueError("题集版本已变更。请新建实验并重新选择题目。")
    chosen = set(cfg.get("ids", []))
    cases = [c for c in ds["cases"] if not chosen or c["id"] in chosen]
    if not cases or chosen and len(chosen) != len(cases):
        raise ValueError("题目选择无效")
    repeats, workers = cfg.get("repeats",1), cfg.get("workers",1)
    if type(repeats)!=int or type(workers)!=int or not 1<=repeats<=5 or not 1<=workers<=4:
        raise ValueError("重复 1–5 轮，并发 1–4")
    labels = cfg["labels"]
    judge = cfg.get("judge") or None
    if not isinstance(labels,list) or not 1 <= len(labels) <= 4:
        raise ValueError("请选择 1–4 个模型")
    available = models()
    kind=ds.get("kind","sql")
    retriever=cfg.get("retriever","overlap") if kind=="rag" else "overlap"
    methods=cfg.get("retrievers",[retriever]*len(labels)) if kind=="rag" else [retriever]*len(labels)
    steps=cfg.get("max_steps",10) if kind=="workflow" else 10
    if type(steps)!=int or not 1<=steps<=10:
        raise ValueError("推理轮数预算为 1–10")
    if retriever not in retrieval.METHODS or not isinstance(methods,list) or len(methods)!=len(labels) or any(x not in retrieval.METHODS for x in methods):
        raise ValueError("未知检索器")
    panel=cfg.get("panel",[])
    if panel and (kind!="rubric" or not isinstance(panel,list) or len(panel)!=2 or len(set([judge,*panel]))!=3):
        raise ValueError("量规评审需要三位不同裁判")
    if kind=="rubric" and not judge:
        raise ValueError("开放任务需要选择评分模型")
    for n,m in enumerate(labels + ([judge] if judge else [])+panel):
        route=providers.resolve(string(m,200))
        if not route and m not in available:
            raise ValueError("模型不可用，请刷新模型列表")
        if route and route["kind"]=="agent" and n<len(labels) and methods[n]!="overlap":
            raise ValueError("外部 Agent 自主管理检索")
        if route and route["kind"]=="agent" and (kind in ("sql","workflow") or n>=len(labels)):
            raise ValueError("HTTP Agent 适用于非 SQL 题集，不能充当裁判")
    prompts = cfg.get("prompts",[""]*len(labels))
    prices = cfg.get("prices",[None]*len(labels))
    if len(prices)!=len(labels) or len(prompts)!=len(labels) or any(not isinstance(p,str) or len(p)>1200 for p in prompts):
        raise ValueError("模型参数不完整或提示词过长")
    for pair in prices:
        if pair is not None and (len(pair)!=2 or any(type(x) not in (float,int) or not math.isfinite(x) or not 0<=x<=1e6 for x in pair)):
            raise ValueError("每百万 token 的两项价格须为有限非负数")
    cases = [dict(c, repeat=i+1) for i in range(repeats) for c in cases]
    return dict(id=uuid.uuid4().hex, name=name, created=time.time(), state="running", labels=labels,
                prompts=prompts, prices=prices, judge=judge, repeats=repeats, workers=workers,
                rows=ds.get("rows",[]), cases=cases, dataset=digest(ds), set=cfg["set"], title=ds["name"],
                kind=kind, panel=panel, retriever=methods[0], retrievers=methods, max_steps=steps,
                context=dict({k:v for k,v in ds.items() if k in ("kind","instruction","fixtures","documents","tool_descriptions")},retriever=retriever),
                groups=[[] for _ in labels], done=0, total=len(cases)*len(labels), phase="推理",
                metrics=[], recall1=[], regressions=[], failed=False, scripted=False)


def refresh(job):
    groups = job["groups"]
    job["metrics"] = [bench.metrics(g,job["judge"]) if g else [None]*7 for g in groups]
    job["recall1"] = [bench.mean(r["recall"][0] for r in g) for g in groups]
    job["regressions"] = [dict(id=c["id"],repeat=c["repeat"],model=i)
                          for i,g in enumerate(groups[1:],1) for c,a,b in zip(job["cases"],groups[0],g)
                          if a["ok"] and not b["ok"]]
    job["failed"] = any(r["status"]=="error" or r.get("judge",{}).get("error") for g in groups for r in g)


def execute(job, stop, checkpoint=None):
    path = STORE/"runs"/(job["id"]+".json")
    def persist(changed=None):
        refresh(job)
        if checkpoint:
            checkpoint(job,changed)
        else:
            save(path,job)
    try:
        with TemporaryDirectory() as folder:
            db = Path(folder)/"orders.db"
            if job["kind"]=="sql":
                with closing(sqlite3.connect(db)) as conn:
                    orders.populate(conn, job["rows"])
            uri = db.as_uri()+"?mode=ro"
            if job["kind"]=="rag" and any(x in ("dense","hybrid","rerank") for x in job.get("retrievers",[])) and not stop.is_set():
                job["phase"]="建立 Nomic 索引"
                persist()
                started=time.perf_counter()
                texts=["search_document: "+part[2] for part in retrieval.chunks(job["context"]["documents"])]
                texts.extend("search_query: "+case["question"] for case in job["cases"])
                added=0
                for start in range(0,len(texts),16):
                    if stop.is_set():
                        break
                    added+=retrieval.vectors(texts[start:start+16])[1]
                job["indexing"]=dict(ms=round((time.perf_counter()-started)*1000,2),new_vectors=added)
            with ThreadPoolExecutor(max_workers=job["workers"]) as pool:
                for i,label in enumerate(job["labels"]):
                    if stop.is_set():
                        break
                    pending=job["cases"][len(job["groups"][i]):]
                    if not pending:
                        continue
                    job["phase"] = "推理 · "+label
                    persist()
                    def solve(case):
                        if not stop.is_set():
                            if job["kind"]=="workflow":
                                return workflow.solve(case,label,job["prices"][i],job["prompts"][i],job.get("max_steps",10))
                            if job["kind"]!="sql":
                                ctx=dict(job["context"])
                                if job.get("retrievers"):
                                    ctx["retriever"]=job["retrievers"][i]
                                return universal.solve(ctx,case,label,job["prices"][i],job["prompts"][i])
                            return bench.run([case], label, i, job["prices"][i], uri, job["prompts"][i])[0]
                    # Finish cold loading before LM Studio gets simultaneous requests.
                    def results():
                        yield solve(pending[0])
                        yield from pool.map(solve,pending[1:])
                    for result in results():
                        if result is None:
                            continue
                        if job["judge"]:
                            result["judge"] = dict(supported=None, reason="待评判" if result["status"]=="answered" else "未作答")
                        job["groups"][i].append(result)
                        job["done"] += 1
                        persist((i,len(job["groups"][i])-1))
        if job["judge"] and not stop.is_set():
            job["phase"] = "裁判 · "+job["judge"]
            persist()
            for i,group in enumerate(job["groups"]):
                for n,(case,r) in enumerate(zip(job["cases"],group)):
                    if stop.is_set() or r["status"]!="answered" or r.get("graded"):
                        continue
                    if job["kind"]!="rubric" and not r.get("evidence"):
                        r["judge"]=dict(supported=None,reason="无可核对的外部证据")
                        r["graded"]=True
                        persist((i,n))
                        continue
                    try:
                        if job.get("panel"):
                            if not universal.panel([job["judge"],*job["panel"]],case,r,lambda:persist((i,n)),stop):
                                continue
                        elif job["kind"]=="rubric":
                            universal.grade(job["judge"],case,r)
                        else:
                            r["judge"] = bench.judge(job["judge"],case["question"],r)
                    except errors as e:
                        r["judge"] = dict(error=True,supported=None,reason=str(e))
                        if job["kind"]=="rubric":
                            r["reason"]="裁判异常"
                    job["judged"] = job.get("judged",0)+1
                    r["graded"]=True
                    persist((i,n))
        job["state"] = "stopped" if stop.is_set() else "done"
    except Exception as e:
        job.update(state="error",note=str(e))
    finally:
        job["ended"] = time.time()
        try:
            persist()
        finally:
            if not checkpoint:
                with lock:
                    active.clear()


def start(cfg):
    with lock:
        if active:
            raise ValueError("本机已有实验运行，请等待完成或先停止")
        job = create(cfg)
        refresh(job)
        save(STORE/"runs"/(job["id"]+".json"),job)
        event = threading.Event()
        active[job["id"]] = event
        info = summary(job)
        threading.Thread(target=execute,args=(job,event),daemon=True).start()
        return info


def console_data(data,health):
    return dict(jobs=data["jobs"],health=health,sets={key:dict(name=v["name"],kind=v.get("kind","sql"),
        n=len(v["cases"]),examples=[c["question"] for c in v["cases"][:3]]) for key,v in data["sets"].items()})


def inspect_job(j):
    ident=j["id"]
    groups=[]
    report=stats.report(j)
    for i,g in enumerate(j["groups"]):
        items=[dict(id=ident,variant=i,pos=n,key=c["id"],question=c["question"],ok=r["ok"],
                    reason=r.get("reason") or ("通过" if r["ok"] else "未通过"),ms=r["ms"],
                    model=j["labels"][i],top=r.get("retrieval",{}).get("top",[])[:2],
                    gold=c.get("sources",[]),steps=len(r["trace"])) for n,(c,r) in enumerate(zip(j["cases"],g))]
        ranking=stats.retrieval(j["cases"],g) if j.get("kind")=="rag" else None
        times=[r["retrieval"]["ms"] for r in g if "retrieval" in r]
        if j["set"]=="handbook" and ranking:
            for item,c,r in zip(items,j["cases"],g):
                item["passage"]=handbook.passage_recall(c,r,j["context"]["documents"])
            ranking["passage"]=bench.mean(x["passage"] for x in items)
        for item,c,r in zip(items,j["cases"],g):
            diagnostics.stages(j.get("kind","sql"),c,r,item,j.get("context",{}).get("fixtures"))
        groups.append(dict(items=items,ranking=ranking,search_ms=sum(times)/len(times) if times else None,
                           prompt=j["prompts"][i],diagnosis=diagnostics.summarize(items,j["repeats"],report is not None)))
    return dict(job=summary(j),groups=groups,stats=report)


def sample(j,variant,pos):
    if not 0<=variant<len(j["groups"]) or not 0<=pos<len(j["groups"][variant]):
        return None
    c,r=j["cases"][pos],j["groups"][variant][pos]
    return dict(case=c,result=r,model=j["labels"][variant],name=j["name"],
                replay=workflow.replay(c,r) if j.get("kind")=="workflow" else None)


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, status=200, mime="application/json"):
        if not isinstance(data,bytes):
            data = json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}",f"localhost:{PORT}"):
            return self.reply({},403)
        path=self.path.split("?",1)[0]
        dist=ROOT/"web"/"dist"
        if path=="/":
            home=dist/"index.html"
            return self.reply((home if home.is_file() else ROOT/"app.html").read_bytes(),mime="text/html")
        if re.fullmatch(r"/assets/[A-Za-z0-9_-]+[.](?:js|css|svg)",path):
            asset=dist/path[1:]
            if asset.is_file():
                mime={".js":"text/javascript",".css":"text/css",".svg":"image/svg+xml"}[asset.suffix]
                return self.reply(asset.read_bytes(),mime=mime)
        if path in ("/app.js","/app.css"):
            return self.reply((ROOT/path[1:]).read_bytes(),mime="text/javascript" if path.endswith(".js") else "text/css")
        if path=="/api/console":
            return self.reply(console_data(dict(jobs=jobs(),sets=datasets()),dict(worker=True,postgres=False,redis=False)))
        match=re.fullmatch(r"/api/(inspect|sample)/([a-f0-9]{32})(?:/([0-9]{1,4})/([0-9]{1,4}))?",path)
        if match:
            kind,ident,i,n=match.groups()
            file=STORE/"runs"/(ident+".json")
            if file.is_file() and (kind=="inspect")== (i is None):
                j=read(file)
                result=inspect_job(j) if i is None else sample(j,int(i),int(n))
                if result is not None:
                    return self.reply(result)
            return self.reply({},404)
        if self.path=="/api/index":
            return self.reply(dict(jobs=jobs(),sets=datasets()))
        if self.path=="/api/models":
            try:
                return self.reply(dict(models=models(),providers=providers.directory()))
            except errors:
                return self.reply(dict(models=[],error="无法读取本机 LM Studio 模型，请检查 1234 端口"))
        if re.fullmatch("/api/run/[a-f0-9]{32}",self.path):
            p=STORE/"runs"/(self.path.split("/")[-1]+".json")
            if p.is_file():
                return self.reply(p.read_bytes())
        return self.reply({},404)

    def do_POST(self):
        host = self.headers.get("Host")
        if host not in (f"127.0.0.1:{PORT}",f"localhost:{PORT}") or self.headers.get("Origin")!="http://"+host or self.headers.get("Content-Type")!="application/json":
            return self.reply({},403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0<size<=500000:
                raise ValueError("请求须小于 500 KB")
            data = json.loads(self.rfile.read(size))
            if self.path=="/api/start":
                return self.reply(start(data))
            if self.path=="/api/stop":
                with lock:
                    active[data["id"]].set()
                return self.reply(dict(ok=True))
            if self.path=="/api/import":
                validate_dataset(data)
                key=digest(data)[:20]
                with lock:
                    save(STORE/"sets"/(key+".json"),data)
                return self.reply(dict(id=key))
            return self.reply({},404)
        except (OSError,HTTPException):
            return self.reply(dict(error="服务连接或文件读写失败，请检查本机模型服务与工作目录"),503)
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError) as e:
            return self.reply(dict(error="请检查参数与数据格式 · "+str(e)[:180]),400)


if __name__=="__main__":
    if "--open" in sys.argv:
        import webbrowser
        url = f"http://127.0.0.1:{PORT}"
        try:
            with closing(HTTPConnection("127.0.0.1",PORT,timeout=3)) as conn:
                conn.request("GET","/api/index")
                if "jobs" in json.loads(conn.getresponse().read()):
                    webbrowser.open(url)
                    sys.exit(0)
        except ConnectionRefusedError:
            pass
    with ThreadingHTTPServer(("127.0.0.1",PORT),Handler) as http:
        setup()
        print(f"Agent Bench http://127.0.0.1:{PORT}",flush=True)
        if "--open" in sys.argv:
            webbrowser.open(url)
        http.serve_forever()
