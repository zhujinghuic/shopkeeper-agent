<div align='center'>
  <h1 style="margin-top: 15px;">「电商问数」智能数据分析 Agent</h1>
  <h4><b>shopkeeper-agent</b></h4>
  <p><em>可能是全网最适合用于系统学习 LangGraph 的智能问数实战项目，配套系统性文字教程与对应章节分支，带你打通混合检索、多阶段推理、SQL 生成与执行全链路</em></p>
</div>

<div align='center'>

![AI](https://img.shields.io/badge/AI-Agent-00c853?style=flat)
![Python](https://img.shields.io/badge/Python-3.14-3776AB.svg?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agentic%20Workflow-1C3C3C.svg)
![Stars](https://img.shields.io/github/stars/didilili/shopkeeper-agent?logo=github&style=flat)
[![Read Online](https://img.shields.io/badge/在线教程-点击访问-blue?logo=bookstack)](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/0-%E5%89%8D%E8%A8%80)

[快速开始](#quick-start) • [项目亮点](#features) • [系统架构](#architecture) • [配套教程](#tutorials) • [面试题库](#mianstack) • [加入社群](#community)

  <p>
    <a href="https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/0-%E5%89%8D%E8%A8%80">📚 在线阅读</a>
  </p>

</div>

**📢 说明**：本套实战项目已更新完成，配套教程、章节分支和前后端代码均可对照学习。

如果你正在找一个适合学习 `LangGraph`、`Qdrant`、`MySQL`、`FastAPI` 和 AI Agent 工程开发的实战项目，「电商问数」很可能是最适合你的项目。

它不是只调用一次大模型接口，也不是写几个 Prompt 演示 SQL 生成结果。这个项目围绕电商数仓问数场景，先构建元数据知识库，再做字段、指标、字段取值的混合检索，随后用 LangGraph 编排多阶段问数流程，完成 SQL 生成、校验、修正、执行和前端流式展示。换句话说，你学到的不是某一个框架 API，而是一条 AI 应用从数据准备、检索增强、智能体编排、接口交付到前端联调的完整项目主线。

> 本套仓库是 [ai-agents-from-zero](https://github.com/didilili/ai-agents-from-zero) 教程体系中的 [实战项目-电商问数](https://github.com/didilili/ai-agents-from-zero/tree/main/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0) 配套源码仓库，除了可直接运行和二次开发的项目代码之外，也提供了与教程章节对应的 Git 分支演进过程，以及完整的在线图文讲义入口。
> 如果你想系统学习「AI智能体 大模型应用开发」，也可直接从系统教程 [AI 智能体实战速成指南-大模型入门](https://didilili.github.io/ai-agents-from-zero/#/) 开始。

![电商问数前端首页：样例问题、自然语言输入和智能数据分析 Agent 界面](docs/images/shopkeeper-agent-home.jpg)

<a id="mianstack"></a>

## 🎯 面栈 MianStack｜程序员面试题库天花板

把「电商问数」写进简历，再把技术亮点讲清楚。**打造全网最有价值的面试题库！**

- **简历有示例**：从项目描述、技术栈到主要工作，参考业务场景，提炼自己实际完成的技术亮点。
- **项目有拆解**：对照架构、选型与源码，准备 NL2SQL、检索增强与 LangGraph 的项目追问。
- **备考有重点**：真实面经关联高频题，结合原理、代码与图解，理清答题思路。

👉 **[在线刷题](https://mianstack.com/)** · **[电商问数：简历示例与面试题](https://mianstack.com/project/shopkeeper-agent/)** · **[GitHub 开源仓库，欢迎 Star ⭐](https://github.com/didilili/mianstack)**

<a id="project-introduction"></a>

## 📖 项目介绍

在真实问数场景里，业务同学通常不会写 SQL，数据分析同学也很难随时记住所有表结构、字段含义、指标口径和字段取值。单纯把自然语言问题直接交给大模型，很容易出现表选错、字段选错、指标理解错和 SQL 幻觉等问题。

`电商问数` 要解决的就是这个问题：

- 用户用自然语言提问
- 系统自动召回相关字段、指标和字段取值
- 大模型基于上下文进行分步推理
- 生成 SQL 并查询数据仓库
- 以流式方式返回分析结果

<a id="features"></a>

## ✨ 项目亮点

- **检索 + 推理 + 生成，而不是模型直出 SQL**
    - 先围绕问题召回相关字段、指标和值域，再组织上下文生成 SQL，整体链路更稳、更可控。
- **面向企业问数场景的混合检索**
    - `Qdrant` 负责字段和指标的语义召回。
    - `Elasticsearch` 负责字段取值的全文检索。
    - `MySQL` 负责保存完整、权威的结构化元数据。
- **支持字段、指标、取值三类信息协同召回**
    - 比单纯做表级或字段级检索更贴近真实企业分析流程。
- **支持多轮追问：改写、记忆、澄清与会话列表**
    - 入口先做追问改写，把「只看华东」「那去年同期呢」补成完整问题，再进入召回与生成。
    - 问答记录落 `chat_turn` 表，回到提示词的只有结构化槽位和最近一次产出的 SQL（作为增量基线），并按 token 预算裁剪，避免上下文膨胀。
    - 追问加列（「把商品名称、地区都展示出来」）会继承上一轮的展示列，并在上一轮 SQL 上做增量修改，而不是重写成一条只查新列的查询。
    - 关键口径缺失时反问一句，而不是拿残缺信息硬生成 SQL。
    - `chat_session` 表支撑左侧会话列表，刷新页面或切回历史会话都能看到原文、SQL 和结果表格，并接着追问。
- **从检索到执行的完整可运行链路**
    - 不停留在 Prompt 设计，而是会真实生成 SQL、执行查询，并以流式方式返回结果。
- **执行前的 SQL 安全白名单与审计**
    - 改写节点先判只读意图：删除、更新、建表、导出文件的请求直接拒绝，不会把「删除」降级成「查出来」返回一个执行成功的假象。
    - 用 AST（`sqlglot`）而不是正则做校验：只允许单条 SELECT，拦截 DDL/DML、系统库（`information_schema` 等）、危险函数（`SLEEP`/`LOAD_FILE`/`INTO OUTFILE`）和白名单外的表，并强制行数上限。
    - 成本护栏：`LIMIT` 只截结果集、不限制扫描量，所以额外用 `EXPLAIN` 的 `rows` 估算兜一道，超过 20 万行就退回让 `correct_sql` 补时间范围或过滤条件。
    - 执行超时：单条查询默认 30 秒（`SQL_TIMEOUT_SECONDS` 可覆盖），超时按普通错误返回而不是抛异常，避免 SSE 断流让前端看不到提示。
    - `validate_sql` 与 `run_sql` 设两道闸门：`correct_sql` 修正后的 SQL 不会回到校验节点，所以执行前必须再校验一次。
    - 每次安全判定都落 `sql_audit`，用 `stage` 区分 `intent`（意图拒绝）/ `validate`（校验节点）/ `run`（执行前闸门）：被拦下又经 `correct_sql` 改好时，“拦下”和“放行”各留一行，能看出改之前错在哪、改之后长什么样；被拒绝的请求也留痕（`guard_rule=intent_unsupported`），因为“有人试图删改数据”比“白名单拦了一条 SELECT”更值得追。
- **可作为 MCP Server 被外部 agent 调用**
    - `python -m app.mcp_server` 暴露 `ask_data` 和 `get_metric` 两个工具，Claude Desktop、Cursor 这类宿主能直接调用，不用另起一个 agent 服务。
    - 复用同一条问数链路，SQL 安全白名单和审计照常生效；返回 `ok` / `clarify` / `rejected` 等结构化状态，而不是抛出异常让调用方猜。
- **工程化后端结构清晰**
    - 基于 `FastAPI + LangGraph + Repository + Client Manager` 组织配置、客户端、仓储层、服务层与智能体流程，便于维护和扩展。
- **不仅有实战代码，还有完整配套教程文档**
    - 项目配有一套系统化、持续更新、完全免费的教程讲义，适合按章节从数仓基础、元数据知识库到问数智能体流程逐步学习。
- **兼顾学习价值与可扩展性**
    - 既可以按教程章节逐步理解，也可以在此基础上继续扩展权限控制、SQL 审核、结果可视化等能力。

这套课程十分适合这些场景：

- 想系统学习 `LangGraph`，但不想只停留在几个玩具节点。
- 想把 `MySQL`、`Qdrant`、`Elasticsearch` 和大模型放到同一个业务场景里理解。
- 想做一个比简单模型调用更接近实际开发的 AI Agent 项目。
- 想把项目写进简历，并且能说清楚数据层、检索层、智能体层、服务层和前端层分别做了什么。

<a id="architecture"></a>

## 🏗️ 系统架构

![电商问数系统架构图：前端通过 FastAPI 和 SSE 连接后端，LangGraph 问数智能体基于 Jieba、MySQL、Qdrant、Elasticsearch 和 LLM 完成召回、SQL 生成校验执行与结果返回](docs/images/shopkeeper-agent-system-architecture.svg)

项目围绕两条主线展开：

| 主线             | 做什么                                                                   | 涉及模块                                     |
| ---------------- | ------------------------------------------------------------------------ | -------------------------------------------- |
| 元数据知识库构建 | 抽取教学数仓中的表、字段、指标和字段取值，写入结构化库、向量库和全文索引 | `MySQL` / `Qdrant` / `Elasticsearch` / `TEI` |
| 自然语言问数     | 基于用户问题完成召回、上下文整理、SQL 生成校验执行，并把过程流式返回前端 | `LangGraph` / `FastAPI` / `SSE` / `React`    |

![电商问数查询结果页：LangGraph 执行流程、SQL 校验执行和查询结果表格](docs/images/shopkeeper-agent-query-result.jpg)

## 🛠️ 项目技术栈

| 模块       | 技术                              | 作用                                           |
| ---------- | --------------------------------- | ---------------------------------------------- |
| 教学数仓   | `MySQL`                           | 模拟事实表、维度表和分析型查询环境             |
| 元数据库   | `MySQL` / `SQLAlchemy`            | 保存表、字段、指标、字段指标关系等结构化元数据 |
| 向量检索   | `Qdrant`                          | 保存字段和指标向量，支持语义召回               |
| 全文检索   | `Elasticsearch`                   | 保存字段真实取值，支持关键词和值域检索         |
| Embedding  | `TEI` / `BAAI/bge-large-zh-v1.5`  | 将字段、指标、问题等文本转成向量               |
| 智能体编排 | `LangGraph`                       | 组织多阶段问数工作流                           |
| 模型接入   | `LangChain`                       | 封装 LLM 与 Embedding 调用                     |
| 后端接口   | `FastAPI`                         | 提供问数 API、依赖注入和生命周期管理           |
| 流式协议   | `SSE`                             | 实时返回节点进度、查询结果和错误消息           |
| 前端       | `React` / `Vite` / `Tailwind CSS` | 提供聊天式问数界面和流程展示                   |
| 日志追踪   | `ContextVar` / `loguru`           | 为并发请求注入 request_id，便于排查链路        |
| 依赖管理   | `uv` / `pnpm`                     | 管理 Python 后端和前端依赖                     |

## 📁 项目结构

```text
shopkeeper-agent/
├── app/
│   ├── agent/            # LangGraph 图、状态、上下文和各类节点
│   ├── api/              # FastAPI 路由、依赖注入、生命周期和请求结构
│   ├── clients/          # MySQL、Qdrant、Elasticsearch、Embedding 客户端管理
│   ├── conf/             # 配置 dataclass 与配置加载工具
│   ├── core/             # 日志、request_id 上下文等通用能力
│   ├── entities/         # 更贴近业务语义的数据对象
│   ├── models/           # SQLAlchemy ORM 模型
│   ├── prompt/           # Prompt 加载工具
│   ├── repositories/     # MySQL、Qdrant、Elasticsearch 数据访问层
│   ├── scripts/          # 元数据知识库构建脚本
│   └── services/         # 元数据构建服务和问数查询服务
├── conf/                 # app_config.yaml、meta_config.yaml
├── docker/               # Docker Compose、MySQL 初始化 SQL（shop/dw/meta/chat）、ES 插件、Embedding 目录
├── frontend/             # React + Vite + Tailwind CSS 前端项目
├── prompts/              # SQL 生成、修正、过滤等 Prompt 模板
├── main.py               # FastAPI 应用入口
└── pyproject.toml        # Python 项目依赖与工具配置
```

<a id="quick-start"></a>

## 🚀 快速开始

当前仓库已经包含一套可直接启动的本地开发环境，你可以按照以下顺序启动项目。

### 1. 准备环境

- Python `>= 3.14`
- `uv`
- Docker 与 Docker Compose
- Node.js 与 `pnpm`

### 2. 克隆项目

```bash
git clone https://github.com/didilili/shopkeeper-agent.git
cd shopkeeper-agent
```

### 3. 安装后端依赖

```bash
uv sync
```

### 4. 配置大模型 API Key

```bash
cp .env.example .env
```

把 `.env` 中的 `LLM_API_KEY` 替换成真实密钥：

```bash
LLM_API_KEY=your_real_api_key
```

默认配置使用兼容 OpenAI 接口的硅基流动服务：

```yaml
llm:
    model_name: Pro/zai-org/GLM-5.1
    api_key: ${oc.env:LLM_API_KEY}
    base_url: https://api.siliconflow.cn/v1
```

如需使用其他兼容 OpenAI API 的模型平台，修改 [conf/app_config.yaml](conf/app_config.yaml) 中的 `model_name` 和 `base_url`。

### 5. 准备 Embedding 模型

项目通过 `TEI` 加载 `BAAI/bge-large-zh-v1.5`。模型文件体积较大，无法再仓库中进行提交，需要先下载到 Docker 挂载目录：

```bash
uv run hf download BAAI/bge-large-zh-v1.5 --local-dir docker/embedding/bge-large-zh-v1.5
```

如果手动下载，请解压到：`docker/embedding/bge-large-zh-v1.5`路径下。

### 6. 启动 Docker 基础服务

```bash
docker compose -f docker/docker-compose.yaml up -d
```

默认端口：

| 服务          | 端口   |
| ------------- | ------ |
| MySQL         | `3306` |
| Elasticsearch | `9200` |
| Kibana        | `5601` |
| Qdrant        | `6333` |
| Embedding     | `8081` |

> `docker/mysql/*.sql` 会在 MySQL 容器**首次启动**时按文件名顺序自动执行，一次性初始化四个库：
>
> | 脚本 | 库 | 内容 |
> | --- | --- | --- |
> | `chat.sql` | `chat` | 会话与多轮记忆 |
> | `dw.sql` | `dw` | 数仓表结构，**不写任何数据** |
> | `meta.sql` | `meta` | 表、字段、指标元数据 |
> | `shop.sql` | `shop` | 模拟业务库，9 张表 + 种子数据 |
>
> `shop` 是全链路的数据源头（115 单），`dw` 初始化完是空表，需要执行下一步的 ELT 才会有数据。

### 7. 初始化数仓数据

`dw` 只建表结构，数仓里的维度和事实全部由 ELT 从业务库 `shop` 同步生成：

```bash
uv run python -m elt.run_etl
```

执行后 `dw` 会有 4 张维度表和 1 张事实表，与 `shop` 口径完全一致（GMV `279159.50` / 622 件 / 115 单）。这一步幂等，随时可以重跑，业务库数据变化后也只要重跑这一条命令。

### 8. 构建元数据知识库

```bash
uv run python -m app.scripts.build_meta_knowledge -c conf/meta_config.yaml
```

这一步会把表字段元数据写入 MySQL，把字段和指标向量写入 Qdrant，并把字段真实取值写入 Elasticsearch。

> 必须在第 7 步之后执行：`meta.column_info.examples` 和 ES 的值索引都取自 `dw` 的真实数据，数仓为空时构建出来的元数据没有示例值，前端按值召回会失效。

### 9. 启动后端

```bash
uv run fastapi dev main.py
```

后端接口：

```text
POST http://127.0.0.1:8000/api/query
```

请求示例：

```json
{
    "query": "统计华北地区的销售总额"
}
```

SSE 消息类型：

| 类型       | 含义         |
| ---------- | ------------ |
| `progress` | 节点执行进度 |
| `result`   | 最终查询结果 |
| `error`    | 全局异常消息 |

### 10. 启动前端

```bash
cd frontend
pnpm install
pnpm dev
```

前端默认通过 Vite 代理把 `/api` 转发到 `http://127.0.0.1:8000`。如需修改：

```bash
cd frontend
cp .env.example .env
```

```bash
VITE_DEV_PROXY_TARGET=http://127.0.0.1:8000
```

### 11. 以 MCP Server 方式接入（可选）

除了自带的 Web 界面，项目还可以作为 MCP Server 被别的宿主调用（Claude Desktop、Cursor 等），
不需要另起一个 agent 服务：宿主本身提供 agent 循环，这里只提供能力。

```bash
python -m app.mcp_server        # stdio 传输，由宿主拉起
```

在宿主的 MCP 配置里加一段：

```json
{
  "mcpServers": {
    "shopkeeper-agent": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "D:/python_projs/shopkeeper-agent"
    }
  }
}
```

提供两个工具：

| 工具 | 作用 | 参数 |
|---|---|---|
| `ask_data` | 自然语言问数，返回 SQL、列名和结果行 | `question`，可选 `session_id`（多轮追问传上一轮返回值） |
| `get_metric` | 查询指标口径 | `name` 指标名或别名，留空返回全部 |

几点说明：

- **走的是同一条链路**：`ask_data` 内部仍是 `QueryService → LangGraph`，改写、澄清、SQL 安全白名单、审计落库全部照常生效，外部调用同样只能执行单条只读 SELECT。
- **返回结构化状态**，而不是抛异常：`ok` / `empty` / `clarify`（需要补充口径）/ `rejected`（超出只读范围）/ `error`。调用方据此决定是补充后重问，还是直接放弃。
- **日志必须走 stderr**：stdio 模式用 stdout 传输 JSON-RPC，`app/core/log.py` 通过 `MCP_STDIO` 环境变量把日志切到 stderr，`app/mcp_server/__main__.py` 在导入业务模块前设置，避免第一条日志打断协议。同目录的 `__init__.py` 因此必须保持为空壳，它比 `__main__.py` 先执行，一旦在里面 import 业务模块，环境变量就来不及生效。
- **协议层单独成一个包**：`app/mcp_server/` 下只有 `__main__.py`（入口）和 `tools.py`（工具定义），业务逻辑全部复用 `app.services`，不放任何 SQL 或仓储实现。

## 🔄 数据变更与同步流程

数仓的数据不是手工维护的，全部由 ELT 脚本从业务库 `shop` 生成。业务库发生变化时，按下面的顺序处理：

```text
表结构（dw DDL）→ dw 数据（elt/sql + run_etl）→ 元数据（yaml + build_meta_knowledge）
```

顺序不能颠倒：ELT 的 SQL 依赖 dw 表结构，元数据构建依赖 dw 里的真实数据。反过来做，要么 SQL 引用不存在的列，要么 yaml 描述一个不存在的字段。

先看一张总表，对号入座：

| 你改了什么 | 要改的文件 | 要跑的命令 |
|---|---|---|
| `shop` 里加了几行数据 | 不用改 | `run_etl` → `build_meta_knowledge` |
| `shop` 加了字段，要进 dw | `dw.sql` + 对应的 `elt/sql` | `run_etl` → `gen --merge` → `check` → `build` |
| `shop` 加了新表，要进 dw | `dw.sql` + 新增 `elt/sql` | `run_etl` → `gen --merge` → `check` → `build` |

### 场景一：只是新增或修改了业务数据

表结构没变，只是 `shop` 里多了订单、改了地址、加了商品。

```bash
uv run python -m elt.run_etl
uv run python -m app.scripts.build_meta_knowledge -c conf/meta_config.yaml
```

`run_etl` 是**全量覆盖**（每张表 `DELETE` 后重新 `INSERT`），不是增量，所以重复执行结果一致，出问题也能直接重跑。转换 SQL 直接读 `shop`，按编号 `10 -> 20` 依次重算维度和事实，中间没有贴源层要额外维护。

第二步重跑的原因：ES 的字段取值索引和 `meta.column_info.examples` 都是从 dw 现查的真实值。如果新数据只改了金额、没产生新的枚举值（比如没出现新的地区名），这一步可以跳过；但只要新增了 `sync: true` 字段的取值，就必须跑，否则前端按值召回搜不到新值。

### 场景二：业务库给某张表加了字段

假设 `shop.orders` 新增了 `channel`（订单渠道），并且希望 agent 能查它。

**1. 改 dw 表结构**

`docker/mysql/dw.sql` 是建库的唯一真相来源，先在该文件对应的 `CREATE TABLE` 里补上这一列，同时对本机运行中的库执行同一条 DDL：

```sql
ALTER TABLE dw.fact_order ADD COLUMN channel VARCHAR(20) NOT NULL DEFAULT '线上' AFTER order_amount;
```

> 只执行 `ALTER` 而不改 `dw.sql`，一旦 `docker compose down -v` 重建容器，列就没了，ELT 会直接因为「列不存在」失败。两处必须同步。

**2. 把字段带进转换 SQL**

编辑对应的 `elt/sql/*.sql`，在 `SELECT` 列表里补上 `channel`。事实表在 `20_fact_order.sql`，维度表在 `10~13`。

**3. 重跑 ELT**

```bash
uv run python -m elt.run_etl
```

转换 SQL 直接读 `shop`，没有中间层要同步，改完 `SELECT` 列表直接重跑就行。

**4. 补元数据**

```bash
uv run python -m app.scripts.gen_meta_config -o conf/meta_config.yaml --merge
```

`--merge` 只增不改：已有的表、字段、description、alias、sync 全部原样保留，只把 dw 里新增的字段追加进 yaml。**不要用全量覆盖**，那会把人工写好的描述冲掉。

生成出来的 `role` 是猜的（`_id` 结尾判外键、金额数量类判 measure），`description` 是 `TODO 待补充：xxx` 占位，必须手工补齐：

```bash
grep -n "TODO" conf/meta_config.yaml
```

`sync` 默认 `false`，只有枚举值少、需要按值召回的业务字段（地区名、会员等级这类）才改成 `true`；金额、ID 一律保持 `false`。

**5. 一致性检查，再构建**

```bash
uv run python -m app.scripts.check_meta_config -c conf/meta_config.yaml
uv run python -m app.scripts.build_meta_knowledge -c conf/meta_config.yaml
```

`check` 会双向 diff：yaml 声明了但库里没有（报错，退出码 1）、库里有但 yaml 没声明（提示，退出码 0）。有报错就别继续构建，先修 yaml 或 DDL。

### 场景三：业务库加了新表

**1. 建 dw 表**：在 `docker/mysql/dw.sql` 里加 DDL，同时对运行中的库执行。

**2. 新增转换脚本**：直接从 `shop` 的新表读，文件名前缀就是执行顺序，编号规则是 `10~19` 放维度、`20+` 放事实，新增直接顺延（`14_`、`21_`…）。维度表要在这里完成雪花压平（把 category / brand 名称冗余进来）和 `is_deleted` 过滤，写法照抄 `12_dim_product.sql`。

**3. 依次执行**：

```bash
uv run python -m elt.run_etl 14                     # 先单独验证新脚本
uv run python -m elt.run_etl                        # 再全量跑一次
uv run python -m app.scripts.gen_meta_config -o conf/meta_config.yaml --merge
grep -n "TODO" conf/meta_config.yaml                # 补 description / alias / sync
uv run python -m app.scripts.check_meta_config -c conf/meta_config.yaml
uv run python -m app.scripts.build_meta_knowledge -c conf/meta_config.yaml
```

新表如果要参与指标计算，`metrics` 段落必须手工写。指标口径是业务决策，脚本不生成。

### 改完怎么确认生效

```bash
# 1. 元数据与数仓结构一致
uv run python -m app.scripts.check_meta_config -c conf/meta_config.yaml

# 2. 数仓与业务库口径一致（以 GMV 和订单数为例）
```

```sql
SELECT 'shop' src, ROUND(SUM(oi.amount), 2) gmv, COUNT(DISTINCT o.order_id) orders
FROM shop.orders o
JOIN shop.order_items oi ON oi.order_id = o.order_id AND oi.is_deleted = 0
WHERE o.is_deleted = 0
UNION ALL
SELECT 'dw', ROUND(SUM(order_amount), 2), COUNT(DISTINCT order_id) FROM dw.fact_order;
```

两行数字对得上，说明 ELT 没漏数据。最后在前端问一句涉及新字段的问题，能正确生成 SQL 就说明元数据构建生效了。

**一个容易忽略的点**：如果只跑了 `run_etl` 没跑 `build_meta_knowledge`，agent 依然查不到新字段——它不知道这个字段存在，不会报错，只是静默地少用一个字段。加字段、加表之后，`build` 这一步不能省。

<a id="community"></a>

## 💬 加入社群

想和更多朋友聊聊 **AI 编程、Vibe Coding、面试经验，顺便 吹水唠嗑、吐槽老板**？欢迎加入「**全宇宙最有爱的 AI Agent 交流群 —— 胡思妙想研究所**」！🎉

👉 [猛击这里！申请入所](https://github.com/didilili/ai-agents-from-zero/issues/46)：在申请帖留言，并按帖内说明添加微信。

愿我们在这里少一点焦虑，多一点灵感；少一点单打独斗，多一点一起胡思妙想～

<a id="tutorials"></a>

## 📚 配套教程目录

教程总入口：[电商问数完整教程](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/0-%E5%89%8D%E8%A8%80)

| 章节 | 标题                                                                                                                                                                                                                                                                              | 学习重点                                                                 | 对应分支                           |
| ---- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ | ---------------------------------- |
| 0    | [前言](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/0-%E5%89%8D%E8%A8%80)                                                                                                                           | 项目定位、学习价值与能力边界                                             | `-`                                |
| 1    | [项目概述与数仓基础](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/1-%E9%A1%B9%E7%9B%AE%E6%A6%82%E8%BF%B0%E4%B8%8E%E6%95%B0%E4%BB%93%E5%9F%BA%E7%A1%80)                                              | 业务库、数仓、事实表、维度表与教学数仓设计                               | `-`                                |
| 2    | [项目整体架构与智能体流程](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/2-%E9%A1%B9%E7%9B%AE%E6%95%B4%E4%BD%93%E6%9E%B6%E6%9E%84%E4%B8%8E%E6%99%BA%E8%83%BD%E4%BD%93%E6%B5%81%E7%A8%8B)             | MySQL、Qdrant、Elasticsearch、LLM 与 Agent 工作流如何协作                | `-`                                |
| 3    | [开发环境与基础服务准备](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/3-%E5%BC%80%E5%8F%91%E7%8E%AF%E5%A2%83%E4%B8%8E%E5%9F%BA%E7%A1%80%E6%9C%8D%E5%8A%A1%E5%87%86%E5%A4%87)                        | uv、Docker Compose、MySQL、Qdrant、Elasticsearch、Kibana、Embedding 服务 | `03-env-services`                  |
| 4    | [项目结构与基础服务配置管理](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/4-%E9%A1%B9%E7%9B%AE%E7%BB%93%E6%9E%84%E4%B8%8E%E5%9F%BA%E7%A1%80%E6%9C%8D%E5%8A%A1%E9%85%8D%E7%BD%AE%E7%AE%A1%E7%90%86)  | 工程结构、YAML 配置、OmegaConf 与 dataclass 配置加载                     | `04-structure-config`              |
| 5    | [Qdrant 与 ES 快速入门与接入](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/5-Qdrant%E4%B8%8EES%E5%BF%AB%E9%80%9F%E5%85%A5%E9%97%A8%E4%B8%8E%E6%8E%A5%E5%85%A5)                                      | 向量检索、全文检索与客户端管理                                           | `05-qdrant-es`                     |
| 6    | [MySQL、Embedding 接入与日志管理](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/6-MySQL%E3%80%81Embedding%E4%B8%8E%E6%97%A5%E5%BF%97%E7%AE%A1%E7%90%86)                                              | 异步 MySQL、TEI Embedding、loguru 日志                                   | `06-mysql-embedding-log`           |
| 7    | [元数据知识库总览与构建入口](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/7-%E5%85%83%E6%95%B0%E6%8D%AE%E7%9F%A5%E8%AF%86%E5%BA%93%E6%80%BB%E8%A7%88%E4%B8%8E%E6%9E%84%E5%BB%BA%E5%85%A5%E5%8F%A3)  | 元数据知识库产物、存储分工和构建入口                                     | `07-metadata-base-overview`        |
| 8    | [表与字段信息同步到元数据库](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/8-%E8%A1%A8%E4%B8%8E%E5%AD%97%E6%AE%B5%E4%BF%A1%E6%81%AF%E5%90%8C%E6%AD%A5%E5%88%B0%E5%85%83%E6%95%B0%E6%8D%AE%E5%BA%93)  | Service、Repository、Mapper、ORM 如何配合入库                            | `08-metadata-table-column-sync`    |
| 9    | [字段与指标检索能力构建](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/9-%E5%AD%97%E6%AE%B5%E4%B8%8E%E6%8C%87%E6%A0%87%E6%A3%80%E7%B4%A2%E8%83%BD%E5%8A%9B%E6%9E%84%E5%BB%BA)                        | 字段向量索引、字段值全文索引和指标向量索引                               | `09-metadata-retrieval-capability` |
| 10   | [问数智能体总览与工作流骨架](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/10-%E9%97%AE%E6%95%B0%E6%99%BA%E8%83%BD%E4%BD%93%E6%80%BB%E8%A7%88%E4%B8%8E%E5%B7%A5%E4%BD%9C%E6%B5%81%E9%AA%A8%E6%9E%B6) | LangGraph 工作流骨架与节点设计                                           | `10-agent-workflow-skeleton`       |
| 11   | [关键词抽取与多路召回](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/11-%E5%85%B3%E9%94%AE%E8%AF%8D%E6%8A%BD%E5%8F%96%E4%B8%8E%E5%A4%9A%E8%B7%AF%E5%8F%AC%E5%9B%9E)                                  | 关键词抽取，字段、指标和字段取值并行召回                                 | `11-agent-keyword-multi-recall`    |
| 12   | [召回信息合并与上下文构建](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/12-%E5%8F%AC%E5%9B%9E%E4%BF%A1%E6%81%AF%E5%90%88%E5%B9%B6%E4%B8%8E%E4%B8%8A%E4%B8%8B%E6%96%87%E6%9E%84%E5%BB%BA)            | 召回结果合并、依赖字段补齐和值域上下文构建                               | `12-agent-merge-retrievals`        |
| 13   | [SQL 生成前的信息过滤与补全](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/13-SQL%E7%94%9F%E6%88%90%E5%89%8D%E7%9A%84%E4%BF%A1%E6%81%AF%E8%BF%87%E6%BB%A4%E4%B8%8E%E8%A1%A5%E5%85%A8)                | 候选表字段过滤、指标过滤、日期和数据库上下文补齐                         | `13-agent-filter-extra-context`    |
| 14   | [SQL 生成与执行闭环](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/14-SQL%E7%94%9F%E6%88%90%E4%B8%8E%E6%89%A7%E8%A1%8C%E9%97%AD%E7%8E%AF)                                                            | SQL 生成、EXPLAIN 校验、错误修正和最终执行                               | `14-agent-sql-loop`                |
| 15   | [API 接口基础与 FastAPI 入门](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/15-API%E6%8E%A5%E5%8F%A3%E5%9F%BA%E7%A1%80%E4%B8%8EFastAPI%E5%85%A5%E9%97%A8)                                            | `/api/query`、StreamingResponse 和 SSE 基础                              | `15-api-streaming-basics`          |
| 16   | [查询接口实现与依赖组装](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/16-%E6%9F%A5%E8%AF%A2%E6%8E%A5%E5%8F%A3%E5%AE%9E%E7%8E%B0%E4%B8%8E%E4%BE%9D%E8%B5%96%E7%BB%84%E8%A3%85)                       | QueryService、依赖注入和应用生命周期资源管理                             | `16-api-query-service`             |
| 17   | [前后端联调与日志追踪](https://didilili.github.io/ai-agents-from-zero/#/%E5%AE%9E%E6%88%98%E9%A1%B9%E7%9B%AE-%E7%94%B5%E5%95%86%E9%97%AE%E6%95%B0/17-%E5%89%8D%E5%90%8E%E7%AB%AF%E8%81%94%E8%B0%83%E4%B8%8E%E6%97%A5%E5%BF%97%E8%BF%BD%E8%B8%AA)                                  | SSE 消息协议、前端展示、异常兜底和 request_id 日志追踪                   | `17-api-integration-logging`       |

可以用分支切换对照每一阶段的代码演进：

```bash
git checkout 04-structure-config
git checkout main
```

`main` 分支保留当前完整闭环版本。

> 本项目基于尚硅谷「大模型智能体掌柜问数」项目，并在此基础上整理完善。

## ⭐ Star History

![Star History Chart](https://api.star-history.com/image?repos=didilili/shopkeeper-agent&type=date&legend=top-left)
