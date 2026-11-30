"""
分析工具集

模型能做的事被这六个工具框死：
    list_metrics     看有哪些指标、能按什么维度拆
    data_coverage    先确认数据覆盖到哪天，避免拿不存在的期间算同比
    describe_tables  查指定表的字段名与类型
    compare_periods  两期按维度对比，返回差额、贡献度、可加和校验（归因主力）
    run_sql          兜底的自由探索查询，仍然走 sql_guard + 表白名单
    submit_report    提交结论，结构不合格会被打回重写

执行逻辑在这里；暴露给模型的 schema 由 agent_tools.py 里的 @tool 从函数签名生成。
所有工具都是只读的：没有 INSERT/UPDATE，没有跨库，没有 DDL。
"""

import json
from dataclasses import dataclass

from app.analytics.artifacts import ArtifactStore
from app.analytics.attribution import check_report, decompose
from app.analytics.registry import (
    ALLOWED_TABLES,
    DATE_COLUMN,
    DW_DATABASE,
    FACT_TABLES,
    METRICS,
    get_metric,
    normalize_period,
    render_catalog,
    supported_dimensions,
)
from app.analytics.sql_builder import build_compare_sql
from app.core.log import logger
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository

# 工具名常量，引擎和事件都用它，避免字符串各写一份
TOOL_LIST_METRICS = "list_metrics"
TOOL_DATA_COVERAGE = "data_coverage"
TOOL_DESCRIBE_TABLES = "describe_tables"
TOOL_COMPARE_PERIODS = "compare_periods"
TOOL_RUN_SQL = "run_sql"
TOOL_SUBMIT_REPORT = "submit_report"


@dataclass
class ToolOutcome:
    """一次工具调用的结果

    summary 是给模型看的那一小段文本（进上下文），
    payload 是给事件流和产物仓库用的结构化结果。
    """

    ok: bool
    summary: str
    payload: dict | None = None
    artifact_id: str | None = None

    def as_tool_message(self) -> str:
        """序列化成 ToolMessage 的内容，控制在模型可读的长度内"""

        body = {"ok": self.ok, "summary": self.summary}
        if self.artifact_id:
            body["artifact_id"] = self.artifact_id
        return json.dumps(body, ensure_ascii=False, default=str)


