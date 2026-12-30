"""Rebuild a deterministic subset of OpenAI GSM8K from the upstream test.jsonl."""
import hashlib
import json
from pathlib import Path

SHA="3730d312f6e3440559ace48831e51066acaca737f6eabec99bccb9e4b3c39d14"
URL="https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl"
raw=Path("workspace/gsm8k.jsonl").read_bytes()
if hashlib.sha256(raw).hexdigest()!=SHA:
    raise SystemExit("Test file version mismatch")
items=list(enumerate(map(json.loads,raw.splitlines()),1))
items.sort(key=lambda item:hashlib.sha256(("AgentBench/1/"+str(item[0])).encode()).digest())
cases=[]
for i,item in items[:128]:
    reasoning,answer=item["answer"].rsplit("####",1)
    n=reasoning.count("<<")
    cases.append(dict(id=f"G{i:04}",question=item["question"],value=int(answer.strip().replace(",","")),
                      tag="1–2 次计算" if n<=2 else "3–4 次计算" if n<=4 else "5 次及以上"))
ds=dict(kind="number",name="GSM8K · 公开测试子集",instruction="Solve the problem. Return only the final number without units, commas or explanation.",
        source_url=URL,source_sha256=SHA,cases=cases)
Path("benchmarks/gsm128.json").write_text(json.dumps(ds,ensure_ascii=False,indent=2),encoding="utf8")
