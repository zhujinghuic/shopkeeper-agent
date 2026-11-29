"""
MCP 工具定义

把项目已有的能力暴露成标准 MCP 工具，供 Claude Desktop、Cursor 这类宿主调用。

设计上只做协议适配，不复制业务链路：
- ask_data 内部仍然是 QueryService → LangGraph，多轮、改写、澄清、SQL 安全校验、
  审计落库全部照常生效，外部调用方拿到的和前端问数是一致的产物
- get_metric 直接读元数据里的指标口径，和问数链路共用同一个仓储

两个工具都返回扁平 dict，不抛异常：MCP tool 抛异常时，客户端只能看到一句
"tool failed"，模型无从判断该换个问法还是这个库确实没有对应数据。
"""

import json
from contextlib import asynccontextmanager

from mcp.server.mcpserver import MCPServer

from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import (
    chat_mysql_client_manager,
    dw_mysql_client_manager,
    meta_mysql_client_manager,
)
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.core.log import logger
from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.mysql.chat.chat_memory_mysql_repository import (
    ChatMemoryMySQLRepository,
)
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository
from app.repositories.mysql.meta.meta_mysql_repository import MetaMySQLRepository
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository
from app.services.metric_service import MetricService
from app.services.query_service import QueryService

# 返回给调用方的最大行数。MCP 调用方通常是另一个 LLM，几十行以上只是噪音，
# 也会白白占掉它的上下文，所以这里比前端展示更早截断，并显式告诉它被截了。
MAX_ROWS = 50
MAX_METRICS = 20


@asynccontextmanager
async def lifespan(server: MCPServer):
    """长驻进程的生命周期：启动建连接，退出统一释放

    和 FastAPI 的 lifespan 顺序保持一致。MCP Server 是被宿主拉起的独立进程，
    没有请求级初始化，所以这些客户端必须在这里建一次并复用。
    """

    qdrant_client_manager.init()
    embedding_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()
    chat_mysql_client_manager.init()
    logger.info("MCP Server 启动，外部客户端初始化完成")

    try:
        yield
    finally:
        await qdrant_client_manager.close()
        await es_client_manager.close()
        await meta_mysql_client_manager.close()
        await dw_mysql_client_manager.close()
        await chat_mysql_client_manager.close()
        logger.info("MCP Server 关闭，外部客户端已释放")


server = MCPServer(
    name="shopkeeper-agent",
    title="电商问数助手",
    version="0.1.0",
    instructions=(
        "面向电商数仓的自然语言问数能力，只支持只读查询。\n"
        "用法：先用 ask_data 提问；返回 status=clarify 时把问题补充清楚再问一次，"
        "返回 status=rejected 表示该请求超出只读范围，不要改写后重试；"
        "需要确认指标口径时调用 get_metric。\n"
        "多轮追问时把上一次返回的 session_id 传回来，否则每轮都是独立会话。"
    ),
    lifespan=lifespan,
)


@asynccontextmanager
async def _open_query_service():
    """每次工具调用开一组 session，粒度和 HTTP 请求一致

    不能把 AsyncSession 提到 lifespan 里共享：SQLAlchemy 的 Session 不是并发安全的，
    宿主可能连续触发多次调用。
    """

    async with (
        meta_mysql_client_manager.session_factory() as meta_session,
        dw_mysql_client_manager.session_factory() as dw_session,
        chat_mysql_client_manager.session_factory() as chat_session,
    ):
        yield QueryService(
            meta_mysql_repository=MetaMySQLRepository(meta_session),
            embedding_client=embedding_client_manager.client,
            dw_mysql_repository=DWMySQLRepository(dw_session),
            column_qdrant_repository=ColumnQdrantRepository(
                qdrant_client_manager.client
            ),
            metric_qdrant_repository=MetricQdrantRepository(
                qdrant_client_manager.client
            ),
            value_es_repository=ValueESRepository(es_client_manager.client),
            chat_memory_repository=ChatMemoryMySQLRepository(chat_session),
        )


@server.tool()
async def ask_data(question: str, session_id: str | None = None) -> dict:
    """用中文提问电商数据，返回生成的 SQL 和查询结果。

    Args:
        question: 业务问题，例如「统计华北地区 2025 年的销售总额」
        session_id: 多轮追问时传上一轮返回的 session_id；单轮提问留空即可
    """

    events: list[dict] = []
    async with _open_query_service() as query_service:
        # QueryService 产出的是 SSE 文本（data: {...}），这里拆回事件对象。
        # json.dumps 不会在字符串里插入真实换行，所以一个 chunk 就是一个完整事件。
        async for chunk in query_service.query(question, session_id):
            text = chunk.strip()
            if not text.startswith("data:"):
                continue
            try:
                events.append(json.loads(text[len("data:") :].strip()))
            except json.JSONDecodeError:
                logger.warning(f"无法解析的 SSE 事件：{text[:120]}")
                continue

    return _compose_result(question, events)


@server.tool()
async def get_metric(name: str = "") -> dict:
    """查询指标口径：返回指标名称、计算说明、别名和依赖字段。

    Args:
        name: 指标名称或别名（如 GMV、客单价）；留空返回全部指标
    """

    async with meta_mysql_client_manager.session_factory() as meta_session:
        metric_service = MetricService(MetaMySQLRepository(meta_session))
        metrics = await metric_service.search(name, MAX_METRICS)

    return {
        "keyword": name,
        "count": len(metrics),
        "metrics": metrics,
        "message": None if metrics else f"没有找到与「{name}」相关的指标",
    }


def _compose_result(question: str, events: list[dict]) -> dict:
    """把一次问数的事件流收敛成一个结果对象

    状态优先级：报错 > 拒绝 > 澄清 > 有数据 > 空结果。
    这几种事件在一次执行里互斥，前三种都不产出结果集，所以按序判断即可。
    """

    session_id = ""
    rewritten_question = ""
    sql = ""
    rows: list = []
    error_message = ""
    reject_message = ""
    clarify_message = ""

    for event in events:
        kind = event.get("type")
        if kind == "session":
            session_id = event.get("session_id") or ""
        elif kind == "rewrite":
            rewritten_question = event.get("query") or ""
        elif kind == "result":
            sql = event.get("sql") or ""
            data = event.get("data")
            if isinstance(data, list):
                rows = data
        elif kind == "error":
            error_message = event.get("message") or ""
        elif kind == "reject":
            reject_message = event.get("reason") or ""
        elif kind == "clarify":
            clarify_message = event.get("question") or ""

    if error_message:
        status, message = "error", error_message
    elif reject_message:
        status, message = "rejected", reject_message
    elif clarify_message:
        status, message = "clarify", clarify_message
    elif rows:
        status, message = "ok", f"查询成功，返回 {len(rows)} 行"
    elif sql:
        status, message = "empty", "查询执行成功，但没有匹配的数据"
    else:
        status, message = "error", "流程已结束，但没有得到 SQL 或结果"

    return {
        "status": status,
        "question": question,
        "rewritten_question": rewritten_question or None,
        "session_id": session_id or None,
        "sql": sql or None,
        "columns": list(rows[0].keys()) if rows and isinstance(rows[0], dict) else [],
        "row_count": len(rows),
        "rows": rows[:MAX_ROWS],
        "truncated": len(rows) > MAX_ROWS,
        "message": message,
    }
