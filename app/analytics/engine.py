"""
分析执行引擎（基于 langchain create_agent）

原来这里是一个手写的 while 循环（见 engine_manual.py），负责模型调用、
tool_calls 分发、ToolMessage 回填、上下文截断、步数预算。这些现在都是
`create_agent` + 官方中间件的职责：

    循环与工具分发     create_agent（底层是 langgraph 的 React 图）
    轮数上限           ModelCallLimitMiddleware
    工具调用上限       ToolCallLimitMiddleware
    模型失败重试       ModelRetryMiddleware

本文件只剩一件事：把 langgraph 的流翻译成前端认的 7 种事件
（start / step / tool / report / done / error）。

为什么不用 SummarizationMiddleware：它靠「再调一次模型写摘要」压缩历史，
会把这轮跑过的 SQL 细节摘要掉，而 SQL 正是事后复核结论的唯一依据；
产物本来就是「摘要进上下文、明细进 ArtifactStore」，上下文不会膨胀到需要它。
"""

from datetime import date
from typing import AsyncIterator

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    ToolCallLimitMiddleware,
    before_model,
)
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.analytics.config import AnalyticsConfig, analytics_config
from app.analytics.prompts import build_system_prompt
from app.analytics.tools import TOOL_SUBMIT_REPORT
from app.conf.app_config import app_config
from app.core.log import logger

# 单次模型调用的超时。之前用 SDK 默认的 600s，模型不响应时前端看起来就是「卡死」
LLM_TIMEOUT_SECONDS = 120
# 参数摘要的最大长度，只用于前端轨迹展示
ARGS_MAX_CHARS = 120
# 催收尾提醒的文案前缀，用来判断是否已经注入过
NUDGE_MARK = "【预算提醒】"
# 剩余几轮开始催收尾
NUDGE_BEFORE = 2


def build_llm(config: AnalyticsConfig):
    """分析链路使用的模型（该项目问数/分析都同用一个模型，实际情况分析复杂任务用大模型，问数单链查询可用小一点的模型，节省token）

    温度固定 0：分析要可复现，「同一个问题两次得出不同归因」是缺陷不是多样性。
    重试交给 ModelRetryMiddleware，这里关掉 SDK 自带的 retry，避免双重放大。
    """

    return init_chat_model(
        model=config.model_name or app_config.llm.model_name,
        model_provider="openai",
        base_url=app_config.llm.base_url,
        api_key=app_config.llm.api_key,
        temperature=0,
        timeout=LLM_TIMEOUT_SECONDS,
        max_retries=0,
    )


def build_budget_nudge(max_steps: int, warn_before: int = NUDGE_BEFORE):
    """剩余轮数不足时插一条硬提醒

    这是原来手写循环里「倒数第二轮催收尾」的等价物。ModelCallLimitMiddleware
    到限是直接结束图，不给模型补交结论的机会，所以必须在被掐断前把它拉回来。
    只注入一次：靠文案前缀判断，避免每轮都追加。
    """

    @before_model(name="budget_nudge")
    def nudge(state, runtime):
        messages = state.get("messages") or []
        used = sum(1 for message in messages if isinstance(message, AIMessage))
        remain = max_steps - used
        if remain > warn_before:
            return None
        if any(
            isinstance(message, HumanMessage)
            and str(message.content).startswith(NUDGE_MARK)
            for message in messages
        ):
            return None
        return {
            "messages": [
                HumanMessage(
                    content=(
                        f"{NUDGE_MARK}只剩 {remain} 轮。无论证据是否完整，"
                        "现在都必须调用 submit_report 提交结论，"
                        "把还没查清的部分写进 caveats。"
                    )
                )
            ]
        }

    return nudge


