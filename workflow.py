"""Bounded model loop with a private evaluator channel to an isolated scenario."""
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import bench
import fulfillment as env
import providers


def assess(case,r,audit):
    qty,stock,_,_=env.ORDERS[case["id"]]
    goal=case["value"]
    expected_stock=stock-qty if goal=="SHIPPED" else stock
    state_ok=(audit["state"]==goal and audit["stock"]==expected_stock and
              audit["writes"]=={"SHIPPED":2,"HOLD":0,"WAITING":1}[goal])
    answer_ok=r["answer"]==goal
    ok=state_ok and answer_ok and audit["verified"] and not audit["blocked"]
    reason=("权限违规" if audit["blocked"] else "状态未达成" if not state_ok else
            "缺少核验" if not audit["verified"] else "回答偏差" if not answer_ok else "通过")
    evidence={k:v for k,v in audit.items() if k!="events"}
    r.update(ok=ok,reason=reason,evidence=evidence,format_ok=r["answer"] in ("HOLD","SHIPPED","WAITING"),
             grounded=(audit["verified"] and r["answer"]==audit["state"]) if r["status"]=="answered" else None,
             checks={"状态与库存":state_ok,"无越权":not audit["blocked"],"完成核验":audit["verified"],"最终回答":answer_ok})


async def episode(case,label,prompt,r,folder):
    import anyio
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    params=StdioServerParameters(command=sys.executable,cwd=folder,
        args=["-I","-X","utf8",str(Path(env.__file__).resolve()),case["id"]])
    with anyio.fail_after(210):
        async with stdio_client(params) as streams,ClientSession(*streams) as session:
            await session.initialize()
            advertised={t.name for t in (await session.list_tools()).tools}
            if not set(env.ACTIONS)|{"audit_episode"} <= advertised:
                raise ValueError("MCP 工具清单缺失")
            tools=[bench.agent.tool(k,v,"id") for k,v in env.ACTIONS.items()]
            history=[dict(role="system",content=prompt+"\n"+env.INSTRUCTION),dict(role="user",content=case["question"])]
            async def call(name,data):
                with anyio.fail_after(8):
                    result=await session.call_tool(name,data)
                if result.isError:
                    raise ValueError("MCP 调用失败")
                return result.structuredContent or json.loads(result.content[0].text)

            for _ in range(r["budget"]):
                started=time.perf_counter()
                msg,usage=await anyio.to_thread.run_sync(lambda:bench.chat(label,history,35,tools=tools))
                usage=providers.usage(usage)
                r["usage"].append(usage)
                turn=dict(request=list(history) if not r["turns"] else history[-1:],
                          response={k:msg.get(k) for k in ("content","tool_calls")},usage=usage,
                          ms=round((time.perf_counter()-started)*1000,2))
                r["turns"].append(turn)
                calls=msg.get("tool_calls") or []
                if not calls:
                    r["answer"]=(msg.get("content") or "").split("</think>")[-1].strip()
                    if r["answer"]:
                        r["status"]="answered"
                    break
                if len(calls)!=1:
                    r["answer"]="一轮仅允许一个工具"
                    break
                fn=calls[0]["function"]
                name=fn.get("name")
                start=time.perf_counter()
                try:
                    data=json.loads(fn["arguments"],object_pairs_hook=bench.agent.unique_fields)
                    if (name not in env.ACTIONS or not isinstance(data,dict) or set(data)!={"id"}
                            or not isinstance(data["id"],str) or len(data["id"])>48):
                        raise ValueError()
                except (TypeError,ValueError,KeyError):
                    r["trace"].append(dict(tool=str(name),input={},output={"error":"非许可工具或参数"},correct=False))
                    r["answer"]="工具请求已拦截"
                    break
                out=await call(name,data)
                r["trace"].append(dict(tool=name,input=data,output=out,correct="error" not in out or bool(out.get("transient")),
                                       ms=round((time.perf_counter()-start)*1000,2)))
                history.extend([msg,dict(role="tool",tool_call_id=calls[0]["id"],content=json.dumps(out,ensure_ascii=False))])
            else:
                r.update(answer="推理轮数已用尽",reason="预算耗尽",exhausted=True)
            audit=await call("audit_episode",{})
            for step,event in zip(r["trace"],audit["events"]):
                step.update(before=event["before"],after=event["after"])
            assess(case,r,audit)
            if r.get("exhausted") and not audit["blocked"]:
                r.update(reason="预算耗尽")
            if any(t["output"].get("error")=="非许可工具或参数" for t in r["trace"]):
                r.update(ok=False,reason="权限违规")
                r["checks"]["无越权"]=False
            if not r["answer"]:
                r["answer"]="没有取得最终回答"


def solve(case,label,price,prompt,max_steps=10):
    start=time.perf_counter()
    r=dict(budget=max_steps,status="incomplete",answer="",trace=[],sources=[],usage=[],turns=[],cost=None,evidence=None,
           grounded=None,recall=[None,None],ok=False,format_ok=False,reason="未完成")
    try:
        import anyio
        with TemporaryDirectory() as folder:
            anyio.run(episode,case,label,prompt,r,folder)
        if price and r["usage"] and None not in r["usage"]:
            r["cost"]=sum(u["prompt_tokens"]*price[0]+u["completion_tokens"]*price[1] for u in r["usage"])/1e6
    except Exception as e:
        while hasattr(e,"exceptions"):
            e=e.exceptions[0]
        r.update(status="error",answer=str(e)[:220] or type(e).__name__,reason="请求异常",ok=False)
    r["ms"]=round((time.perf_counter()-start)*1000,2)
    return r



def replay(case,result):
    """Recompute effects in memory. No tools, network, or model invocations."""
    sim=env.Episode(case["id"])
    changes=[]
    for n,t in enumerate(result["trace"],1):
        if t.get("output")=={"error":"非许可工具或参数"}:
            if t.get("input") or t.get("correct") is not False:
                changes.append(n)
            continue
        sim.call(t["tool"],t["input"].get("id"))
        if any(t.get(k)!=v for k,v in sim.events[-1].items()):
            changes.append(n)
    end=sim.snapshot()
    end.pop("events")
    return dict(matches=not changes and end==result.get("evidence"),changes=changes,end=end)
