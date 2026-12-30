"""Loopback-only FastAPI front end. The GPU worker runs in a separate process."""
from contextlib import asynccontextmanager
import re
from fastapi.staticfiles import StaticFiles
import insights

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StrictBool

import analysis_metrics as stats
import queue_db as q
import server as s


@asynccontextmanager
async def lifespan(app):
    with q.connect() as db:
        q.setup(db)
    for folder in ("runs","sets"):
        (s.STORE/folder).mkdir(exist_ok=True,parents=True)
    yield


app=FastAPI(title="Agent Bench",version="4.3",lifespan=lifespan,docs_url=None,redoc_url=None)


@app.middleware("http")
async def local(request:Request,call_next):
    host=request.headers.get("host","")
    if host not in {"127.0.0.1:8786","localhost:8786","127.0.0.1:8787","localhost:8787"}:
        return JSONResponse({"error":"本地服务"},403)
    if request.method!="GET":
        if request.headers.get("origin")!="http://"+host or request.headers.get("content-type")!="application/json":
            return JSONResponse({"error":"请求来源不匹配"},403)
        size=request.headers.get("content-length","")
        if not size.isdecimal() or len(size)>7 or not 0<int(size)<=500000:
            return JSONResponse({"error":"请求体超出限制"},413)
    try:
        res=await call_next(request)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError) as exc:
        return JSONResponse({"error":"请检查配置 · "+str(exc)[:150]},400)
    except q.psycopg.Error:
        return JSONResponse({"error":"数据库不可用，未确认写入状态"},503)
    res.headers.update({"Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
        "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"})
    return res


DIST=s.ROOT/"web"/"dist"
app.mount("/assets",StaticFiles(directory=DIST/"assets",check_dir=False),name="assets")


@app.get("/")
def home():
    return FileResponse(DIST/"index.html") if (DIST/"index.html").exists() else classic()


@app.get("/classic")
def classic():
    return FileResponse(s.ROOT/"app.html")


@app.get("/app.css")
def css():
    return FileResponse(s.ROOT/"app.css",media_type="text/css")


@app.get("/app.js")
def js():
    return FileResponse(s.ROOT/"app.js",media_type="text/javascript")


@app.get("/api/models")
def models():
    return dict(models=s.models(),providers=s.providers.directory())


@app.get("/api/health")
def health():
    with q.connect() as db:
        busy=not db.execute("SELECT pg_try_advisory_lock(878601)").fetchone()[0]
    try:
        redis_ok=q.signals().ping()
    except q.redis.RedisError:
        redis_ok=False
    return dict(service="Agent Bench",worker=busy,postgres=True,redis=redis_ok)


@app.get("/api/index")
def index():
    with q.connect() as db:
        items=q.list_jobs(db)
    known={j["id"] for j in items}
    items.extend(j for j in s.jobs() if j["id"] not in known)
    return dict(jobs=sorted(items,key=lambda j:j["created"],reverse=True),sets=s.datasets(),engine="postgres")


def get(db,ident):
    if not re.fullmatch("[a-f0-9]{32}",ident):
        raise HTTPException(404)
    job=q.load(db,ident)
    if not job:
        path=s.STORE/"runs"/(ident+".json")
        if not path.is_file():
            raise HTTPException(404)
        job=s.read(path)
    return job


@app.get("/api/run/{ident}")
def run(ident:str):
    with q.connect() as db:
        job=get(db,ident)
        job["ratings"]=[dict(variant=i,pos=n,verdict=v,note=note) for i,n,v,note in
                        db.execute("SELECT variant,pos,verdict,note FROM ratings WHERE job=%s",(ident,))]
    job["stats"]=stats.report(job)
    job["human"]=stats.agreement([(r["verdict"],job["groups"][r["variant"]][r["pos"]]["ok"]) for r in job["ratings"]])
    return job


@app.post("/api/start")
def start(data:dict,request:Request):
    ticket=request.headers.get("Idempotency-Key")
    if ticket and not re.fullmatch("[a-zA-Z0-9_-]{1,80}",ticket):
        raise ValueError("无效的提交编号")
    with q.connect() as db:
        return q.submit(db,data,ticket or None)


class Ref(BaseModel):
    id:str=Field(pattern="^[a-f0-9]{32}$")


@app.post("/api/stop")
def stop(data:Ref):
    with q.connect() as db:
        return q.control(db,data.id)


@app.post("/api/resume")
def resume(data:Ref):
    with q.connect() as db:
        return q.control(db,data.id,True)


class Rating(Ref):
    variant:int=Field(ge=0)
    pos:int=Field(ge=0)
    verdict:StrictBool
    note:str=Field(default="",max_length=500)


@app.post("/api/rate")
def rate(data:Rating):
    with q.connect() as db:
        job=get(db,data.id)
        if job["state"]!="done" or data.variant>=len(job["groups"]) or data.pos>=len(job["groups"][data.variant]):
            raise ValueError("只能复核已完成的样本")
        db.execute("""INSERT INTO ratings VALUES(%s,%s,%s,%s,%s)
                       ON CONFLICT(job,variant,pos) DO UPDATE SET verdict=EXCLUDED.verdict,note=EXCLUDED.note""",
                   (data.id,data.variant,data.pos,data.verdict,data.note))
    return {"ok":True}


@app.post("/api/import")
def upload(data:dict):
    s.validate_dataset(data)
    key=s.digest(data)[:20]
    with s.lock:
        s.save(s.STORE/"sets"/(key+".json"),data)
    return dict(id=key)



@app.get("/api/console")
def console():
    data=index()
    return s.console_data(data,health())


@app.post("/api/ask")
def ask(data:dict):
    data_index=index()
    if data.get("semantic") and any(j["state"] in ("running","queued","stopping") for j in data_index["jobs"]):
        raise ValueError("评测正在使用本机模型，请暂时关闭语义理解")
    def load(ident):
        with q.connect() as db:
            return get(db,ident)
    return insights.answer(data,data_index,load)


@app.get("/api/inspect/{ident}")
def inspect_job(ident:str):
    with q.connect() as db:
        j=get(db,ident)
    return s.inspect_job(j)


@app.get("/api/sample/{ident}/{variant}/{pos}")
def sample(ident:str,variant:int,pos:int):
    with q.connect() as db:
        j=get(db,ident)
    result=s.sample(j,variant,pos)
    if result is None:
        raise HTTPException(404)
    return result
