"""Synthetic versioned field manual. Keep evidence IDs stable across trials."""
from itertools import combinations


def dataset():
    docs={}
    cases=[]
    sites=[("松林","移交",37,9),("松原","退回",54,11),("云桥","复核",28,7),("云岭","暂存",61,18)]
    def add(tag,question,value,ids):
        cases.append(dict(id=f"HB{len(cases)+1:02}",question=question,tag=tag,value=str(value),
                          sources=ids,extractive=len(ids)==1))
    for i,(site,action,days,hours) in enumerate(sites,1):
        for version in (2024,2026):
            old=version==2024
            code=f"S{i}-{version}"
            docs[code]=f"""{site}站点 / 交接手册 / {version} 年版。仅对本年度签发的普通工单有效，跨年度补单沿用原工单版本。
本手册适用于白班和夜班的纸质凭证、调拨回单及异常登记。快件业务交由专线办理，不进入普通交接台账。交班员先清点托盘，再逐件核对回单。批次标签以打印序号为准，手写标识仅用于临时区分。
受理窗口设两个岗位，初审与终审不得由同一人承担。交接班前，由值班主管清点当日作废凭证，核对包裹外观。出现折角或封条松动时，须由两人共同拍照并登记。若扫描设备断网，改填纸质清单，恢复连接后按原顺序录入。
异常登记完成后，系统生成回执并发送到业务邮箱。资料归档由档案组负责。调阅时需注明用途和经办人，原则上只提供副本。归还原件时逐份核对编号和页数，遗失时立即通知主管。
{site}站点 {version} 年版参数表。普通工单的纸质凭证留存期为 {days-3*i if old else days} 天。异常件首次响应时限为 {hours+4 if old else hours} 小时。交接台账缺少签章时，处理口令为「{"挂起" if old else action}」。"""
        key=f"S{i}-2026"
        add("尾段定位",f"{site}站点 2026 年版，普通工单的纸质凭证留存期为几天？",days,[key])
        add("同义改写",f"按 2026 手册，{site}收到异常件后最晚几小时要第一次答复？",hours,[key])
        add("近名干扰",f"2026 年{site}交接台账缺少签章时，要求使用哪个处理口令？",action,[key])
        add("版本差异",f"{site}普通工单的纸质凭证留存期，2026 相比 2024 增加几天？",3*i,[key,f"S{i}-2024"])
    for (i,a),(j,b) in combinations(enumerate(sites,1),2):
        add("跨站比较",f"2026 年版，{a[0]}和{b[0]}普通工单的纸质凭证留存期相差几天？",abs(a[2]-b[2]),[f"S{i}-2026",f"S{j}-2026"])
    return dict(name="站点手册 · 长文与版本辨析",kind="rag",documents=docs,cases=cases,
                instruction="根据资料回答，数值只答阿拉伯数字，口令只答原文中的两个字。若证据不足只答资料不足。")



def passage_recall(case,result,documents):
    """Parameter sentences are the independent passage annotations for this suite."""
    expected=case.get("sources",[])
    if not expected or not case["id"].startswith("HB"):
        return None
    field={"同义改写":"异常件首次响应时限为","近名干扰":"交接台账缺少签章时"}.get(case["tag"],"普通工单的纸质凭证留存期为")
    hits=0
    for key in expected:
        doc=documents.get(key,"")
        spans=[s for s in doc.split("。") if field in s]
        if len(spans)!=1:
            return None
        hits+=any(s["source"]==key and spans[0] in s["definition"] for s in result["sources"][:2])
    return hits/len(expected)
