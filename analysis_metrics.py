"""Report task-level uncertainty without treating repeated trials as independent."""
from collections import defaultdict
from math import comb, sqrt, isclose, log2
import re
from random import Random


def wilson(k,n):
    z=1.959963984540054
    center=(k+z*z/2)/(n+z*z)
    spread=z*sqrt(k*(n-k)/n+z*z/4)/(n+z*z)
    return [max(0,center-spread),min(1,center+spread)]


def bootstrap(values):
    rng=Random(8786)
    n=len(values)
    if n<2 or min(values)==max(values):
        return None
    points=sorted(sum(rng.choices(values,k=n))/n for _ in range(2000))
    return [points[49],points[1949]]


def agreement(pairs):
    if not pairs:
        return dict(n=0,rate=None,kappa=None)
    n=len(pairs)
    rate=sum(a==b for a,b in pairs)/n
    p=sum(a for a,b in pairs)/n
    q=sum(b for a,b in pairs)/n
    expected=p*q+(1-p)*(1-q)
    return dict(n=n,rate=rate,kappa=(rate-expected)/(1-expected) if expected<1 else None)


def diagnostic(cases,group):
    extra=[]
    for i,(c,r) in enumerate(zip(cases,group)):
        if r["status"]!="answered" or r["ok"]:
            continue
        lines=r["answer"].strip().splitlines()
        if not lines:
            continue
        line=lines[-1].strip()
        if line.startswith("**") and line.endswith("**"):
            line=line[2:-2].strip()
        if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?",line):
            if isclose(float(line),c["value"],rel_tol=0,abs_tol=c.get("tolerance",1e-6)):
                extra.append(i)
    return extra


def retrieval(cases,group):
    rows=[]
    for c,r in zip(cases,group):
        gold=set(c.get("sources",[]))
        if c.get("source"):
            gold.add(c["source"])
        if not gold:
            continue
        ranked=list(dict.fromkeys(s["source"] for s in r["sources"][:2]))
        positions=[i for i,key in enumerate(ranked,1) if key in gold]
        ideal=sum(1/log2(i+1) for i in range(1,min(2,len(gold))+1))
        rows.append((len(positions)/2,1/min(positions) if positions else 0,
                     sum(1/log2(i+1) for i in positions)/ideal))
    if rows:
        p,m,d=[sum(col)/len(rows) for col in zip(*rows)]
        return dict(n=len(rows),precision=p,mrr=m,ndcg=d)


def report(job):
    if job["state"]!="done" or job["failed"] or not job["cases"] or any(len(g)!=len(job["cases"]) for g in job["groups"]):
        return None
    single=job["repeats"]==1
    scores=[]
    pairs=[]
    per_question=[]
    keys=list(dict.fromkeys(c["id"] for c in job["cases"]))
    for group in job["groups"]:
        by_id=defaultdict(list)
        for c,r in zip(job["cases"],group):
            by_id[c["id"]].append(int(r["ok"]))
        values=[sum(v)/len(v) for v in by_id.values()]
        per_question.append(values)
        scores.append(dict(questions=len(values),changed=sum(min(v)!=max(v) for v in by_id.values()),
                           interval=wilson(sum(values),len(values)) if single else bootstrap(values)))
        if job.get("kind")=="number":
            scores[-1]["extra"]=diagnostic(job["cases"],group)
        if job.get("kind") in ("sql","rag"):
            scores[-1]["retrieval"]=retrieval(job["cases"],group)
        if job.get("panel"):
            scores[-1]["disputes"]=sum(bool(r["judge"].get("disputed")) for r in group)
    comparisons=[]
    for i,a in enumerate(per_question):
        for j in range(i+1,len(per_question)):
            b=per_question[j]
            diffs=[y-x for x,y in zip(a,b)]
            wins=sum(d>0 for d in diffs)
            losses=sum(d<0 for d in diffs)
            m=wins+losses
            # Single trials give exact McNemar. For repeats, sign-test the per-question difference.
            p=min(1,2*sum(comb(m,k) for k in range(min(wins,losses)+1))/(2**m))
            ci=bootstrap(diffs)
            improved=[k for k,d in zip(keys,diffs) if d>0]
            regressed=[k for k,d in zip(keys,diffs) if d<0]
            forward=dict(base=i,pick=j,wins=wins,losses=losses,ties=len(a)-m,delta=sum(diffs)/len(a),
                         improved=improved,regressed=regressed,interval=ci,p=p if single else None,p_sign=None if single else p)
            reverse=dict(forward,base=j,pick=i,wins=losses,losses=wins,delta=-forward["delta"],
                         improved=regressed,regressed=improved,
                         interval=[-ci[1],-ci[0]] if ci else None)
            comparisons.append((p,forward,reverse))
    # Holm step-down counts each unordered comparison once.
    adjusted=0
    for rank,(p,forward,reverse) in enumerate(sorted(comparisons,key=lambda x:x[0])):
        adjusted=max(adjusted,min(1,(len(comparisons)-rank)*p))
        forward["p_holm"]=reverse["p_holm"]=adjusted
        pairs.extend((forward,reverse))
    pairs.sort(key=lambda x:(x["base"],x["pick"]))
    return dict(single=single,scores=scores,pairs=pairs)
