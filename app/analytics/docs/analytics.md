# 复杂分析链路（多步归因）

单链路问数回答「是多少」，这条链路回答「为什么」。两者并列存在、互不依赖，
走哪条由用户在前端「问数 / 分析」里选。

## 一、它和单链路的区别

| | `../../agent`（单链路） | `..`（分析链路） |
|---|---|---|
| 一次提问 | 一条 SQL | 5~20 次查询，串行推进 |
| 形态 | 固定管线（改写→召回→生成→校验→执行） | 思考-调用循环，路径由模型决定 |
| 输出 | 表格 + SQL | 结论 + 原因 + 证据 + 建议 |
| 正确性保障 | 守卫 + 白名单 + 人工看数 | 可加和校验 + 前提校验 + 证据回溯 |

固定管线做不了「为什么」：它无法根据第一个查询的结果决定第二个查什么。但也因为固定，
它对「华东销售额多少」这类问题又快又稳。所以不合并，只并列。

## 二、分层

```text
router.py      /api/ask 单入口，按 mode 分发（query / analysis），不做意图猜测
   ↓
service.py     一次请求的资源与 SSE 编排（建 session、产物仓库、执行器、落库）
   ↓
engine.py      create_agent 组装 + 事件翻译（循环/工具分发/限流/重试交给框架）
   ↓
agent_tools.py 用 @tool 包一层：函数签名 + docstring 自动生成 schema
   ↓
tools.py       六个只读工具的实现（模型能做的事全被这里框死）
   ↓
registry.py    加载口径配置 + 类型校验（声明在 conf/analytics_config.yaml）
sql_builder.py 受控 SQL 生成（同期对比 / 维度分解）
attribution.py 纯函数：贡献分解、可加和校验、报告结构校验
artifacts.py   中间结果仓库（上下文 offload）
```

几个刻意的取舍：

**指标只认名字，不认表名。** 模型说「平台毛利、按 region 拆」，不说 `fact_reconciliation.gross_profit`。
聚合方式写在 `../../../conf/analytics_config.yaml` 的 `tpl` 模板里，所以不会出现 `SUM(COUNT(...))` 这种拼错的 SQL。

**归因是可加和的。** 按维度分解后，各项差额之和必须等于总差额，不通过就说明 JOIN 丢行或重复计数。
这是一条数学恒等式，不依赖人工判断，可以直接当回归断言用。

**期间不等长必须报警。** 2026 年只有 1~2 月数据，2025 年有 11 个月，总量相减必然「下滑」。
`compare_periods` 会额外查两期各自有几个月数据，不等长时给出月均并在 warnings 里说明——
这是本仓库数据上最容易踩的坑，所以做成确定性检查，不指望模型自己发现。

**结论必须能回溯。** `submit_report` 校验每条 evidence 带 `artifact_id` 或 `tool`，
产物落在 `logs/analytics/<run_id>/`，事后能查到那条结论是哪条 SQL 得出。

## 三、六个工具

| 工具 | 作用 | 为什么需要它 |
|---|---|---|
| `list_metrics` | 指标、单位、支持维度 | 模型不知道库里有什么口径 |
| `data_coverage` | 各事实表覆盖区间与行数 | 判断同比是否可比 |
| `describe_tables` | 指定表的字段与类型 | 写 `run_sql` 前确认字段名 |
| `compare_periods` | 两期对比 + 维度分解 + 可加和校验 | 归因主力，SQL 由服务端拼 |
| `run_sql` | 只读 SELECT 兜底 | 工具覆盖不到的下钻 |
| `submit_report` | 提交结论，结构不合格打回 | 保证输出可复核 |

所有 SQL 出口只有两个（`compare_periods` 内部、`run_sql`），都过 `../../agent/sql_guard.py`
的白名单与扫描量守卫——分析链路复用了单链路的守卫，没有另写一套。

## 四、模式与回滚

**没有后端开关。** 走不走分析由用户在前端「问数 / 分析」里选：

```
POST /api/ask  { query, session_id, mode: "query" | "analysis" }
```

`mode` 原样传给后端，路由层只做分发。之所以不用关键词自动判断：
「去年和今年的差距是多少」含因果词但只想看两个数，「华东利润掉了不少，帮我看看」
不含任何因果词却需要归因。规则判不准，还不可回归，所以把选择权交给用户。

**每轮都落 `chat_turn`**，成功失败都落：

| 列 | query 轮 | analysis 轮 |
|---|---|---|
| `mode` | `query` | `analysis` |
| `sql_text` / `result` / `row_count` | 单条 SQL 与结果快照 | 留空（十几次查询放不进单值列，明细在 `logs/analytics/<run_id>/`） |
| `analysis` | 空 | 报告 JSON：结论、主因、证据、建议、局限 |
| `slots` | 槽位 | `{run_id, steps, tool_calls, artifacts, error}` |