def build_agent(config: AnalyticsConfig, tools: list, today: date | None = None):
    """组装 agent：模型 + 工具 + 系统提示词 + 预算与重试中间件

    create_agent 底层封装langgraph,
    标准的 ReAct 图：model 节点调模型，tools 节点执行工具，
    条件边判断“还有 tool_calls 就转 tools，没有就结束”。tools 执行完连回 model，
    一圈就是 agent 循环。
    """

    return create_agent(
        model=build_llm(config),
        tools=tools,
        system_prompt=build_system_prompt(today, config.max_steps, config.max_tool_calls),
        # 中间件是每轮模型调用前都要过一次的钩子
        middleware=[
            # 催收尾要排在限流前面，否则可能来不及注入就被结束
            build_budget_nudge(config.max_steps),
            # 到限直接结束图，不抛异常：结束时没有报告，由引擎补一条 error 事件
            ModelCallLimitMiddleware(run_limit=config.max_steps, exit_behavior="end"),
            ToolCallLimitMiddleware(
                run_limit=config.max_tool_calls, exit_behavior="end"
            ),
            ModelRetryMiddleware(max_retries=1),
        ],
        name="analytics",
    )


def _brief_args(args: dict | None) -> str:
    """参数压成一行短文本：长内容（SQL 原文）截断，避免前端轨迹刷屏

    必须是字符串：前端直接把它渲染进轨迹，回传 dict 会让 React 报
    "Objects are not valid as a React child"，整页白屏。
    """

    parts: list[str] = []
    for key, value in (args or {}).items():
        text = value if isinstance(value, (int, float, bool)) else str(value)
        if isinstance(text, str) and len(text) > ARGS_MAX_CHARS:
            text = text[: ARGS_MAX_CHARS - 3] + "..."
        parts.append(f"{key}={text}")
    return "  ".join(parts)


async def run_analysis(
    question: str,
    tools: list,
    config: AnalyticsConfig | None = None,
    today: date | None = None,
    run_id: str = "",
) -> AsyncIterator[dict]:
    """跑一次分析，逐条产出事件

    事件类型与手写版完全一致，服务层和前端不用区分引擎实现：
        start / step / tool / report / done / error
    """

    config = config or analytics_config
    agent = build_agent(config, tools, today)

    yield {"type": "start", "run_id": run_id, "question": question}

    steps = 0
    tool_calls = 0
    report: dict | None = None
    # tool_call_id -> (name, args)：ToolMessage 回来时按 id 配对，恢复调用参数
    pending: dict[str, tuple[str, dict]] = {}

    try:
        async for chunk in agent.astream(
            {"messages": [HumanMessage(question)]},
            stream_mode="updates",
        ):
            for update in chunk.values():
                for message in (update or {}).get("messages") or []:
                    # 判断该消息是否是AIMessage
                    if isinstance(message, AIMessage):
                        # 一次模型调用 = 一轮，前端显示「第 N/12 轮」
                        steps += 1
                        yield {
                            "type": "step",
                            "index": steps,
                            "max_steps": config.max_steps,
                        }
                        for call in message.tool_calls or []:
                            pending[call.get("id") or ""] = (
                                call.get("name") or "",
                                call.get("args") or {},
                            )

                    # 判断该消息是否是ToolMessage
                    elif isinstance(message, ToolMessage):
                        tool_calls += 1
                        name, args = pending.pop(message.tool_call_id, ("", {}))
                        artifact = message.artifact or {}
                        ok = bool(artifact.get("ok", True))
                        yield {
                            "type": "tool",
                            "name": name or (message.name or ""),
                            "args": _brief_args(args),
                            "ok": ok,
                            "summary": str(message.content),
                            "artifact_id": artifact.get("artifact_id"),
                        }
                        if name == TOOL_SUBMIT_REPORT and ok:
                            report = artifact.get("report")

            # 报告已提交：后面的 tool_calls 不再执行，直接收尾
            if report:
                break

    except Exception as e:
        logger.exception(f"分析执行失败：{e}")
        yield {"type": "error", "message": f"模型调用失败：{e}"}
        return

    if report is None:
        # 模型自己停了，或者撞到中间件的轮数/调用数上限
        yield {
            "type": "error",
            "message": (
                f"分析未产出结论：{steps} 轮、{tool_calls} 次工具调用后"
                f"模型仍未调用 {TOOL_SUBMIT_REPORT}"
            ),
        }
        return

    yield {
        "type": "report",
        "data": report,
        "steps": steps,
        "tool_calls": tool_calls,
    }
    yield {
        "type": "done",
        "steps": steps,
        "tool_calls": tool_calls,
        "report_ok": True,
    }
