"""
问数统一入口

一个接口、两种模式，模式由用户在前端选择，后端不做任何猜测：
    POST /api/ask  { query, session_id, mode }
    mode=query     单链路问数：改写 → 召回 → 生成 SQL → 校验 → 执行
    mode=analysis  多步分析：确认前提 → 维度分解 → 下钻 → 结论报告

不再提供 /api/analyze：那只是 /api/ask 加上 mode=analysis 的另一种写法，
两个入口必然演变成两套行为（落库、事件、错误处理各不一样），没有存在价值。

老入口 /api/query 保持不变，前端把模式切回 query、或者删掉 analytics 包，
就完全回到加入分析之前的状态。
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from starlette.responses import StreamingResponse

from app.analytics.service import AnalyticsService
from app.api.dependencies import get_chat_memory_repository, get_query_service
from app.repositories.mysql.chat.chat_memory_mysql_repository import (
    ChatMemoryMySQLRepository,
)
from app.services.query_service import QueryService

analytics_router = APIRouter()


class AskSchema(BaseModel):
    """统一入口的请求体

    mode 是显式语义、默认 query：
        前端给用户一个「问数 / 分析」开关，选了分析才传 analysis；
        不传就走单链路，所以任何没升级的调用方行为都不变。
    """

    query: str
    session_id: str | None = Field(default=None, max_length=64)
    mode: Literal["query", "analysis"] = "query"


def get_analytics_service(
    chat_memory_repository: Annotated[
        ChatMemoryMySQLRepository, Depends(get_chat_memory_repository)
    ],
) -> AnalyticsService:
    """分析服务无状态，按请求创建；会话仓储用于把每轮分析落进 chat_turn

    与 QueryService 共用同一个请求级仓储实例：FastAPI 对相同依赖做缓存，
    两条链路不会各自开一条 chat 库连接。
    """

    return AnalyticsService(chat_memory_repository=chat_memory_repository)


@analytics_router.post("/api/ask")
async def ask_handler(
    payload: AskSchema,
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    query_service: Annotated[QueryService, Depends(get_query_service)],
):
    """按调用方显式指定的模式分发，两条路返回同一种 SSE 包装"""

    if payload.mode == "analysis":
        return StreamingResponse(
            service.analyze(payload.query, payload.session_id),
            media_type="text/event-stream",
        )

    return StreamingResponse(
        query_service.query(payload.query, payload.session_id),
        media_type="text/event-stream",
    )
