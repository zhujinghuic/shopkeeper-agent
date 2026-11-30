"""
分析链路的口径注册表

这一层是「分析」和「SQL」之间的边界：
模型只认指标名和维度名，不碰表名和字段名，所有 SQL 表达式都在
conf/analytics_config.yaml 里定义一次，这里负责加载与校验。

三份配置的分工：
    meta_config.yaml      数仓有哪些表、字段怎么描述（ELT 的输入，也决定 SQL 白名单）
    analytics_config.yaml 分析能算什么：事实表的 join 与维度表达式、指标的聚合模板
    本模块                 把上面两份变成 frozen dataclass，启动时校验引用完整性
"""

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from app.conf.app_config import app_config

# app/analytics/registry.py -> 项目根目录，用于读取 conf/meta_config.yaml 里的表说明
PROJECT_ROOT = Path(__file__).parents[2]

# 全数仓的日期键约定：int 型 yyyymmdd，事实表统一叫这个名字。
# 单列成常量，是因为覆盖区间、期间月数、对比条件都要拼这一列，
# 三处各写一遍字面量，改约定时一定会漏。
DATE_COLUMN = "date_id"

# 数仓库名：FROM 子句、describe_tables、月数统计都要拼它。
# 从 app_config 取，不在代码里写第二份——库名改一次要改五处，必然会漏。
DW_DATABASE = app_config.db_dw.database


@lru_cache(maxsize=1)
def _load_meta_tables() -> list[dict]:
    """读 conf/meta_config.yaml 的表清单

    这是 ELT 的同一份输入，不再维护第二份——之前白名单是手抄的，
    加表时两边靠人同步，漏一次就会让分析和同步范围对不上。

    读不到直接抛：这张清单同时是 SQL 白名单，静默降级成空表会让所有查询都被拦，
    而且报错信息看起来像「模型写错了表名」，把部署问题伪装成业务问题。
    """

    config_file = PROJECT_ROOT / "conf" / "meta_config.yaml"
    try:
        raw = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
    except Exception as e:
        raise RuntimeError(f"无法读取 {config_file}：{e}") from e

    tables = [item for item in (raw.get("tables") or []) if item.get("name")]
    if not tables:
        raise RuntimeError(f"{config_file} 里没有 tables 配置")
    return tables


# 允许被分析链路查询的表：模型写出的任何 SQL 都要过这一关。
# 只做白名单，不额外放行：分析只读数仓，业务库和元数据库都不该被这套工具碰到。
ALLOWED_TABLES = [item["name"] for item in _load_meta_tables()]

# 有日期键的事实表：data_coverage 靠它逐表查覆盖区间。
# fact_reconciliation_detail 没有 date_id（对账周期挂在主表上），所以不会进来，
# 这是配置决定的，不是漏写。
FACT_TABLES = [
    item["name"]
    for item in _load_meta_tables()
    if item.get("role") == "fact"
    and any(
        column.get("name") == DATE_COLUMN for column in item.get("columns") or []
    )
]


@dataclass(frozen=True)
class FactSpec:
    """一张事实表在分析场景里的可用结构

    base_joins 一次性把常用维度表关联好，dims 里只写表达式。
    统一用 LEFT JOIN：分析要看到「有订单但店铺信息缺失」这类脏数据，
    INNER JOIN 会静默把行丢掉，导致合计对不上业务库。
    """

    # SQL 里给这张事实表的别名，聚合表达式统一写成 f.xxx
    alias: str
    # 日期键列名（所有事实表都是 int 型 yyyymmdd）
    date_column: str
    # 固定关联的维度表，按顺序拼在 FROM 之后
    base_joins: list[str] = field(default_factory=list)
    # 维度名 -> 取值表达式；键就是模型可以传的 dimension
    dims: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class MetricSpec:
    """一个可计算指标

    tpl 是带 {cond} 占位符的聚合模板：占位符处填日期条件，其余部分是固定口径。
    之所以让指标自带完整聚合（而不是只给一个字段名），是因为
    「订单数 = COUNT(DISTINCT order_id)」和「GMV = SUM(order_amount)」的聚合方式不同，
    把聚合方式也交给调用方拼，早晚会拼出 SUM(COUNT(...)) 这种非法 SQL。

    可加和指标（金额、件数、单数）按维度分解后各项之和等于总量，
    这是归因结果能被自动校验的前提；
    比率指标（AOV、毛利率）一列里同时有分子分母，分解后不可加和，只做水平对比。
    """

    name: str
    fact: str
    description: str
    # 含 {cond} 的聚合模板，例如 SUM(CASE WHEN {cond} THEN f.order_amount END)
    tpl: str
    # 单位，只用于报告表达
    unit: str = ""
    # 是否可做贡献分解
    additive: bool = True

    @property
    def is_ratio(self) -> bool:
        """比率指标不允许按维度做贡献分解"""

        return not self.additive