失败的分析也要写一行（`analysis` 为空、`slots.error` 记原因），否则跑了两分钟又没结论的那次提问
会在历史里彻底消失，用户只记得「好像问过」。

三种回滚力度，从轻到重：

| 力度 | 做法 | 效果 |
|---|---|---|
| 切模式 | 前端选「问数」 | 请求带 `mode=query`，走单链路，分析代码不被调用 |
| 摘路由 | 删 `../../../main.py` 里 `app.include_router(analytics_router)` 一行，并把 `agentApi.ts` 换回 `/api/query` | 分析入口消失，服务其余部分不变 |
| 删代码 | 再删 `..`、`conf/analytics.yaml`、`prompts/analyst_system.prompt` | 回到加入这个功能之前的状态 |

`chat_turn` 的 `mode` / `analysis` 两列回滚后留着不用即可，老逻辑只读 `sql_text` / `result`，行为不变。

**对既有代码的改动**：`../../../main.py` 两行（import + include_router）、`chat_turn` 的模型/实体/mapper/DDL、
`chat_session_service._assistant_message` 加一个 `mode=analysis` 分支、`session_schema` 加两个可选字段。
`app/agent`（单链路图与节点）、`app/services/query_service.py`、`app/api/routers/query_router.py` 一行未动。

**没有引入 `deepagents` 依赖的原因：** 它会把 `langchain` 1.2→1.5、`langgraph` 1.1→1.2
一起升级，而单链路就跑在这套依赖上。为了一个新功能去动全项目地基，等于先把「能回滚」这个前提破坏掉。

**引擎用现成组件而不是手写循环：** `engine.py` 用 `langchain.agents.create_agent`（底层是 langgraph 的
React 图）组装 agent，循环、`tool_calls` 分发、`ToolMessage` 回填由框架负责；预算和重试用官方中间件
`ModelCallLimitMiddleware` / `ToolCallLimitMiddleware` / `ModelRetryMiddleware`。这几个包当前版本就有
（langchain 1.2.15 / langgraph 1.1.6），依赖一个没动。

`engine.py` 只剩「把 langgraph 的流翻译成前端认的 7 种事件」，190 行；工具 schema 由 `agent_tools.py`
里的 `@tool` 从函数签名 + docstring 生成，不再手写 JSON Schema。

没用 `SummarizationMiddleware`：它靠再调一次模型写摘要来压缩历史，会把这轮跑过的 SQL 摘要掉，
而 SQL 正是事后复核结论的唯一依据。产物已经是「摘要进上下文、明细进 ArtifactStore」，上下文不会爆。

## 五、扩展

**加指标**：在 `../../../conf/analytics_config.yaml` 的 `metrics` 里加一段，`tpl` 写带 `{cond}` 的聚合模板。

```yaml
毛利差:
  fact: fact_reconciliation
  tpl: "SUM(CASE WHEN {cond} THEN f.commission_rate END)"   # 举例
  unit: 元
```

口径要和 `../../../conf/meta_config.yaml` 同名指标一致；两处都改了才生效（meta 管召回，这里管计算）。

**加维度**：在该事实表的 `dims` 里加一条，值是 SQL 表达式。
如果用到新表的别名，同时补进 `base_joins`。省略 `alias` 默认 `f`，省略 `date_column` 默认 `date_id`。

写错的配置项会在启动时报错（未知键、指标引用了不存在的事实表、`tpl` 缺 `{cond}`），不会带着错口径跑起来。

改完跑一次自检：

```bash
uv run python -m app.analytics.registry    # 检查指标模板与维度别名
```

**调预算**：`../../../conf/analytics.yaml` 的 `max_steps`（思考轮数）与 `max_tool_calls`（调用次数）。
引擎在只剩两轮时会插入一条提醒，强制模型收尾——这是为了避免「产物一堆、结论为零」。

## 六、本地调试

不启服务，直接跑一个问题，把事件和报告打在终端：

```bash
uv run python -m app.analytics "分析为什么今年华东地区的利润不如去年"
uv run python -m app.analytics --steps 8 "为什么流失人群这么多"
```

## 七、已知限制

- **不做多轮记忆**。分析结论依赖完整探索过程，把上一轮中间结论喂回去，第二轮容易沿着第一轮的
  错误假设往下走。多轮追问等有评测基线后再做。
- **不支持写操作**。全部只读，没有 INSERT/UPDATE/DDL。
- **成本与延迟**。一次分析 6~11 轮、8~18 次工具调用，实测 1~2 分钟。
- **`流失` 这类没有口径的概念无法归因**。`dim_segment` 里只有静态快照人群包，
  没有流失判定规则，模型只能说明「无法验证」，这是对的，不是缺陷——要回答它必须先补指标定义。
