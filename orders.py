"""Reference SQL is evaluated offline and never put in the model context."""
import sqlite3
import re
from contextlib import closing

CORE = [["已退款",80],["已支付",90],["已支付",90]]
ORDERS = [
    ["已支付", 120], ["已退款", 45], ["待支付", 120], ["已支付", 70],
    ["已取消", 25], ["已退款", 120], ["已支付", 70], ["已支付", 0],
    ["已退款", 35], ["待支付", 80], ["已支付", 255], ["已取消", 100],
]
PAID = "orders.paid_total"
AVG = "orders.paid_average"
COUNT = "orders.refund_count_share"
SHARE = "orders.refund_amount_share"

TASKS = [
    ("基础", "全部订单的金额合计是多少？", "sum(amount)"),
    ("基础", "订单金额共有多少种不同的值？", "count(distinct amount)"),
    ("基础", "订单共有几种不同的状态？", "count(distinct status)"),
    ("基础", "所有订单的平均金额是多少？", "avg(amount)"),
    ("筛选", "金额在 70 到 120 之间（含两端）的订单有几笔？", "count(*) where amount between 70 and 120"),
    ("筛选", "待支付或已取消的订单合计金额是多少？", "sum(amount) where status in ('待支付','已取消')"),
    ("筛选", "排除已退款后，金额严格超过 100 的有几笔？", "count(*) where status!='已退款' and amount>100"),
    ("筛选", "已支付金额是多少？", "sum(amount) where status='已支付'", PAID),
    ("比例", "退款笔数占比是多少？", "avg(status='已退款')", COUNT),
    ("比例", "退款金额占比是多少？", "sum(amount*(status='已退款'))*1.0/sum(amount)", SHARE),
    ("比例", "已支付订单均价是多少？", "avg(amount) where status='已支付'", AVG),
    ("比例", "金额为零的订单笔数占全部订单的比例是多少？", "avg(amount=0)"),
    ("组合", "退款笔数占比减去退款金额占比等于多少？", "avg(status='已退款')-sum(amount*(status='已退款'))*1.0/sum(amount)", COUNT, SHARE),
    ("组合", "实收金额减去已付订单均价等于多少？", "sum(amount)-avg(amount) where status='已支付'", PAID, AVG),
    ("组合", "已支付订单均价比全体订单均价高多少？", "avg(case when status='已支付' then amount end)-avg(amount)", AVG),
    ("组合", "已支付金额与全部订单总金额的比值是多少？", "sum(amount*(status='已支付'))*1.0/sum(amount)", PAID),
    ("进阶", "高于所有订单平均金额的订单有几笔？", "count(*) where amount>(select avg(amount) from orders)"),
    ("进阶", "金额第二高的不同金额值是多少？", "max(amount) where amount<(select max(amount) from orders)"),
    ("进阶", "出现次数最多的金额共出现了几次？", "count(*) group by amount order by count(*) desc limit 1"),
    ("进阶", "各状态分别求金额之和，其中最小的合计值是多少？", "sum(amount) group by status order by sum(amount) limit 1"),
    ("边界", "已发货订单总金额是多少？不存在则返回零。", "coalesce(sum(amount),0) where status='已发货'"),
    ("边界", "有几笔订单与其他订单金额相同？重复组内每笔都计入。", "count(*) where amount in (select amount from orders group by amount having count(*)>1)"),
    ("边界", "去掉所有金额最大或最小的订单，剩余订单金额合计是多少？", "sum(amount) where amount not in ((select max(amount) from orders),(select min(amount) from orders))"),
    ("边界", "只考虑金额大于零的已支付订单，求已支付订单均价。", "avg(amount) where amount>0 and status='已支付'", AVG),
]


def populate(db, rows):
    db.execute("create table orders(id integer primary key,status text,amount integer)")
    db.executemany("insert into orders(status,amount) values(?,?)", rows)
    db.commit()


def example_db(folder):
    path = folder / "orders.db"
    with closing(sqlite3.connect(path)) as db:
        populate(db, CORE)
    return path.as_uri() + "?mode=ro"


def dataset():
    cases = []
    with closing(sqlite3.connect(":memory:")) as db:
        populate(db, ORDERS)
        for i, (tag, question, expr, *sources) in enumerate(TASKS, 1):
            sql = "SELECT " + re.sub(r" (?=where |group by )", " FROM orders ", expr, count=1)
            if sql == "SELECT " + expr:
                sql += " FROM orders"
            value, = db.execute(sql).fetchone()
            cases.append(dict(id=f"S{i:02}", tag=tag, question=question, value=value, sources=sources, reference=sql))
    return dict(name="订单分析 · 进阶", rows=ORDERS, cases=cases)
