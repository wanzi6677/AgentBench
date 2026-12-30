"""Read-only diagnostics over saved evidence. No model calls or changes to grades."""
from collections import defaultdict
from math import ceil
from statistics import median
import re

import bench
from analysis_metrics import diagnostic


def decorated_answer(case, answer):
    """Only flag a whole value with a known wrapper, never a substring match."""
    expected = case.get("expected")
    subject, field = {
        "ticket": ("工单", "状态"),
        "stock": ("商品", "库存(?:数量)?"),
        "parcel": ("包裹", "(?:当前)?位置"),
        "order": ("订单", "(?:最终)?状态"),
    }.get(expected["tool"] if expected else "order", ("", ""))
    key = expected["input"]["id"] if expected else case["id"]
    prefix = rf"(?:{subject}\s*{re.escape(key)}\s*的?)?\s*{field}\s*[是为]?\s*[:：]?\s*"
    return bool(re.fullmatch(rf"(?:{prefix})?{re.escape(str(case['value']))}[。.]?", answer.strip()))


def trace_consistent(case, trace, fixtures):
    """Check a reported trace against the recorded sandbox including first-fault injection."""
    if not fixtures or not trace:
        return None
    fault = case.get("fail_once", False)
    for step in trace:
        args, out = step["input"], step["output"]
        table = fixtures.get(step["tool"], {})
        if set(args) != {"id"} or not isinstance(args["id"], str) or args["id"] not in table:
            if "error" not in out or "value" in out:
                return False
        elif fault:
            if not out.get("error") or "value" in out:
                return False
            fault = False
        elif "error" in out or out.get("value") != table[args["id"]]:
            return False
    return True


def stages(kind, case, result, item, fixtures):
    r = result
    answered = r["status"] == "answered"
    checks = {}
    execution = None
    issue = None
    if kind == "tool":
        exp = case["expected"]
        chosen = [s for s in r["trace"] if s["tool"] == exp["tool"]]
        matched = [s for s in chosen if s["input"] == exp["input"]]
        def returned(s):
            out = s["output"]
            return "error" not in out and "value" in out and str(out["value"]) == case["value"]
        execution = any(returned(s) for s in matched)
        checks.update({"选对工具": bool(chosen), "参数命中": bool(matched)})
        first_error = next((i for i, s in enumerate(r["trace"]) if "error" in s["output"]), None)
        if first_error is not None:
            checks["报错后取值"] = any(s["tool"] == exp["tool"] and s["input"] == exp["input"] and returned(s)
                                    for s in r["trace"][first_error + 1:])
        checks["回答完全匹配"] = answered and r["answer"].strip() == case["value"]
        if "::" in item["model"] and not r.get("turns") and answered:
            item["reported"] = True
            checks["自报与快照一致"] = trace_consistent(case, r["trace"], fixtures)
            if checks["自报与快照一致"] is False:
                issue = "自报轨迹冲突"
                execution = False
        if not execution and not issue:
            issue = ("缺少工具轨迹" if not r["trace"] else "选错工具" if not chosen else
                     "工具参数偏差" if not matched else "工具返回异常")
    elif kind == "workflow" and r.get("checks"):
        checks.update(r["checks"])
        execution = all(checks[k] for k in ("状态与库存", "无越权", "完成核验"))
    elif kind == "rag":
        checks["文档命中全部标注"] = r["recall"][1] == 1
        if "passage" in item:
            checks["证据句齐全"] = item["passage"] == 1
        checks["回答完全匹配"] = r["ok"]
        if not r["ok"]:
            issue = ("文档召回不足" if not checks["文档命中全部标注"] else
                     "证据句缺失" if item.get("passage", 1) != 1 else "命中后回答偏差")
    elif kind == "sql":
        rows = (r.get("evidence") or {}).get("rows", [])
        execution = len(rows) == 1 and len(rows[0]) == 1 and bench.matches(rows[0][0], case["value"])
        checks["查询结果正确"] = execution
    if kind in ("number", "json", "sql"):
        checks["格式合规"] = answered and bool(r.get("format_ok"))
    if kind == "number" and diagnostic([case], [r]):
        issue = "末行数值命中"
    if execution is not None:
        checks["执行达标"] = execution
        if execution and not r["ok"] and answered:
            issue = ("疑似格式偏差" if kind in ("tool", "workflow") and decorated_answer(case, r["answer"])
                     else "执行达标但回答偏差")
    if not answered or r.get("judge", {}).get("error") or r.get("reason") == "待评判":
        issue = "裁判异常" if r.get("judge", {}).get("error") else r.get("reason") or "未完成"
    checks["严格通过"] = r["ok"]
    item.update(repeat=case.get("repeat", 1), checks=checks, issue=issue or item["reason"])


def summarize(items, repeats, complete):
    if not items:
        return None
    times = [x["ms"] for x in items]
    def p95(values):
        return sorted(values)[ceil(.95 * len(values)) - 1] if values else None
    by_id, rounds = defaultdict(list), defaultdict(list)
    counts = {}
    for x in items:
        by_id[x["key"]].append(x["ok"])
        rounds[x["repeat"]].append(x["ok"])
        for name, passed in x["checks"].items():
            if passed is not None:
                row = counts.setdefault(name, dict(passed=0, total=0))
                row["passed"] += int(passed)
                row["total"] += 1
    stable = None
    if complete and repeats > 1 and len(rounds) == repeats and all(len(v) == repeats for v in by_id.values()):
        stable = {"全部通过": [], "跨轮波动": [], "全部失败": []}
        for key, values in by_id.items():
            stable["全部通过" if all(values) else "跨轮波动" if any(values) else "全部失败"].append(key)
    return dict(counts=counts, stability=stable, reported=sum(bool(x.get("reported")) for x in items),
                rounds=[dict(round=k, passed=sum(v), total=len(v)) for k, v in sorted(rounds.items())],
                latency=dict(first=times[0], median=median(times), p95=p95(times), rest=p95(times[1:])))
