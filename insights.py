"""Chinese metric queries over frozen, completed cohorts. No generated SQL."""
from collections import Counter, defaultdict
import re

METRICS=["任务成功率","工具准确率","召回率 @2","回答有据率","P95 延迟","单任务成本","故障恢复率"]
RULES=["通过全部任务判定的执行数 / 执行数","正确调用次数 / 有判定的调用次数","每题前两条来源覆盖标注来源的比例，按题平均","裁判支持或规则判为有据的回答占比，排除不可判定项","端到端耗时升序取第 ⌈0.95 × n⌉ 项，含冷启动","全部任务均有计价时取平均，仅模型调用，不含本机算力","出现工具错误后仍通过的任务 / 出现工具错误的任务"]
ALIASES={"handbook":"站点|手册|长文","fulfill":"mcp|履约|补偿","tools":"工具调用|调工具|工具题|工具 agent|路由","rag":"rag|检索问答|知识助手|多跳","gsm128":"gsm","intent":"意图","extract":"抽取|结构化","memory":"多轮|记忆","math":"数量推理|运营分析","code":"代码|python","writing":"写作|摘要|开放任务","core":"基础","advanced":"进阶"}
TERMS=["成功率|通过率|表现|胜率","工具.*准确|tool accuracy","召回|recall|找全出处","有据|依据|忠实|ground","延迟|耗时|速度|快|慢|p95","成本|费用|花费|便宜|贵|cost","恢复|重试|补救"]
QWEN=["qwen2.5-7b-instruct","qwen3-8b"]


def plan(data,sets):
    text=data["question"].strip().lower()
    if not 0<len(text)<=250:
        raise ValueError("请输入 1–250 字的问题")
    scope=data.get("scope","")
    model=data.get("model","")
    previous=data.get("metric",0)
    if type(previous)!=int or not 0<=previous<len(METRICS):
        raise ValueError("指标无效")
    old_scope=scope
    match=next((k for k in sets if re.search(ALIASES.get(k,re.escape(sets[k]["name"].lower())),text)),None)
    if match:
        scope=match
    elif re.search("各题集|所有题|全部题|所有数据|全平台",text):
        scope=""
    elif "sql" in text:
        scope="sql"
    if scope and scope not in sets and scope!="sql":
        raise ValueError("未知题集")
    if re.search("deepseek|gpt|claude|gemini|llama|豆包|文心|kimi|mistral|智谱",text):
        raise ValueError("该模型暂不支持快捷问数，请在专业版选择对应实验")
    if "qwen" in text or "通义" in text or "千问" in text:
        a=bool(re.search("2[.]5|7b",text))
        b=bool(re.search("qwen ?3|8b",text))
        model=QWEN[0] if a and not b else QWEN[1] if b and not a else "qwen"
    elif "全部模型" in text or "所有模型" in text:
        model=""
    metric=next((i for i,p in enumerate(TERMS) if re.search(p,text)),None)
    failures=bool(re.search("失败|没过|没答对|未通过|错误|原因|错题|归因|为什么",text))
    if re.search(r"昨天|今天|上周|本周|最近.{0,4}天|上个月|趋势|中位数|p99|p50|平均延迟|平均耗时|(?:recall|召回率?)\s*@\s*(?!2\b)\d",text):
        raise ValueError("当前按题集取最新可比实验，仅支持 P95 和 Recall@2，暂不支持时间过滤或趋势")
    if data.get("semantic") is True:
        from intent import interpret
        parsed=interpret(data,sets,METRICS)
        if metric is not None:
            parsed["metric"]=metric
        if match or scope!=old_scope:
            parsed["scope"]=scope
        if failures:
            parsed["failures"]=True
            if not match and old_scope==scope:
                parsed["scope"]=scope
        if model!=data.get("model","") or re.search("qwen|千问|通义",text):
            parsed["model"]=model
        return parsed
    if not (metric is not None or failures or match or re.search("只看|对比|比较|换成|全部|各题集|qwen",text)):
        raise ValueError("请询问评测指标或失败原因，例如「各题集成功率」")
    return dict(metric=previous if metric is None else metric,scope=scope,model=model,failures=failures)


def eligible(j):
    return j["state"]=="done" and j["done"]==j["total"] and not any(j.get(k) for k in ("failed","validation","scripted"))


