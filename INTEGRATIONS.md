# 模型和 Agent 接入指南

## 模型服务

浏览器中的「模型与 Agent」显示本机 LM Studio、内置云厂商和自定义服务。服务端先从进程环境读取凭据，再按所选路由发送请求。请通过系统环境变量或自己的密钥管理器设置凭据，重新启动 server.py 后生效。配置文件只填变量名，勿写入密钥。页面的「已配置」只表示变量存在。首次连接先勾选一题，核对返回、价格与调用权限。

| 预设 | 凭据变量 | 协议与限制 |
|---|---|---|
| [OpenAI](https://developers.openai.com/api/reference/resources/chat) | OPENAI_API_KEY | Chat Completions，传 max_completion_tokens |
| [DeepSeek](https://api-docs.deepseek.com/) | DEEPSEEK_API_KEY | OpenAI 兼容，选择支持相应工具的模型 |
| [Google Gemini](https://ai.google.dev/gemini-api/docs/openai) | GEMINI_API_KEY | v1beta/openai 兼容接口 |
| [Claude](https://platform.claude.com/docs/en/api/openai-sdk) | ANTHROPIC_API_KEY | OpenAI 兼容模式，非原生 Messages |
| [阿里云百炼](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope) | DASHSCOPE_API_KEY | 默认北京公共地址，其他地域或工作空间域名使用自定义网关 |
| 本机 LM Studio | 无 | 127.0.0.1:1234，按 /v1/models 返回 ID 选择 |

使用「新建实验」选择服务并填写真实模型 ID。不要将 API Key 写进模型 ID、附加提示词、导入题集、报告或日志。仅支持非流式文本和常规 function calling。不同厂商对模型、思考模式、工具和参数有限制。云端预设只做了模拟请求结构测试，未验证真实账号或扣费。请求没有自动重试，以免重复计费。

## 自定义端点

将 connections.example.json 复制为 connections.local.json 后编辑本地副本。示例配置如下。

```json
[
  {"name":"SupportBot","kind":"agent","url":"http://127.0.0.1:8791/run"},
  {"name":"MyGateway","kind":"chat","url":"https://gateway.example.com/v1/chat/completions","env":"MY_GATEWAY_TOKEN"},
  {"name":"MyFlow","kind":"agent","url":"https://agent.example.com/evaluate","env":"MY_FLOW_TOKEN"}
]
```

名称不能重复。HTTPS 服务必须提供完整路径，HTTP 只允许本机回环地址。不支持 URL 凭据、查询串、自动重定向。配置 env 时通过 Authorization Bearer 发送凭据。不要把不可信的连接配置复制到本机。保存后在页面点「重新检测」。发起请求前检查配置和目标地址，远端接收任务数据。运行期间不要编辑配置或切换同名模型背后的权重。

## 接入独立 Agent

运行 `python example_agent.py`，在页面选择「工具 Agent · 路由与故障恢复」→「使用此题集」→ 选择 SupportBot、填写 support-v1，保留或移除其他配置后启动。此示例按业务关键词路由，读取题集提供的模拟库存、物流和工单数据，首次故障时重试一次。它没有调用模型，成绩仅用于验证接入链路。

已有的 LangGraph、Dify、AutoGen 或自研应用可用 HTTP 服务实现下列契约。框架自己的请求体、认证和响应字段需要由适配层转换。最简方式是参考 example_agent.py，将 invoke(task) 替换为实际应用的调用，入口接收独立的 POST JSON 请求。每道题独立运行，勿跨题复用聊天记忆。

```json
{
  "agent":"support-v1",
  "kind":"rag",
  "instruction":"依据资料返回地点",
  "prompt":"",
  "question":"设备归还地点是什么？",
  "history":[],
  "documents":{"D1":"设备归还请到一楼服务台。"}
}
```

- agent 为页面填写的路由标识。prompt 是附加提示词，history 是已提供的多轮上下文。
- RAG 发送该套题的完整文档库，由外部应用自行检索。内置模型则使用本机检索的前两段。对比时应注明检索器不同。
- 工具题另传 tools、fixtures、fail_once。自定义工具目前接收单个字符串参数 id。外部服务自行处理模拟故障和重试。不会发送题目的 value、expected、标准来源或评分量规。
- SQL 题使用随项目提供的只读 SQLite 执行器，适用于支持工具调用的模型服务。独立 Agent 端点可使用其他题型。
- 独立 Agent 的返回轨迹由服务自报，平台不证明它真正调用了工具。示例只做读取，不在外部执行真实下单、支付或消息发送。

期望返回 HTTP 200 与 JSON 对象，answer 必须是非空字符串。结构化任务的 answer 填 JSON 序列化字符串。

```json
{
  "answer":"一楼服务台",
  "sources":["D1"],
  "trace":[{"tool":"search","input":{"query":"设备归还"},"output":{"ids":["D1"]}}],
  "usage":{"prompt_tokens":120,"completion_tokens":6}
}
```

sources 按相关性排序，ID 必须来自 documents。工具题的成功输出使用 {"value":"结果"}，错误使用 {"error":"原因"}。可省略 usage，费用为未知。外部请求超时参数 75 秒，模型单次调用超时参数 60 秒，响应大小上限 1 MB。工作台只监听回环地址。不要直接将本地服务对公网开放。

## 扩展题集

从「数据集」导出相同类型的模板，编辑 JSON 后导入。单文件 ≤500000 字节，每套 1–200 道，id 不重复。非 SQL 题集包含 name、kind、instruction 和 cases。每题包含 id、question、value，可附 tag。提示词和题目不要包含隐藏参考答案。

| kind | 输入和判分 |
|---|---|
| text | 去除首尾空白后文本精确匹配，保留大小写与标点 |
| number | 十进制或科学计数法数字，绝对误差默认 1e-6，逐题可指定 tolerance |
| json | value 是对象或数组，忽略对象键顺序，检查布尔值与数值、数组顺序、重复键和多余字段 |
| dialog | 每题 history 为 user / assistant 交替的消息数组，评价最后一轮的文本 |
| rag | 题集 documents 为 ID 到文本的映射，每题 sources 指明标准来源；可用 extractive 标记可按文本包含关系检查的题 |
| tool | 题集 fixtures 为工具名 → ID → 字符串结果，可加 tool_descriptions 定义工具；每题 expected 标注 tool 和 input，fail_once 可模拟故障 |
| rubric | value 为评分量规，必须选择裁判。裁判只接收任务、标准和回答，返回布尔 pass 与 reason。裁判响应异常会标记实验异常 |
| sql | 不填 kind 时默认使用 SQL 模板。rows 为 [状态, 整数金额] 列表。参考 SQL 仅供查看，不执行导入的参考代码 |

自定义工具题最小示例

```json
{
  "name":"图书助手",
  "kind":"tool",
  "instruction":"查询馆藏，只返回馆藏位置。遇到临时错误请重试。",
  "tool_descriptions":{"library":"根据图书编号查询位置"},
  "fixtures":{"library":{"B-1":"三楼","B-2":"四楼"}},
  "cases":[{"id":"L1","question":"B-1 在哪？","expected":{"tool":"library","input":{"id":"B-1"}},"fail_once":true,"value":"三楼"}]
}
```
