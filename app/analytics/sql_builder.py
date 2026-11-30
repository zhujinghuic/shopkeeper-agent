"""
受控 SQL 构建

分析链路里有两类查询：
    1. 工具代模型拼的（同期对比、维度分解）—— 走这里，SQL 结构固定，只有指标和维度是变量；
    2. 模型自己写的探索性 SQL —— 走 sql_guard + 白名单，不经过这一层。

这样做的原因：归因结果必须能被自动校验，而自动校验的前提是
「每一行都来自同一个聚合口径」。让模型自由拼 GROUP BY，校验就失去意义了。
"""

from app.analytics.registry import DW_DATABASE, FACTS, MetricSpec, normalize_period

# 过滤值里只允许这些字符：中文、字母、数字、下划线、连字符、点。
# 值会被拼进 SQL（execute 不支持命名参数），必须先过白名单再转义，
# 否则一个带引号的值就能改写整条语句
_SAFE_VALUE_CHARS = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-."
)
# 允许的比较符，其余一律拒绝
_SAFE_OPERATORS = {"=", "!=", "in", "not in"}


def quote_value(value) -> str:
    """把过滤值转成安全的 SQL 字面量

    只放行「安全字符 + 中文」，任何引号、分号、注释符都进不来；
    因此这里的字符串拼接是收敛的，不是在赌模型不使坏。
    """

    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)

    text = str(value).strip()
    if not text:
        raise ValueError("过滤值不能为空")
    for char in text:
        if char in _SAFE_VALUE_CHARS or "\u4e00" <= char <= "\u9fff":
            continue
        raise ValueError(f"过滤值含不允许的字符：{char}")
    return f"'{text}'"


def build_filters(metric: MetricSpec, filters: list[dict] | None) -> list[str]:
    """把 [{dimension, op, value}] 转成 WHERE 片段

    维度必须在这张事实表的 dims 里，否则模型就是在拿一个不存在的维度拼条件。
    """

    if not filters:
        return []

    fact = FACTS[metric.fact]
    clauses: list[str] = []
    for item in filters:
        dimension = str(item.get("dimension") or "").strip()
        op = str(item.get("op") or "=").strip().lower()
        value = item.get("value")

        if dimension not in fact.dims:
            raise ValueError(
                f"维度 {dimension} 不在 {metric.fact} 的可用维度里："
                f"{'、'.join(sorted(fact.dims))}"
            )
        if op not in _SAFE_OPERATORS:
            raise ValueError(f"不支持的比较符：{op}")

        expr = fact.dims[dimension]
        if op in {"in", "not in"}:
            if not isinstance(value, (list, tuple)) or not value:
                raise ValueError(f"{op} 需要传入非空数组")
            values = ", ".join(quote_value(item) for item in value)
            clauses.append(f"{expr} {op.upper()} ({values})")
        else:
            clauses.append(f"{expr} {op} {quote_value(value)}")
    return clauses


def metric_value_expr(metric: MetricSpec, condition: str) -> str:
    """把指标模板里的 {cond} 换成日期条件

    指标模板自带聚合方式，这一层只负责填条件，不参与「该 SUM 还是该 COUNT」的判断。
    """

    return f"({metric.tpl.format(cond=condition)})"


def build_compare_sql(
    metric: MetricSpec,
    period_a: str,
    period_b: str,
    dimension: str | None = None,
    filters: list[dict] | None = None,
    limit: int = 50,
) -> str:
    """构造「两个时段按维度对比」的 SQL

    返回列固定为 dim_value / value_a / value_b，外层由 attribution 计算差额与贡献度。
    两个时段的取数写在同一个 SUM(CASE ...) 里，保证是同一次扫描、同一套 join，
    避免两次独立查询因为关联行差异导致差额不可加和。
    """

    fact = FACTS[metric.fact]
    start_a, end_a = normalize_period(period_a)
    start_b, end_b = normalize_period(period_b)

    # 日期条件带上别名，防止 join 出来的维度表也有同名列时歧义
    cond_a = f"{fact.alias}.{fact.date_column} BETWEEN {start_a} AND {end_a}"
    cond_b = f"{fact.alias}.{fact.date_column} BETWEEN {start_b} AND {end_b}"

    if dimension:
        if dimension not in fact.dims:
            raise ValueError(
                f"维度 {dimension} 不在 {metric.fact} 的可用维度里："
                f"{'、'.join(sorted(fact.dims))}"
            )
        dim_expr = fact.dims[dimension]
        select_dim = f"COALESCE({dim_expr}, '(未知)') AS dim_value"
        group_by = f"GROUP BY COALESCE({dim_expr}, '(未知)')"
        order_by = "ORDER BY ABS(COALESCE(value_b, 0) - COALESCE(value_a, 0)) DESC"
    else:
        select_dim = "'合计' AS dim_value"
        group_by = ""
        order_by = ""

    where = [f"({cond_a} OR {cond_b})"]
    where.extend(build_filters(metric, filters))

    sql = f"""SELECT
    {select_dim},
    {metric_value_expr(metric, cond_a)} AS value_a,
    {metric_value_expr(metric, cond_b)} AS value_b
FROM {DW_DATABASE}.{metric.fact} f
{chr(10).join(fact.base_joins)}
WHERE {" AND ".join(where)}
{group_by}
{order_by}
LIMIT {int(limit)}"""

    return sql.strip()


def build_series_sql(
    metric: MetricSpec,
    period: str,
    dimension: str | None = None,
    filters: list[dict] | None = None,
    limit: int = 50,
) -> str:
    """单时段按维度取数，用于下钻和总量核对"""

    fact = FACTS[metric.fact]
    start, end = normalize_period(period)
    cond = f"{fact.alias}.{fact.date_column} BETWEEN {start} AND {end}"

    if dimension:
        if dimension not in fact.dims:
            raise ValueError(f"维度 {dimension} 不在 {metric.fact} 的可用维度里")
        dim_expr = fact.dims[dimension]
        select_dim = f"COALESCE({dim_expr}, '(未知)') AS dim_value"
        group_by = f"GROUP BY COALESCE({dim_expr}, '(未知)')"
        order_by = "ORDER BY value_a DESC"
    else:
        select_dim = "'合计' AS dim_value"
        group_by = ""
        order_by = ""

    where = [cond]
    where.extend(build_filters(metric, filters))

    sql = f"""SELECT
    {select_dim},
    {metric_value_expr(metric, cond)} AS value_a
FROM {DW_DATABASE}.{metric.fact} f
{chr(10).join(fact.base_joins)}
WHERE {" AND ".join(where)}
{group_by}
{order_by}
LIMIT {int(limit)}"""

    return sql.strip()
