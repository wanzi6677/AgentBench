# AgentBench · 智能体评测与故障诊断平台

同一道题，工具取值正确，为什么答案还是没通过？AgentBench 把检索证据、工具参数、执行结果和最终答案分开记录，支持按题比较模型或提示词，回放轨迹并只重测失败样本。

[对照实验与验证结果](EVALUATION.md) · [模型与 HTTP Agent 接入](INTEGRATIONS.md) · [诊断逻辑](diagnostics.py) · [任务队列](queue_db.py)

## 先复现一次回归

安装 Python 3.11 或更高版本，在仓库根目录运行以下命令。这个演示使用固定脚本和模拟订单，无需模型、密钥或 Docker。

```sh
python -X utf8 bench.py
```

打开生成的 `demo/index.html`。第二组总通过数从 3/9 增至 8/9，但 **Q05 从正确变为错误**。展开两组 SQL，可以看到第二组计算均价时漏掉了“已支付”条件。加上 `--gate` 可让这次回归返回非零退出码。演示数据只用于验证判分和回归检测。

## 运行交互工作台

使用 Python 虚拟环境及 Node.js 22.12+。在仓库根目录执行以下命令。

```sh
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# macOS 或 Linux 改用 source .venv/bin/activate
python -m pip install -r requirements.txt
cd web
npm ci
npm run build
cd ..
python -X utf8 server.py
```

浏览器访问 `http://127.0.0.1:8786`。首次启动时实验记录为空。

1. 将 `connections.example.json` 复制为 `connections.local.json`，另开终端运行 `python example_agent.py`。
2. 在「数据集」选择「工具 Agent · 路由与故障恢复」，使用 SupportBot，填写 `support-v1`，仅保留这一组。
3. 在执行轨迹中检查工单、库存或包裹查询。模拟服务遇到首次临时故障时会重试一次。此例验证 HTTP 接入和判分，不调用大模型。

需要持久化队列、断点续跑和人工复核时，启动 Docker Desktop，在同一虚拟环境中改用 `python -X utf8 launch.py`。它启动 PostgreSQL 16、Redis、Worker 和 FastAPI，工作台地址为 `http://127.0.0.1:8787`。数据库和 Redis 使用本机端口 55486、56386，初次运行生成 `workspace/stack.env`，请妥善保留。

## 如何定位失败

| 问题 | 代码入口 | 检查内容 |
| --- | --- | --- |
| 引用和答案不匹配 | [检索对照](retrieval.py) | 分别检查文档召回、证据句和答案 |
| 返回值正确却未通过 | [按题诊断](diagnostics.py) | 比较工具选择、参数、执行结果和输出格式 |
| 写操作超时后重试 | [订单环境](fulfillment.py) · [工作流](workflow.py) | 核实实际订单状态、库存和重复写入 |
| 任务中断 | [队列](queue_db.py) | PostgreSQL 原子提交样本和进度，Redis 通知失败时回退到轮询 |

## 测试与数据范围

```sh
python -X utf8 -m unittest discover -v
```

测试覆盖规则评分、模拟 HTTP 接口、统计计算、检索与 MCP 工作流。历史实验汇总见 [EVALUATION.md](EVALUATION.md)，不随仓库分发原始运行记录。12 道工具题的同题回归不能代表未见任务上的泛化效果。

数值题使用 [OpenAI GSM8K](https://github.com/openai/grade-school-math) 的 128 道测试题子集，保留[原始许可](benchmarks/GSM8K-LICENSE.txt)。抽样规则见 [prepare_gsm.py](prepare_gsm.py)。

工作台面向本机使用。配置外部服务前请检查目标地址、题目内容和调用费用。凭据仅通过环境变量传入，请勿提交本地配置、运行目录或含原始响应的报告。
