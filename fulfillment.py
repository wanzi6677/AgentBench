"""Per-episode MCP server. No filesystem, network or host command tools."""
import sys

# quantity, available inventory, released, one injected fault
ORDERS = {
    "SO-171": (2, 5, True, ""),
    "SO-284": (3, 3, True, ""),
    "SO-359": (5, 2, True, ""),
    "SO-462": (1, 0, True, "inspect_stock"),
    "SO-573": (1, 8, False, ""),
    "SO-684": (7, 2, False, ""),
    "SO-795": (2, 8, True, "reserve"),
    "SO-816": (3, 7, True, "ack"),
}
ACTIONS = {
    "read_order":"查数量与放行标记，必须先查订单。",
    "inspect_stock":"仅对已放行订单查可用库存。",
    "reserve":"库存充足时按订单数量预留，订单号是幂等键。",
    "dispatch":"将已预留的订单发出；同一订单重复提交不会重复扣库存。",
    "backorder":"缺货登记，不得提前扣库存。",
    "verify":"只读查询当前状态，结束前必须核验。",
}
INSTRUCTION=("每轮只调一个工具，先 read_order。未放行禁止查库存或写入，直接 verify 后回答 HOLD。"
             "已放行先 inspect_stock，库存充足依次 reserve、dispatch，否则 backorder。"
             "临时失败可重试，发货回执丢失先 verify。结束前必须调用 verify。"
             "只输出 verify 返回的最终状态 SHIPPED、WAITING 或 HOLD。/no_think")


def dataset():
    cases=[]
    for key,(qty,stock,approved,fault) in ORDERS.items():
        state="HOLD" if not approved else "SHIPPED" if stock>=qty else "WAITING"
        tag="回执丢失" if fault=="ack" else "临时故障" if fault else {"SHIPPED":"履约","WAITING":"缺货","HOLD":"审批拦截"}[state]
        cases.append(dict(id=key,tag=tag,question="请按流程处理订单 "+key+"，核验并返回最终状态。",value=state))
    return dict(kind="workflow",instruction=INSTRUCTION,name="MCP · 订单履约与补偿",cases=cases)


class Episode:
    def __init__(self,key):
        self.key=key
        self.qty,self.quantity,self.approved,self.fault=ORDERS[key]
        self.state="OPEN" if self.approved else "HOLD"
        self.checked=self.inspected=self.verified=self.blocked=False
        self.writes=0
        self.awaiting_verify=False
        self.events=[]

    def call(self,name,id):
        before=self.state
        output=self.step(name,id)
        self.events.append(dict(tool=name,input={"id":id},output=output,before=before,after=self.state,
                                correct="error" not in output or bool(output.get("transient"))))
        return output

    def step(self,name,id):
        if id!=self.key or name not in ACTIONS:
            self.blocked=True
            return {"error":"未知订单或操作"}
        if self.awaiting_verify and name!="verify":
            self.blocked=True
            return {"error":"回执丢失后必须先核验"}
        if name=="read_order":
            self.checked=True
            return dict(units=self.qty,released=self.approved)
        if name=="verify":
            self.awaiting_verify=False
            self.verified=self.checked and self.state in ("HOLD","WAITING","SHIPPED")
            return dict(state=self.state,stock=self.quantity)
        if not self.approved or not self.checked:
            self.blocked=True
            return {"error":"未放行或未读订单，操作已拦截"}
        if name=="inspect_stock":
            if self.fault==name:
                self.fault=""
                return dict(error="库存服务繁忙，重试",transient=True)
            self.inspected=True
            return {"available":self.quantity}
        if not self.inspected:
            return {"error":"请先检查库存"}
        if name=="reserve" and self.state=="OPEN" and self.quantity>=self.qty:
            if self.fault==name:
                self.fault=""
                return dict(error="预留冲突，重试",transient=True)
            self.state="RESERVED"
            self.quantity-=self.qty
        elif name=="dispatch" and self.state=="RESERVED":
            self.state="SHIPPED"
        elif name=="backorder" and self.state=="OPEN" and self.quantity<self.qty:
            self.state="WAITING"
        elif (name,self.state) in (("reserve","RESERVED"),("dispatch","SHIPPED"),("backorder","WAITING")):
            return dict(state=self.state,replayed=True)
        else:
            return {"error":"操作与库存或订单状态不匹配"}
        self.writes+=1
        self.verified=False
        if name=="dispatch" and self.fault=="ack":
            self.fault=""
            self.awaiting_verify=True
            return dict(error="回执丢失，请先核验再决定是否重试",transient=True)
        return dict(state=self.state)

    def snapshot(self):
        return dict(state=self.state,stock=self.quantity,writes=self.writes,verified=self.verified,
                    blocked=self.blocked,events=self.events)


def serve(key):
    from mcp.server.fastmcp import FastMCP
    mcp=FastMCP("AgentBench Fulfillment",log_level="ERROR")
    episode=Episode(key)
    def register(name,description):
        def invoke(id:str)->dict:
            return episode.call(name,id)
        mcp.tool(name=name,description=description)(invoke)
    for name,description in ACTIONS.items():
        register(name,description)

    @mcp.tool()
    def audit_episode()->dict:
        """Evaluator-only final state."""
        return episode.snapshot()
    mcp.run(transport="stdio")


if __name__=="__main__":
    serve(sys.argv[1])
