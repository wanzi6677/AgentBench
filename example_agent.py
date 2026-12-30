"""Reference HTTP Agent. Uses the supplied sandbox inventory, never a model or gold label."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def invoke(task):
    if task["kind"]!="tool":
        raise ValueError("This example implements the ticket, stock and parcel tools only")
    ids=re.findall(r"[A-Z]-\d+",task["question"])
    if len(ids)!=1:
        return dict(answer="无法识别编号")
    key=ids[0]
    trace=[]
    for word,name in [("工单","ticket"),("商品","stock"),("包裹","parcel")]:
        if word not in task["question"]:
            continue
        for attempt in range(2):
            if task.get("fail_once") and attempt==0:
                result={"error":"临时故障"}
            else:
                result={"value":task["fixtures"][name][key]}
            trace.append(dict(tool=name,input=dict(id=key),output=result))
            if "value" in result:
                return dict(answer=result["value"],trace=trace)
    return dict(answer="无法识别业务类型",trace=trace)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path!="/run" or self.headers.get("Content-Type")!="application/json":
            return self.send_error(404)
        try:
            n=int(self.headers["Content-Length"])
            if not 0<n<=500000:
                raise ValueError()
            response=json.dumps(invoke(json.loads(self.rfile.read(n)))).encode()
        except (KeyError,TypeError,ValueError,AttributeError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.end_headers()
        self.wfile.write(response)


if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",8791),Handler) as server:
        print("Example HTTP Agent on 127.0.0.1:8791",flush=True)
        server.serve_forever()
