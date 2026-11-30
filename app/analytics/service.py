"""
分析服务

把「引擎产出的事件」翻译成「SSE 文本」，并负责一次请求的资源生命周期：
    建产物仓库 → 建工具执行器 → 跑引擎 → 落库（成功和失败都落）→ 运行摘要

为什么不复用 QueryService：
那条链路的核心是「一次 SQL 闭环」，它的 state、审计、会话落库都围绕单次查询设计。
这里只共享底层仓储与 sql_guard，落库也走同一张 chat_turn，但单独写自己的行：
mode=analysis + analysis 列存报告，sql_text / result / row_count 留空。

为什么失败也要落库：
一次分析可能跑两分钟然后超时或没拿到结论。这种轮次如果不写库，
用户在左侧列表里既看不到这次提问，刷新后也彻底消失。
留一条「本次分析未完成：原因」，比凭空消失好得多。
"""

import json
import uuid
from pathlib import Path

from app.analytics.agent_tools import build_tools
from app.analytics.artifacts import ArtifactStore
from app.analytics.config import AnalyticsConfig, analytics_config
from app.analytics.engine import run_analysis
from app.analytics.tools import ToolExecutor
from app.clients.mysql_client_manager import dw_mysql_client_manager
from app.core.log import logger
from app.entities.chat_turn import ChatTurn
from app.repositories.mysql.chat.chat_memory_mysql_repository import (
    ChatMemoryMySQLRepository,
)
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository

# 会话标题长度，与单链路 QueryService._make_title 保持一致
TITLE_LIMIT = 40


class AnalyticsService:
    """复杂分析的业务编排"""

    def __init__(
        self,
        config: AnalyticsConfig | None = None,
        chat_memory_repository: ChatMemoryMySQLRepository | None = None,
    ):
        self.config = config or analytics_config
        # 为 None 时不落库（CLI 直跑、单测），HTTP 入口始终会注入
        self.chat_memory_repository = chat_memory_repository

    async def analyze(self, question: str, session_id: str | None = None):
        """执行一次分析并产出 SSE 消息

        session_id 只用于把同一会话的轮次串起来，不做多轮记忆：
        分析结论依赖完整的数据探索过程，把上一轮的中间结论当上下文喂回去，
        很容易让第二轮沿着第一轮的错误假设往下走。历史记录只用于回放和排查。
        """

        # 前端没带 session_id 时自己生成，否则这一轮落不到任何会话上
        session_id = session_id or f"s-{uuid.uuid4().hex[:12]}"
        run_id = f"{session_id}-{uuid.uuid4().hex[:8]}"

        yield self._sse({"type": "session", "session_id": session_id, "run_id": run_id})
        yield self._sse(
            {
                "type": "mode",
                "mode": "analysis",
                "max_steps": self.config.max_steps,
            }
        )

        # 产物仓库：分析过程产生的文件，比如 SQL 和分析结果
        # 如果不持久化，分析过程就没了，用户只能重跑
        artifacts = ArtifactStore(
            run_id=run_id,
            base_dir=Path(self.config.artifact_dir)
            if self.config.persist_artifacts
            else None,
        )

        report: dict | None = None
        steps = 0
        tool_calls = 0
        error: str | None = None

        # 建工具执行器：分析过程中调用工具的上下文，比如查询数据库
        async with dw_mysql_client_manager.session_factory() as dw_session:
            executor = ToolExecutor(
                dw_mysql_repository=DWMySQLRepository(dw_session),
                artifacts=artifacts,
                max_rows=self.config.max_rows,
                sql_timeout_seconds=self.config.sql_timeout_seconds,
            )

            try:
                # 进引擎循环
                async for event in run_analysis(
                    question=question,
                    tools=build_tools(executor),
                    config=self.config,
                    run_id=run_id,
                ):
                    if event.get("type") == "report":
                        report = event.get("data")
                        steps = event.get("steps") or steps
                    if event.get("type") == "error":
                        error = event.get("message")
                    yield self._sse(event)
            except Exception as e:
                # 流已经开始了，异常只能包装成事件，不能改 HTTP 状态码
                logger.exception(f"分析执行失败：{e}")
                error = str(e)
                yield self._sse({"type": "error", "message": f"分析执行失败：{e}"})
            finally:
                tool_calls = executor.call_count

        # 落库放在结束事件之前：前端收流后会立刻刷新左侧列表，
        # 顺序反了就会出现「刚跑完，列表里还没有」的空窗
        await self._save_turn(
            session_id=session_id,
            question=question,
            report=report,
            steps=steps,
            tool_calls=tool_calls,
            run_id=run_id,
            artifacts=artifacts,
            error=error,
        )

        # 运行摘要：一次分析到底查了什么、结论是什么，日志里要能独立复盘
        logger.info(
            "analysis_done run_id={} question={} steps={} tools={} artifacts={} ok={} error={}".format(
                run_id,
                question[:80],
                steps,
                tool_calls,
                len(artifacts.items),
                bool(report),
                error or "",
            )
        )

        yield self._sse(
            {
                "type": "summary",
                "run_id": run_id,
                "steps": steps,
                "tool_calls": tool_calls,
                "artifacts": artifacts.list(),
                "has_report": bool(report),
            }
        )

    async def _save_turn(
        self,
        session_id: str,
        question: str,
        report: dict | None,
        steps: int,
        tool_calls: int,
        run_id: str,
        artifacts: ArtifactStore,
        error: str | None,
    ) -> None:
        """把这一轮分析写进 chat_turn，写入失败不影响用户已看到的结果

        sql_text / result / row_count 都留空：一次分析有十几条 SQL 和十几份结果集，
        塞进单值列没有意义，真正的明细在 artifacts 和 logs/analytics/<run_id>/ 里。
        """

        if self.chat_memory_repository is None:
            return

        slots: dict = {
            "run_id": run_id,
            "steps": steps,
            "tool_calls": tool_calls,
            # 只留编号与用途，完整结果集不进库，避免一行 JSON 撑到几 MB
            "artifacts": artifacts.list(),
        }
        if error:
            slots["error"] = error

        try:
            seq = await self.chat_memory_repository.next_seq(session_id)
            turn = ChatTurn(
                session_id=session_id,
                seq=seq,
                user_query=question,
                # 分析不做改写，原样存下来；下一轮也不会读它当上下文
                rewritten_query=question,
                slots=slots,
                mode="analysis",
                # 报告里可能出现 Decimal 之类的非 JSON 类型，统一兜一次
                analysis=_jsonable(report) if report else None,
            )
            await self.chat_memory_repository.append_turn(
                turn, session_title=question.strip()[:TITLE_LIMIT] or "未命名会话"
            )
        except Exception as e:
            # 落库失败只影响历史回放，用户已经拿到结论了
            logger.exception(f"保存分析记录失败：{e}")

    @staticmethod
    def _sse(payload: dict) -> str:
        """与单链路保持同一种 SSE 包装，前端可以复用同一套解析逻辑"""

        return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _jsonable(value: object) -> object:
    """借一次 JSON 往返把 Decimal/日期转成基础类型，保证能写进 JSON 列"""

    return json.loads(json.dumps(value, ensure_ascii=False, default=str))
