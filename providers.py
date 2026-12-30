"""Trusted endpoint registry. Only model identifiers cross the browser boundary."""
import json
import os
import re
from contextlib import closing
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

CONFIG = Path(__file__).with_name("connections.local.json")
CLOUD = {
    "OpenAI": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "DeepSeek": ("https://api.deepseek.com", "DEEPSEEK_API_KEY"),
    "Gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "Claude": ("https://api.anthropic.com/v1", "ANTHROPIC_API_KEY"),
    "百炼": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "DASHSCOPE_API_KEY"),
}
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@-]{0,149}")


def connections():
    routes = {name:dict(url=base+"/chat/completions",env=env,kind="chat") for name,(base,env) in CLOUD.items()}
    if CONFIG.exists():
        for item in json.loads(CONFIG.read_text("utf-8-sig")):
            name,kind,url = item["name"],item["kind"],item["url"]
            addr = urlsplit(url)
            if (not re.fullmatch(r"[\w.-]{1,40}",name) or name in routes or kind not in ("chat","agent")
                    or not addr.hostname or addr.username is not None or addr.query or addr.fragment
                    or not (addr.scheme=="https" or addr.scheme=="http" and addr.hostname in ("localhost","127.0.0.1","::1"))):
                raise ValueError("接入配置无效，请检查名称、协议与地址")
            if item.get("env") and not re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}",item["env"]):
                raise ValueError("凭据须使用环境变量名")
            routes[name] = dict(kind=kind,url=url,env=item.get("env"))
    return routes


def directory():
    return [dict(name=n,kind=c["kind"],env=c["env"],ready=not c["env"] or bool(os.getenv(c["env"])),
                 host=urlsplit(c["url"]).netloc) for n,c in connections().items()]


def resolve(label):
    name, sep, model = label.partition("::")
    if not sep:
        return None
    route = connections().get(name)
    if not route or not MODEL.fullmatch(model) or "::" in model:
        raise ValueError("未知服务或模型标识无效")
    if route["env"] and not os.getenv(route["env"]):
        raise ValueError("服务端未配置 "+route["env"])
    return dict(route,model=model,name=name)


def post(route,body,timeout):
    addr=urlsplit(route["url"])
    headers={"Content-Type":"application/json"}
    key=os.getenv(route["env"]) if route["env"] else None
    if route["env"] and not key:
        raise ValueError("缺少服务凭据")
    if key:
        headers["Authorization"]="Bearer "+key
    client=HTTPSConnection if addr.scheme=="https" else HTTPConnection
    with closing(client(addr.hostname,addr.port,timeout=timeout)) as conn:
        conn.request("POST",addr.path or "/",json.dumps(body,allow_nan=False),headers)
        response=conn.getresponse()
        if not 200<=response.status<300:
            raise ValueError(f"{route['name']} HTTP {response.status}")
        raw=response.read(1_000_001)
        if len(raw)>1_000_000 or key and key.encode() in raw:
            raise ValueError("响应过长或包含凭据，已拒绝记录")
        data=json.loads(raw)
        json.dumps(data,allow_nan=False)
        if not isinstance(data,dict):
            raise ValueError("接口须返回 JSON 对象")
        return data


def usage(data):
    if data is None:
        return None
    a,b=data["prompt_tokens"],data["completion_tokens"]
    if any(type(n)!=int or not 0<=n<=10**10 for n in (a,b)):
        raise ValueError("token 用量无效")
    return dict(prompt_tokens=a,completion_tokens=b,total_tokens=a+b)


def complete(route,messages,timeout,options):
    if route["kind"]!="chat":
        raise ValueError("外部 Agent 不能作为模型裁判")
    body=dict(model=route["model"],messages=messages,**options)
    if route["name"]=="OpenAI":
        body["max_completion_tokens"]=2048
    else:
        body["max_tokens"]=2048
    data=post(route,body,timeout)
    msg=data["choices"][0]["message"]
    if msg["role"]!="assistant":
        raise ValueError("无效的模型消息")
    return {k:msg[k] for k in ("role","content","tool_calls") if k in msg},usage(data.get("usage"))
