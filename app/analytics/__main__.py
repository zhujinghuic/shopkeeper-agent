"""
分析链路本地调试入口

不启服务、不经过 HTTP，直接把问题跑一遍并把事件打出来。
调提示词和工具时比 curl 一遍 SSE 快得多。

用法：
    uv run python -m app.analytics "分析为什么今年华东地区的利润不如去年"
    uv run python -m app.analytics --steps 14 "为什么流失人群这么多"
"""

import argparse
import asyncio
import json
import sys

from app.analytics.agent_tools import build_tools
from app.analytics.artifacts import ArtifactStore
from app.analytics.config import analytics_config
from app.analytics.engine import run_analysis
from app.analytics.tools import ToolExecutor
from app.clients.mysql_client_manager import dw_mysql_client_manager
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository


def _summarize(event: dict) -> str:
    """把事件压成一行文本，CLI 调试用"""

    kind = event.get("type")
    if kind == "tool":
        flag = "ok" if event.get("ok") else "fail"
        return f"[tool:{flag}] {event.get('name')} → {str(event.get('summary'))[:200]}"
    if kind == "report":
        data = event.get("data") or {}
        return f"[report] {str(data.get('conclusion'))[:200]}"
    return f"[{kind}] {json.dumps({k: v for k, v in event.items() if k != 'type'}, ensure_ascii=False, default=str)[:300]}"


async def main(question: str, max_steps: int | None) -> int:
    config = analytics_config
    if max_steps:
        config.max_steps = max_steps

    # CLI 不走 FastAPI 的 lifespan，客户端要自己初始化与关闭
    dw_mysql_client_manager.init()
    artifacts = ArtifactStore(run_id="cli")
    exit_code = 0

    try:
        async with dw_mysql_client_manager.session_factory() as session:
            executor = ToolExecutor(
                dw_mysql_repository=DWMySQLRepository(session),
                artifacts=artifacts,
                max_rows=config.max_rows,
                sql_timeout_seconds=config.sql_timeout_seconds,
            )

            async for event in run_analysis(
                question, build_tools(executor), config=config, run_id="cli"
            ):
                print(_summarize(event))
                if event.get("type") == "report":
                    print("\n===== 报告 =====")
                    print(_render_report(event.get("data") or {}))
                if event.get("type") == "error":
                    exit_code = 1
    finally:
        await dw_mysql_client_manager.close()

    return exit_code


def _render_report(report: dict) -> str:
    """报告的终端展示：结论 → 主要原因 → 证据 → 建议 → 局限"""

    lines = [str(report.get("conclusion") or "(无结论)")]
    if report.get("premise_holds") is False:
        lines.append(f"前提不成立：{report.get('premise_note') or ''}")

    drivers = report.get("drivers") or []
    if drivers:
        lines.append("\n主要原因：")
        for item in drivers:
            lines.append(
                f"  - {item.get('factor')}（{item.get('contribution') or '未量化'}）"
            )

    evidence = report.get("evidence") or []
    if evidence:
        lines.append("\n证据：")
        for item in evidence:
            ref = item.get("artifact_id") or item.get("tool") or "-"
            lines.append(f"  - [{ref}] {item.get('finding')}")

    suggestions = report.get("suggestions") or []
    if suggestions:
        lines.append("\n建议：")
        for item in suggestions:
            lines.append(f"  - {item}")

    caveats = report.get("caveats") or []
    if caveats:
        lines.append("\n数据局限：")
        for item in caveats:
            lines.append(f"  - {item}")

    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="复杂分析链路命令行调试")
    parser.add_argument("question", help="分析问题")
    parser.add_argument("--steps", type=int, default=None, help="覆盖最大轮数")
    args = parser.parse_args()

    sys.exit(asyncio.run(main(args.question, args.steps)))