class ToolExecutor:
    """工具执行器

    持有本次分析所需的仓储与产物仓库，是一个请求级对象；
    不存跨请求状态，避免并发分析互相污染。
    """

    def __init__(
        self,
        dw_mysql_repository: DWMySQLRepository,
        artifacts: ArtifactStore,
        max_rows: int = 50,
        sql_timeout_seconds: float = 30.0,
    ):
        self.dw_mysql_repository = dw_mysql_repository
        self.artifacts = artifacts
        self.max_rows = max_rows
        self.sql_timeout_seconds = sql_timeout_seconds
        # 已提交的报告在这里落地，引擎读完就可以结束
        self.report: dict | None = None
        # 工具调用计数，submit_report 校验时要看有没有真的查过数
        self.call_count = 0

    '''
    归因分析的能力集合，可扩展
    模型看问题自行挑选，不一定每个问题都用上
    '''
    async def call(self, name: str, args: dict) -> ToolOutcome:
        """按名字分发；未知工具直接报错，不做兜底猜测"""

        self.call_count += 1
        handlers = {
            TOOL_LIST_METRICS: self._list_metrics,
            TOOL_DATA_COVERAGE: self._data_coverage,
            TOOL_DESCRIBE_TABLES: self._describe_tables,
            TOOL_COMPARE_PERIODS: self._compare_periods,
            TOOL_RUN_SQL: self._run_sql,
            TOOL_SUBMIT_REPORT: self._submit_report,
        }
        handler = handlers.get(name)
        if handler is None:
            return ToolOutcome(False, f"未知工具：{name}，可用：{'、'.join(handlers)}")
        try:
            return await handler(args or {})
        except ValueError as e:
            # 参数问题是模型最容易犯的错，原样回去让它自己改
            return ToolOutcome(False, f"参数错误：{e}")
        except Exception as e:
            logger.exception(f"分析工具 {name} 执行失败：{e}")
            return ToolOutcome(False, f"工具执行失败：{e}")

    async def _list_metrics(self, args: dict) -> ToolOutcome:
        catalog = render_catalog()
        return ToolOutcome(True, catalog)

    async def _data_coverage(self, args: dict) -> ToolOutcome:
        """查每张事实表的日期区间与行数

        直接读 information_schema 拿不到业务口径的区间，所以逐表聚合；
        表不多（6 张有日期键的事实），一次 sum 的成本可以忽略。

        表清单来自 conf/meta_config.yaml（FACT_TABLES），不再手写：
        加一张带 DATE_COLUMN 的事实表，这里自动就会查到它。
        逐表串行是因为共用一个 AsyncSession，不能并发发查询。
        """

        lines = [f"事实表覆盖区间（{DATE_COLUMN} 为 yyyymmdd 整数）："]
        payload: dict[str, dict] = {}
        for fact in FACT_TABLES:
            rows = await self.dw_mysql_repository.run(
                f"SELECT MIN({DATE_COLUMN}) AS min_id, MAX({DATE_COLUMN}) AS max_id, "
                f"COUNT(*) AS rows_count FROM {DW_DATABASE}.{fact} LIMIT 1"
            )
            row = rows[0] if rows else {}
            payload[fact] = row
            lines.append(
                f"- {fact}：{row.get('min_id')} ~ {row.get('max_id')}，"
                f"{row.get('rows_count')} 行"
            )
        lines.append(
            "提示：同比要用「同期可比区间」。若某一期只有部分月份数据，"
            "全量对全量会得出错误结论。"
        )
        return ToolOutcome(True, "\n".join(lines), payload={"coverage": payload})

    async def _describe_tables(self, args: dict) -> ToolOutcome:
        """返回表的字段名与类型

        字段名让模型自己问，而不是全量塞进提示词：22 张表 159 个字段写进系统提示词，
        每次请求都要为它付费，而且大部分字段与当前问题无关。
        """

        tables = args.get("tables") or []
        if not isinstance(tables, list) or not tables:
            return ToolOutcome(False, "tables 需要是非空数组，例如 [\"fact_reconciliation\"]")

        names = [str(name).strip() for name in tables][:4]
        unknown = [name for name in names if name not in ALLOWED_TABLES]
        if unknown:
            return ToolOutcome(
                False,
                f"未知表：{'、'.join(unknown)}；可用表见系统提示词里的表清单",
            )

        lines: list[str] = []
        for name in names:
            try:
                columns = await self.dw_mysql_repository.get_column_types(
                    f"{DW_DATABASE}.{name}"
                )
            except Exception as e:
                lines.append(f"{name}: 读取失败（{e}）")
                continue
            rendered = "、".join(
                f"{column} {column_type}" for column, column_type in columns.items()
            )
            lines.append(f"{name}: {rendered}")

        return ToolOutcome(True, "\n".join(lines))

    async def _compare_periods(self, args: dict) -> ToolOutcome:

        metric_name = str(args.get("metric") or "")
        metric = get_metric(metric_name)
        if metric is None:
            return ToolOutcome(
                False,
                f"没有指标「{metric_name}」，可用指标：{'、'.join(METRICS)}",
            )

        period_a = str(args.get("period_a") or "")
        period_b = str(args.get("period_b") or "")
        dimension = args.get("dimension") or None
        filters = args.get("filters") or None
        purpose = str(args.get("purpose") or "")

        if dimension and dimension not in supported_dimensions(metric):
            return ToolOutcome(
                False,
                f"指标「{metric.name}」不支持维度「{dimension}」，"
                f"可选：{'、'.join(supported_dimensions(metric))}",
            )

        sql = build_compare_sql(
            metric,
            period_a,
            period_b,
            dimension=dimension,
            filters=filters,
            limit=self.max_rows,
        )

        rows = await self._execute(sql)
        # 期间覆盖面必须一起看：今年只过两个月、去年是整年时，总量必然「下滑」，
        # 这是口径问题不是经营问题。交给 attribution 去算月均并给告警
        months_a = await self._coverage_months(metric.fact, period_a)
        months_b = await self._coverage_months(metric.fact, period_b)

        decomposition = decompose(
            rows,
            metric_name=metric.name,
            metric_unit=metric.unit,
            period_a=period_a,
            period_b=period_b,
            dimension=dimension,
            additive=metric.additive,
            months_a=months_a,
            months_b=months_b,
        )
        payload = decomposition.as_dict()
        artifact = self.artifacts.add(
            kind="compare_periods",
            payload=payload,
            sql=sql,
            purpose=purpose,
            row_count=len(rows),
        )

        return ToolOutcome(
            True,
            _format_decomposition(decomposition, artifact.artifact_id, metric.unit),
            payload={**payload, "artifact_id": artifact.artifact_id, "sql": sql},
            artifact_id=artifact.artifact_id,
        )

    async def _run_sql(self, args: dict) -> ToolOutcome:
        """自由探索 SQL：白名单 + 守卫 + 产物落盘"""

        from app.agent.sql_guard import guard_plan, guard_sql

        sql = str(args.get("sql") or "").strip()
        purpose = str(args.get("purpose") or "")
        if not sql:
            return ToolOutcome(False, "sql 不能为空")

        guard = guard_sql(sql, ALLOWED_TABLES)
        if not guard.allowed:
            return ToolOutcome(
                False,
                f"SQL 被安全策略拦截（{guard.rule}）：{guard.reason}",
            )

        try:
            plan = await self.dw_mysql_repository.explain(guard.sql)
        except Exception as e:
            return ToolOutcome(False, f"SQL 无法解析或执行：{e}")

        cost = guard_plan(plan, guard.sql)
        if not cost.allowed:
            return ToolOutcome(
                False, f"SQL 扫描量超限（{cost.rule}）：{cost.reason}"
            )

        rows = await self._execute(guard.sql)
        artifact = self.artifacts.add(
            kind="run_sql",
            payload=rows,
            sql=guard.sql,
            purpose=purpose,
            row_count=len(rows),
        )
        return ToolOutcome(
            True,
            _format_rows(rows, artifact.artifact_id, self.max_rows),
            payload={
                "rows": rows[: self.max_rows],
                "row_count": len(rows),
                "artifact_id": artifact.artifact_id,
                "sql": guard.sql,
            },
            artifact_id=artifact.artifact_id,
        )

    async def _submit_report(self, args: dict) -> ToolOutcome:
        """接收结论并做结构校验，不合格直接打回"""

        check = check_report(args, self.call_count)
        if not check.ok:
            return ToolOutcome(
                False,
                "报告未通过校验，请补齐后重新提交：\n- " + "\n- ".join(check.problems),
            )

        self.report = dict(args)
        # 摘要里带上前提结论，前端和日志都能一眼看到这次分析是「证实」还是「推翻」
        premise = "前提成立" if args.get("premise_holds") else "前提不成立"
        return ToolOutcome(
            True,
            f"报告已接收（{premise}），本次分析结束。",
            payload={"report": self.report},
        )

    async def _execute(self, sql: str) -> list[dict]:
        """统一出口：所有 SQL 都在这里执行，超时与行数上限也只在这里管"""

        return await self.dw_mysql_repository.run(
            sql, timeout_seconds=self.sql_timeout_seconds
        )

    async def _coverage_months(self, fact: str, period: str) -> int | None:
        """某一期在这张事实表里实际有几个月的数据

        用于识别「期间不等长」。查的是 distinct 年月，不是日历月数：
        日历上 2026 年有 12 个月，数据里只有 1 个月，差别就在这里。
        """

        try:
            start, end = normalize_period(period)
        except ValueError:
            return None
        sql = (
            f"SELECT COUNT(DISTINCT LEFT({DATE_COLUMN}, 6)) AS months "
            f"FROM {DW_DATABASE}.{fact} WHERE {DATE_COLUMN} BETWEEN {start} AND {end} LIMIT 1"
        )
        rows = await self._execute(sql)
        months = rows[0].get("months") if rows else None
        return int(months) if months is not None else None