def select(jobs,sets,p):
    buckets=defaultdict(lambda:defaultdict(dict))
    for j in sorted(jobs,key=lambda j:j["created"],reverse=True):
        key=j["set"]
        if not eligible(j) or key not in sets or j["total"]!=len(sets[key]["cases"])*j["repeats"]*len(j["labels"]):
            continue
        if p["scope"] and key!=p["scope"] and not (p["scope"]=="sql" and j.get("kind","sql")=="sql"):
            continue
        for i,label in enumerate(j["labels"]):
            if p["model"]=="qwen" and label not in QWEN or p["model"] not in ("","qwen",label):
                continue
            method=j.get("retrievers",[j.get("retriever","overlap")]*len(j["labels"]))[i]
            cohort=(j["cohort"],method,j.get("max_steps",10))
            buckets[key][cohort].setdefault(label,(j,i,method))
    for cohorts in buckets.values():
        best=max(cohorts.values(),key=len)
        if p["model"]=="qwen" and len(best)<2:
            continue
        yield from sorted(best.values(),key=lambda x:x[0]["labels"][x[1]])


def answer(data,index,load):
    p=plan(data,index["sets"])
    m=p["metric"]
    rows=[]
    failures=[]
    cache={}
    for j,i,method in select(index["jobs"],index["sets"],p):
        n=j["total"]//len(j["labels"])
        row=dict(id=j["id"],name=j["name"],set=j["set"],title=j["title"],variant=i,model=j["labels"][i],
                 value=j["metrics"][i][m],passed=round(n*j["metrics"][i][0]),n=n,method=method if j.get("kind","sql")=="rag" else "")
        if row["value"] is None and not p["failures"]:
            continue
        rows.append(row)
        if p["failures"]:
            if j["id"] not in cache:
                cache[j["id"]]=load(j["id"])
            job=cache[j["id"]]
            for pos,(case,r) in enumerate(zip(job["cases"],job["groups"][i])):
                if not r["ok"]:
                    failures.append(dict(id=j["id"],variant=i,pos=pos,model=row["model"],question=case["question"],
                                         key=case["id"],reason=r.get("reason") or "未通过"))
    if p["model"]=="qwen" and not p["failures"]:
        coverage=Counter(r["set"] for r in rows)
        rows=[r for r in rows if coverage[r["set"]]==2]
    counts=Counter(f["reason"] for f in failures)
    if not rows:
        summary="没有满足条件的完整实验或指标缺少有效分母。"+("两款 Qwen 必须在相同条件下都有记录。" if p["model"]=="qwen" else "")
    elif p["failures"]:
        summary=f"共 {sum(r['n'] for r in rows)} 次执行，{len(failures)} 次未通过。"
        if counts:
            reason,num=counts.most_common(1)[0]
            summary+=f"最常见的判定是「{reason}」，共 {num} 次。"
    else:
        groups=defaultdict(list)
        for row in rows:
            groups[row["set"]].append(row)
        summary=f"找到 {len(groups)} 个题集的{METRICS[m]}记录。"
        pairs=[v for v in groups.values() if len(v)==2]
        if pairs and m not in (4,5):
            a,b=max(pairs,key=lambda v:abs(v[0]["value"]-v[1]["value"]))
            high,low=sorted((a,b),key=lambda r:-r["value"])
            diff=100*(high["value"]-low["value"])
            ties=[u["title"] for u,v in pairs if abs(abs(u["value"]-v["value"])*100-diff)<1e-6]
            prefix="差距最大的是"+"、".join(ties)+"。" if len(pairs)>1 and diff else ""
            summary+=prefix+(f"在{high['title']}，{high['model']} 高出 {diff:.1f} 个百分点。" if diff else "两组结果持平。")
        else:
            top=(min if m in (4,5) else max)(rows,key=lambda r:r["value"])
            unit=("%.0f ms"%top["value"] if m==4 else "$%.6f"%top["value"] if m==5 else "%.1f%%"%(100*top["value"]))
            summary+=f"{top['model']} 在{top['title']}上为 {unit}。"
    return dict(**p,semantic=data.get("semantic") is True,summary=summary,rows=rows,items=failures,counts=counts,title=METRICS[m],rule=RULES[m])