_FACT_KEYS = {"alias", "date_column", "base_joins", "dims"}
_METRIC_KEYS = {"fact", "tpl", "unit", "additive", "description"}


@lru_cache(maxsize=1)
def _load_analytics_config() -> dict:
    """读 conf/analytics_config.yaml（事实表关联 + 指标口径）

    配置侧只装声明，这里做「字典 -> frozen dataclass」的转换：
    字段名拼错、缺必填项都在启动时抛出来。用 dataclass 而不是直接拿 dict，
    是为了保留类型约束——口径写错比 SQL 写错更难发现，不能等到跑起来才暴露。
    """

    config_file = PROJECT_ROOT / "conf" / "analytics_config.yaml"
    try:
        raw = yaml.safe_load(config_file.read_text(encoding="utf-8")) or {}
    except Exception as e:
        raise RuntimeError(f"无法读取 {config_file}：{e}") from e
    if not raw.get("facts") or not raw.get("metrics"):
        raise RuntimeError(f"{config_file} 缺少 facts 或 metrics 配置")
    return raw


def _build_facts(raw: dict) -> dict[str, FactSpec]:
    facts: dict[str, FactSpec] = {}
    for name, spec in (raw.get("facts") or {}).items():
        spec = spec or {}
        # 未知键必须报错：拼错 name（比如 base_join）会被静默忽略，那条 JOIN 就永远不生效
        unknown = set(spec) - _FACT_KEYS
        if unknown:
            raise RuntimeError(
                f"事实表 {name} 有未知配置项：{'、'.join(sorted(unknown))}"
            )
        facts[name] = FactSpec(
            alias=str(spec.get("alias") or "f"),
            date_column=str(spec.get("date_column") or DATE_COLUMN),
            # join 片段里的 {db} 换成真实库名，配置里不写死 `dw.`
            base_joins=[
                str(item).replace("{db}", DW_DATABASE)
                for item in spec.get("base_joins") or []
            ],
            dims={str(key): str(value) for key, value in (spec.get("dims") or {}).items()},
        )
    return facts


def _build_metrics(raw: dict) -> dict[str, MetricSpec]:
    metrics: dict[str, MetricSpec] = {}
    for name, spec in (raw.get("metrics") or {}).items():
        spec = spec or {}
        unknown = set(spec) - _METRIC_KEYS
        if unknown:
            raise RuntimeError(f"指标 {name} 有未知配置项：{'、'.join(sorted(unknown))}")
        metrics[name] = MetricSpec(
            name=str(name),
            fact=str(spec.get("fact") or ""),
            description=str(spec.get("description") or ""),
            tpl=str(spec.get("tpl") or ""),
            unit=str(spec.get("unit") or ""),
            additive=spec.get("additive", True) is not False,
        )
    return metrics


FACTS: dict[str, FactSpec] = _build_facts(_load_analytics_config())
METRICS: dict[str, MetricSpec] = _build_metrics(_load_analytics_config())


def get_metric(name: str) -> MetricSpec | None:
    """按名称取指标，允许忽略大小写与前后空格"""

    if not name:
        return None
    key = name.strip()
    if key in METRICS:
        return METRICS[key]
    for metric_name, metric in METRICS.items():
        if metric_name.lower() == key.lower():
            return metric
    return None


def supported_dimensions(metric: MetricSpec) -> list[str]:
    """该指标能按哪些维度拆，取决于它落在哪张事实表"""

    return sorted(FACTS[metric.fact].dims)


