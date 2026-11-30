"""
把 6 个分析工具包成 langchain 的 tool

业务实现一行不动，仍然在 ToolExecutor 里（`tools.py`），这里只负责：
    1. 用函数签名 + docstring 生成工具 schema，不再手写 JSON Schema；
    2. 用 response_format="content_and_artifact" 把「给模型看的文本」和
       「给事件流/产物仓库用的结构化结果」分开，payload 不占模型上下文。

模型看到的仍然是 summary（外加产物编号，因为报告里的 evidence 要引用它）；
ok / payload / artifact_id 走 artifact 通道，由引擎取出来发事件。
"""

from typing import Annotated

from langchain_core.tools import tool

from app.analytics.tools import (
    TOOL_COMPARE_PERIODS,
    TOOL_DATA_COVERAGE,
    TOOL_DESCRIBE_TABLES,
    TOOL_LIST_METRICS,
    TOOL_RUN_SQL,
    TOOL_SUBMIT_REPORT,
    ToolExecutor,
    ToolOutcome,
)

# 模型一次最多看几张表，和原 schema 的说明保持一致
MAX_TABLES = 4


def _pack(outcome: ToolOutcome) -> tuple[str, dict]:
    """ToolOutcome 拆成 (模型可见文本, 结构化附件)"""

    text = outcome.summary
    if outcome.artifact_id and outcome.artifact_id not in text:
        # 编号必须让模型看到：报告 evidence 要写 artifact_id 才能回溯。
        # compare_periods / run_sql 的摘要里已经带了「产物编号」，避免重复追加
        text = f"{text}\n\n[artifact_id: {outcome.artifact_id}]"
    return text, {
        "ok": outcome.ok,
        "artifact_id": outcome.artifact_id,
        "payload": outcome.payload,
    }


def build_tools(executor: ToolExecutor) -> list:
    """按请求构造工具列表

    工具函数闭包捕获 executor，所以每次分析都是独立的一套，
    并发请求之间不会共享数据库会话或产物仓库。
    """

    @tool(TOOL_LIST_METRICS, response_format="content_and_artifact")
    async def list_metrics() -> tuple[str, dict]:
        """列出可用指标、单位、口径，以及每个指标支持按哪些维度拆分。写任何对比前先看它。"""
        return _pack(await executor.call(TOOL_LIST_METRICS, {}))

    @tool(TOOL_DATA_COVERAGE, response_format="content_and_artifact")
    async def data_coverage() -> tuple[str, dict]:
        """查看各事实表的数据覆盖区间与行数。判断「同比」是否可比、某个时段有没有数据，必须先调它。"""
        return _pack(await executor.call(TOOL_DATA_COVERAGE, {}))

    @tool(TOOL_DESCRIBE_TABLES, response_format="content_and_artifact")
    async def describe_tables(
        tables: Annotated[
            list[str],
            "表名数组，例如 [\"fact_reconciliation\", \"dim_shop\"]，每次最多四张",
        ],
    ) -> tuple[str, dict]:
        """查看指定表的字段名与类型。写 run_sql 前不确定字段名时先调它。"""
        if len(tables) > MAX_TABLES:
            return _pack(
                ToolOutcome(False, f"一次最多查 {MAX_TABLES} 张表，当前 {len(tables)} 张")
            )
        return _pack(await executor.call(TOOL_DESCRIBE_TABLES, {"tables": tables}))

    @tool(TOOL_COMPARE_PERIODS, response_format="content_and_artifact")
    async def compare_periods(
        metric: Annotated[str, "指标名，必须是 list_metrics 返回的名字"],
        period_a: Annotated[str, "基准期，格式 2025 / 2025-01 / 2025-01-31"],
        period_b: Annotated[str, "对比期，格式同上；差额按 value_b - value_a 计算"],
        purpose: Annotated[str, "这次查询要验证的假设，一句话"],
        dimension: Annotated[str, "可选，按哪个维度拆分，不传则只返回总量"] = "",
        filters: Annotated[
            list[dict] | None,
            "可选，过滤条件数组，元素形如 {\"dimension\": \"region\", \"op\": \"=\", \"value\": \"华东\"}",
        ] = None,
    ) -> tuple[str, dict]:
        """对比两个时段的指标，可按一个维度拆分，返回总差额、各取值贡献度，并自动做「各维度差额之和 = 总差额」的可加和校验。归因分析的主力工具。"""
        return _pack(
            await executor.call(
                TOOL_COMPARE_PERIODS,
                {
                    "metric": metric,
                    "period_a": period_a,
                    "period_b": period_b,
                    "purpose": purpose,
                    "dimension": dimension,
                    "filters": filters or [],
                },
            )
        )

    @tool(TOOL_RUN_SQL, response_format="content_and_artifact")
    async def run_sql(
        sql: Annotated[str, "单条 SELECT 语句"],
        purpose: Annotated[str, "这条 SQL 要回答什么"],
    ) -> tuple[str, dict]:
        """执行一条只读 SELECT 做补充探索。只能查 dw 库的已知表，单条语句，自动补 LIMIT。结果超过返回上限时会落成产物，只回摘要。"""
        return _pack(await executor.call(TOOL_RUN_SQL, {"sql": sql, "purpose": purpose}))

    @tool(TOOL_SUBMIT_REPORT, response_format="content_and_artifact")
    async def submit_report(
        conclusion: Annotated[str, "结论，写清变化多少、主要来自哪里"],
        premise_holds: Annotated[bool, "用户描述的现象是否被数据证实；不成立时传 false"],
        evidence: Annotated[
            list[dict],
            "证据数组，每条形如 {\"finding\": \"...\", \"value\": \"...\", \"artifact_id\": \"a01\"}，至少两条",
        ],
        premise_note: Annotated[str, "前提不成立时的说明：实际数据是什么样"] = "",
        drivers: Annotated[
            list[dict] | None,
            "主因数组，元素形如 {\"factor\": \"...\", \"contribution\": \"...\", \"evidence_ref\": \"a01\"}",
        ] = None,
        suggestions: Annotated[list[str] | None, "改善建议，可选"] = None,
        caveats: Annotated[list[str] | None, "数据局限，没查清的部分写这里"] = None,
    ) -> tuple[str, dict]:
        """提交最终分析结论。调用它就结束本次分析，结构不合格会被打回重写。evidence 每条都要能指回某次工具调用（artifact_id 或 tool）。"""
        outcome = await executor.call(
            TOOL_SUBMIT_REPORT,
            {
                "conclusion": conclusion,
                "premise_holds": premise_holds,
                "premise_note": premise_note,
                "evidence": evidence,
                "drivers": drivers or [],
                "suggestions": suggestions or [],
                "caveats": caveats or [],
            },
        )
        text, artifact = _pack(outcome)
        # 报告本身通过 artifact 交给引擎，引擎据此发 report 事件并收尾
        if outcome.ok and executor.report:
            artifact["report"] = executor.report
        return text, artifact

    return [
        list_metrics,
        data_coverage,
        describe_tables,
        compare_periods,
        run_sql,
        submit_report,
    ]