def _fmt(value: float | None, unit: str = "") -> str:
    """数值展示：某一期没有数据时不能直接 format，否则 f-string 会抛 NoneType"""

    if value is None:
        return "无数据"
    return f"{value:,.2f}{unit}"


def _format_decomposition(decomposition, artifact_id: str, unit: str) -> str:
    """把分解结果压成模型能直接读的短文本

    只给前 5 个贡献项：再往后的小项对结论没有影响，反而占上下文。
    校验结论必须显式写出来——模型看到「校验未通过」才会去怀疑自己的口径。
    """

    lines = [
        f"指标：{decomposition.metric}（{unit}）",
        f"期间：{decomposition.period_a} → {decomposition.period_b}",
        f"总量：{_fmt(decomposition.value_a)} → {_fmt(decomposition.value_b)}，"
        f"差额 {decomposition.total_diff:+,.2f}",
    ]
    # 两期有数据的月份数都拿得到时，月均一定要给：它是判断真假下滑最直接的证据
    if decomposition.avg_a is not None and decomposition.avg_b is not None:
        lines.append(
            f"月均：{_fmt(decomposition.avg_a)} → {_fmt(decomposition.avg_b)}"
            f"（基准期 {decomposition.months_a} 个月 / 对比期 {decomposition.months_b} 个月）"
        )
    lines.append(f"产物编号：{artifact_id}（引用证据时填它）")

    if decomposition.dimension:
        lines.append(f"按 {decomposition.dimension} 拆分（贡献从大到小）：")
        for item in decomposition.contributions[:5]:
            lines.append(
                f"  - {item.dim_value}：{_fmt(item.value_a)} → {_fmt(item.value_b)}，"
                f"差额 {item.diff:+,.2f}（占变动 {item.share:.1%}）"
            )
        if decomposition.additive_checked is not None:
            lines.append(
                "可加和校验："
                + ("通过" if decomposition.additive_checked else "未通过")
                + f"（各项之和 {_fmt(decomposition.contributions_sum)}）"
            )

    for warning in decomposition.warnings:
        lines.append(f"注意：{warning}")

    return "\n".join(lines)