def render_catalog() -> str:
    """把指标与维度渲染成给模型看的清单

    刻意不渲染表名和字段名：模型越少机会碰底层结构，写错 SQL 的概率越低。
    """

    lines = ["## 可用指标（指标名 / 单位 / 支持维度 / 口径）"]
    for metric in METRICS.values():
        dims = "、".join(supported_dimensions(metric))
        kind = "比率，不可贡献分解" if metric.is_ratio else "可加和，可贡献分解"
        lines.append(
            f"- {metric.name}（{metric.unit}；{kind}）｜维度：{dims}｜{metric.description}"
        )
    return "\n".join(lines)


@lru_cache(maxsize=1)
def render_tables() -> str:
    """列出数仓表与一句话用途

    表说明直接从 conf/meta_config.yaml 读，和白名单、data_coverage 用的是同一份——
    之前吃过「配置里写了一版、代码里又抄一版」的亏，两边一改就对不上。
    只给表名和用途、不给字段：字段用 describe_tables 现查，避免提示词过长且容易过期。
    """

    lines = ["## 可用表（写 run_sql 前先确认表名；字段不确定就调 describe_tables）"]
    for table in _load_meta_tables():
        name = str(table.get("name") or "")
        description = str(table.get("description") or "").strip()
        first_line = description.splitlines()[0] if description else ""
        lines.append(f"- {name}：{first_line[:60]}")
    return "\n".join(lines)


def normalize_period(value: str) -> tuple[int, int]:
    """把 2025 / 2025-01 / 2025-01-01 统一成 date_id 区间

    数据仓的日期键是 int 型 yyyymmdd，用字符串比较会出错（'20250101' 与 int 混用），
    所以在这里一次性转成整数边界，后面的 SQL 只处理 int。
    """

    text = (value or "").strip().replace("/", "-")
    parts = [part for part in text.split("-") if part]
    if not parts or not parts[0].isdigit():
        raise ValueError(f"无法识别的日期：{value}，请用 2025 / 2025-01 / 2025-01-01")

    year = int(parts[0])
    if year < 1900 or year > 2999:
        raise ValueError(f"年份超出范围：{value}")

    if len(parts) == 1:
        return year * 10000 + 101, year * 10000 + 1231

    month = int(parts[1])
    if not 1 <= month <= 12:
        raise ValueError(f"月份不合法：{value}")

    if len(parts) == 2:
        last_day = _last_day(year, month)
        return year * 10000 + month * 100 + 1, year * 10000 + month * 100 + last_day

    day = int(parts[2])
    date_id = year * 10000 + month * 100 + day
    return date_id, date_id


def _last_day(year: int, month: int) -> int:
    """这个月有多少天，只用来补区间右边界"""

    if month == 12:
        return 31
    days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if month == 2 and (year % 4 == 0 and year % 100 != 0 or year % 400 == 0):
        return 29
    return days[month - 1]


def validate_registry() -> list[str]:
    """静态自检：指标引用的表与维度别名是否都成立

    不是万能的（SQL 真正能不能跑还要靠 EXPLAIN），但能挡住最常见的
    「加了一个指标却忘了给它的表配 join」这类错误。
    """

    problems: list[str] = []
    for table in FACTS:
        if table not in ALLOWED_TABLES:
            problems.append(
                f"FACTS 里的 {table} 不在 conf/meta_config.yaml 的 tables 里，"
                f"它生成的 SQL 会被白名单拦截"
            )
    for metric in METRICS.values():
        fact = FACTS.get(metric.fact)
        if fact is None:
            problems.append(f"指标 {metric.name} 引用了不存在的事实表 {metric.fact}")
            continue
        if "{cond}" not in metric.tpl:
            problems.append(f"指标 {metric.name} 的模板缺少 {{cond}} 占位符")
        if f"{fact.alias}." not in metric.tpl:
            problems.append(
                f"指标 {metric.name} 的模板没使用别名 {fact.alias}：{metric.tpl}"
            )
        joined = " ".join(fact.base_joins)
        for dim, expr in fact.dims.items():
            # 维度表达式可能是函数（month 用 CONCAT），只有「别名.列」这种形态才需要查 join
            if "." not in expr or "(" in expr:
                continue
            alias = expr.split(".")[0]
            if alias == fact.alias:
                continue
            if f"{alias}." not in joined:
                problems.append(
                    f"{metric.fact} 的维度 {dim} 用了别名 {alias}，但 base_joins 里没有它"
                )
    return problems


if __name__ == "__main__":
    issues = validate_registry()
    print("\n".join(issues) if issues else "注册表自检通过")
    print(render_catalog())
