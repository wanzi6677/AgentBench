"""PostgreSQL owns all queue state. Redis notifications are disposable."""
import time
import psycopg
from psycopg.types.json import Jsonb
import redis
import server as s


def secret():
    return (s.STORE/"stack.env").read_text("ascii").strip().split("=",1)[1]


def connect():
    return psycopg.connect(host="127.0.0.1",port=55486,user="bench",password=secret(),
                           dbname="bench",autocommit=True,connect_timeout=4)


def signals():
    return redis.Redis(host="127.0.0.1",port=56386,password=secret(),socket_timeout=3,socket_connect_timeout=1,
                       retry=redis.retry.Retry(redis.backoff.NoBackoff(),0))


def setup(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS experiments(
          id text PRIMARY KEY, ticket text UNIQUE, fingerprint text, enqueued double precision NOT NULL,
          state text NOT NULL, cancel boolean NOT NULL DEFAULT false, config jsonb NOT NULL, info jsonb NOT NULL);
        CREATE INDEX IF NOT EXISTS waiting ON experiments(enqueued) WHERE state='queued';
        CREATE TABLE IF NOT EXISTS results(
          job text REFERENCES experiments(id), variant integer, pos integer, data jsonb NOT NULL,
          PRIMARY KEY(job,variant,pos));
        CREATE TABLE IF NOT EXISTS ratings(
          job text, variant integer, pos integer, verdict boolean NOT NULL, note text NOT NULL,
          PRIMARY KEY(job,variant,pos));
    """)


def wake():
    try:
        signals().lpush("agentbench:signal","1")
    except redis.RedisError:
        pass


def submit(db,cfg,ticket):
    fp=s.digest(cfg)
    if ticket:
        found=db.execute("SELECT fingerprint,id FROM experiments WHERE ticket=%s",(ticket,)).fetchone()
        if found:
            if found[0]!=fp:
                raise ValueError("相同提交编号的配置不一致")
            return info(db,found[1])
    job=s.create(cfg)
    job.update(state="queued",phase="排队",engine="postgres")
    s.refresh(job)
    meta=s.summary(job)
    config={k:v for k,v in job.items() if k not in ("groups",*meta.keys())}
    saved=db.execute("""INSERT INTO experiments(id,ticket,fingerprint,enqueued,state,config,info)
                    VALUES(%s,%s,%s,%s,'queued',%s,%s) ON CONFLICT(ticket) DO NOTHING RETURNING id""",
                    (job["id"],ticket,fp,job["created"],Jsonb(config),Jsonb(meta))).fetchone()
    if not saved:
        return submit(db,cfg,ticket)
    wake()
    return meta


def info(db,job):
    row=db.execute("SELECT info,state FROM experiments WHERE id=%s",(job,)).fetchone()
    return dict(row[0],state=row[1]) if row else None


def list_jobs(db):
    return [dict(meta,state=state) for meta,state in db.execute("SELECT info,state FROM experiments ORDER BY enqueued DESC")]


def load(db,ident):
    with db.transaction():
        row=db.execute("SELECT config,info,state FROM experiments WHERE id=%s FOR SHARE",(ident,)).fetchone()
        if not row:
            return None
        job=dict(row[0],**row[1])
        job["state"]=row[2]
        job["groups"]=[[] for _ in job["labels"]]
        for i,n,item in db.execute("SELECT variant,pos,data FROM results WHERE job=%s ORDER BY variant,pos",(ident,)):
            if n!=len(job["groups"][i]):
                raise ValueError("检查点不连续")
            job["groups"][i].append(item)
        return job


def control(db,ident,resume=False):
    if resume:
        changed=db.execute("""UPDATE experiments SET state='queued',cancel=false,enqueued=%s
                           WHERE id=%s AND state IN ('stopped','error') RETURNING id""",(time.time(),ident)).fetchone()
        wake()
    else:
        changed=db.execute("""UPDATE experiments SET cancel=true,
            state=CASE WHEN state='queued' THEN 'stopped' ELSE 'stopping' END
            WHERE id=%s AND state IN ('queued','running','stopping') RETURNING id""",(ident,)).fetchone()
    if not changed:
        raise ValueError("实验不存在或状态已变化，请刷新")
    return info(db,ident)


def own_gpu(db):
    if not db.execute("SELECT pg_try_advisory_lock(878601)").fetchone()[0]:
        raise RuntimeError("已有工作进程持有本机 GPU 执行锁")
    db.execute("""UPDATE experiments SET state='stopped',info=info || '{"note":"工作进程中断，已保留检查点"}'::jsonb
                  WHERE state IN ('running','stopping')""")


def process(db):
    claimed=db.execute("""UPDATE experiments SET state='running' WHERE id=(
        SELECT id FROM experiments WHERE state='queued' ORDER BY enqueued LIMIT 1 FOR UPDATE SKIP LOCKED)
        RETURNING id""").fetchone()
    if not claimed:
        return False
    ident=claimed[0]
    job=load(db,ident)
    job.pop("ended",None)
    job.pop("note",None)

    class Stop:
        def is_set(self):
            return db.execute("SELECT cancel FROM experiments WHERE id=%s",(ident,)).fetchone()[0]

    def checkpoint(current,changed):
        with db.transaction():
            if changed is not None:
                i,n=changed
                db.execute("""INSERT INTO results VALUES(%s,%s,%s,%s)
                    ON CONFLICT(job,variant,pos) DO UPDATE SET data=EXCLUDED.data""",
                    (ident,i,n,Jsonb(current["groups"][i][n])))
            db.execute("""UPDATE experiments SET info=%s,
                state=CASE WHEN cancel AND %s='running' THEN 'stopping' ELSE %s END WHERE id=%s""",
                (Jsonb(s.summary(current)),current["state"],current["state"],ident))

    s.execute(job,Stop(),checkpoint)
    return True


def work():
    with connect() as db:
        setup(db)
        own_gpu(db)
        cache=signals()
        print("Agent Bench worker ready",flush=True)
        while True:
            if not process(db):
                try:
                    cache.blpop("agentbench:signal",timeout=2)
                except redis.RedisError:
                    time.sleep(2)


if __name__=="__main__":
    work()