def _format_rows(rows: list[dict], artifact_id: str, max_rows: int) -> str:
    """把结果集压成摘要：列名 + 前几行 + 行数"""

    if not rows:
        return f"查询无结果。产物编号：{artifact_id}"

    columns = list(rows[0].keys())
    preview = rows[: min(5, max_rows)]
    lines = [
        f"返回 {len(rows)} 行，列：{'、'.join(columns)}（完整结果见产物 {artifact_id}）",
        "前几行：",
    ]
    for row in preview:
        lines.append("  " + json.dumps(row, ensure_ascii=False, default=str))
    return "\n".join(lines)


def period_hint(today: str = "2026-11-30") -> str:
    """给模型的时间参考，避免它把「今年」算成训练数据里的年份"""

    return (
        f"今天是 {today}。用户说「今年」指 2026 年，「去年」指 2025 年；"
        "但一定要先用 data_coverage 确认数据覆盖，再决定对比区间。"
    )


__all__ = [
    "TOOL_COMPARE_PERIODS",
    "TOOL_DATA_COVERAGE",
    "TOOL_DESCRIBE_TABLES",
    "TOOL_LIST_METRICS",
    "TOOL_RUN_SQL",
    "TOOL_SUBMIT_REPORT",
    "ToolExecutor",
    "ToolOutcome",
    "normalize_period",
    "period_hint",
]
