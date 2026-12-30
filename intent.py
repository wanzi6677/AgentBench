"""Optional local semantic planner. The model cannot choose URLs, SQL or tools."""
import json
import bench

MODEL="qwen3-8b"


def interpret(data,sets,metrics):
    scopes=["keep","all","sql",*sets]
    models=["keep","all","qwen","qwen2.5-7b-instruct","qwen3-8b"]
    fields={"scope":{"type":"string","enum":scopes},"model":{"type":"string","enum":models},
            "measure":{"type":"string","enum":["keep",*metrics]},
            "action":{"type":"string","enum":["compare","failures","unsupported"]}}
    schema=dict(type="object",properties=fields,required=list(fields),additionalProperties=False)
    prompt="""把中文评测问题转为查询条件。只解析意图，不回答问题。未提及的范围、模型或指标用 keep。
所有题集用 all；qwen 表示两款对比。action 默认为 compare（统计、对比或排行），仅当需要具体错题或失败原因时为 failures。
快慢看 P95 延迟，实力或完成任务看任务成功率，故障后补救看故障恢复率。
不支持时间、分位数变更、多个筛选题集、任意外部模型、非评测问题或其他操作，这些情况 action=unsupported。
题集代号为 """+json.dumps({k:v["name"] for k,v in sets.items()},ensure_ascii=False)+"/no_think"
    try:
        msg,_=bench.chat(MODEL,[dict(role="system",content=prompt),dict(role="user",content=data["question"])],
            55,response_format=dict(type="json_schema",json_schema=dict(name="intent",schema=schema)))
        plan=json.loads(msg["content"].split("</think>")[-1])
        if not isinstance(plan,dict) or set(plan)!=set(fields) or any(
                plan[k] not in spec["enum"] if "enum" in spec else type(plan[k]) is not bool
                for k,spec in fields.items()):
            raise ValueError()
    except Exception as exc:
        raise ValueError("本机 Qwen3 未返回有效查询条件，请检查 LM Studio 或切换为快捷模式") from exc
    if plan["action"]=="unsupported":
        raise ValueError("未能对应到支持的评测指标，请明确指定题集或指标")
    def selected(key,default):
        value=plan[key]
        return data.get(key,default) if value=="keep" else "" if value=="all" else value
    return dict(scope=selected("scope",""),model=selected("model","qwen"),failures=plan["action"]=="failures",
                metric=data.get("metric",0) if plan["measure"]=="keep" else metrics.index(plan["measure"]))
