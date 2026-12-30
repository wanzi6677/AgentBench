"""Start the optional local queue stack. Only launches processes absent at startup."""
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
import json
import subprocess
import sys
import time
import webbrowser

import queue_db as q

ROOT=Path(__file__).resolve().parent
URL="http://127.0.0.1:8787"


def running():
    try:
        with closing(HTTPConnection("127.0.0.1",8787,timeout=5)) as conn:
            conn.request("GET","/api/health")
            return json.loads(conn.getresponse().read())["service"]=="Agent Bench"
    except ConnectionRefusedError:
        return False


def spawn(name,*args):
    with (ROOT/"workspace"/(name+".log")).open("ab") as log:
        proc=subprocess.Popen([sys.executable,"-X","utf8",*args],cwd=ROOT,stdout=log,stderr=log,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        print(name,proc.pid)


if __name__=="__main__":
    if subprocess.run(["docker","info"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
        subprocess.run(["docker","desktop","start","--timeout","90"],check=True)
    subprocess.run([sys.executable,"bootstrap.py"],check=True)
    with q.connect() as db:
        q.setup(db)
        needs_worker=db.execute("SELECT pg_try_advisory_lock(878601)").fetchone()[0]
    if needs_worker:
        spawn("worker","queue_db.py")
    if not running():
        spawn("api","-m","uvicorn","api:app","--host","127.0.0.1","--port","8787")
    for _ in range(30):
        if running():
            print(URL)
            webbrowser.open(URL)
            break
        time.sleep(1)
    else:
        sys.exit("API startup failed. Check workspace/api.log")
