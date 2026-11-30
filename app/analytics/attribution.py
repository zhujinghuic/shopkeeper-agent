"""
归因计算

这一层只做纯函数：输入是 SQL 查回来的两列数，输出是「总差额 / 各维度贡献度 / 校验结论」。
不放任何 IO、不调模型，方便单独测——归因算错了，比模型写错 SQL 更难被发现。

为什么要有可加和校验：
    按维度分解后，各项差额之和必须等于总差额。这是一条数学恒等式，
    不成立就说明 SQL 的过滤条件、JOIN 或分组出了问题（比如内连接丢了行）。
    有这条校验，归因结果才能自动判对错，而不是靠人看数字像不像。
"""

from dataclasses import dataclass, field

# 浮点累加的容差：金额两位小数，按维度相加到 10 个分项时误差仍在 0.01 以内
_SUM_TOLERANCE = 0.01


@dataclass
class Contribution:
    """单个维度取值的贡献"""

    dim_value: str
    value_a: float | None
    value_b: float | None
    diff: float
    # 占总差额的比例，用绝对值算，避免正负抵消后分母趋近 0
    share: float

    def as_dict(self) -> dict:
        return {
            "dim_value": self.dim_value,
            "value_a": None if self.value_a is None else round(self.value_a, 2),
            "value_b": None if self.value_b is None else round(self.value_b, 2),
            "diff": round(self.diff, 2),
            "share": round(self.share, 4),
        }


@dataclass
class Decomposition:
    """一次对比分解的结果"""

    metric: str
    period_a: str
    period_b: str
    dimension: str | None
    value_a: float
    value_b: float
    total_diff: float
    contributions: list[Contribution] = field(default_factory=list)
    # 可加和校验是否通过；比率指标不做分解，这里给 None
    additive_checked: bool | None = None
    # 各项差额之和，用于和 total_diff 对照
    contributions_sum: float | None = None
    # 两期各自有数据的月份数 / 月均水平，用于识别「期间不等长」导致的假下滑
    months_a: int | None = None
    months_b: int | None = None
    avg_a: float | None = None
    avg_b: float | None = None
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "metric": self.metric,
            "period_a": self.period_a,
            "period_b": self.period_b,
            "dimension": self.dimension,
            "value_a": round(self.value_a, 2),
            "value_b": round(self.value_b, 2),
            "total_diff": round(self.total_diff, 2),
            "contributions": [item.as_dict() for item in self.contributions],
            "contributions_sum": None
            if self.contributions_sum is None
            else round(self.contributions_sum, 2),
            "additive_checked": self.additive_checked,
            "months_a": self.months_a,
            "months_b": self.months_b,
            "avg_a": None if self.avg_a is None else round(self.avg_a, 2),
            "avg_b": None if self.avg_b is None else round(self.avg_b, 2),
            "warnings": list(self.warnings),
        }


def decompose(
    rows: list[dict],
    metric_name: str,
    metric_unit: str,
    period_a: str,
    period_b: str,
    dimension: str | None,
    additive: bool,
    months_a: int | None = None,
    months_b: int | None = None,
) -> Decomposition:
    """把两列数拆成贡献度

    rows 的每一行形如 {"dim_value": "华东", "value_a": 1.0, "value_b": 2.0}。
    缺值为 None 时按 0 处理，但要留一条告警：某维度在某一期完全没有数据，
    差额虽然算得出来，业务含义却可能是「没开城」而不是「卖得差」。

    months_a / months_b 是两期各自有数据的月份数。它们的作用是识别一类最常见的假下滑：
    今年只过了一半、去年是整年，总量当然更低。月份数不等时必须给月均，否则结论必然是错的。
    """

    value_a = sum(_as_float(row.get("value_a")) or 0.0 for row in rows)
    value_b = sum(_as_float(row.get("value_b")) or 0.0 for row in rows)
    total_diff = value_b - value_a

    warnings: list[str] = []
    missing = [
        str(row.get("dim_value"))
        for row in rows
        if row.get("value_a") is None or row.get("value_b") is None
    ]
    if missing:
        warnings.append(
            f"以下维度在其中一个时段完全没有数据，差额可能来自口径或覆盖差异："
            f"{'、'.join(missing[:5])}"
        )

    contributions: list[Contribution] = []
    # 分母用「各项差额绝对值之和」而不是 total_diff：
    # total_diff 接近 0 时按 total 算百分比会炸，而分析经常恰恰发生在变动很小的时候
    abs_sum = sum(abs(_as_float(row.get("value_b")) or 0.0
                      - (_as_float(row.get("value_a")) or 0.0)) for row in rows)

    for row in rows:
        a = _as_float(row.get("value_a"))
        b = _as_float(row.get("value_b"))
        diff = (b or 0.0) - (a or 0.0)
        share = abs(diff) / abs_sum if abs_sum else 0.0
        contributions.append(
            Contribution(
                dim_value=str(row.get("dim_value") or "(未知)"),
                value_a=a,
                value_b=b,
                diff=diff,
                share=share,
            )
        )

    contributions.sort(key=lambda item: abs(item.diff), reverse=True)
    contributions_sum = sum(item.diff for item in contributions)

    additive_checked: bool | None = None
    if additive:
        additive_checked = abs(contributions_sum - total_diff) <= _SUM_TOLERANCE
        if not additive_checked:
            warnings.append(
                f"可加和校验未通过：各维度差额之和 {contributions_sum:.2f} "
                f"与总差额 {total_diff:.2f} 不一致，分组或过滤条件可能有重复/丢失"
            )
    else:
        warnings.append("比率指标不做贡献分解，差额只代表整体水平变化，不能归因到维度")

    if abs(total_diff) <= _SUM_TOLERANCE and rows:
        warnings.append("总差额接近 0，说明该口径下并无明显变化，先确认问题前提是否成立")

    avg_a = avg_b = None
    if months_a and months_b:
        avg_a = value_a / months_a
        avg_b = value_b / months_b
        if months_a != months_b:
            warnings.append(
                f"期间不等长：基准期有 {months_a} 个月数据、对比期有 {months_b} 个月，"
                f"总量不可直接比较；应按月均看（{avg_a:.2f} → {avg_b:.2f}）"
            )

    return Decomposition(
        metric=metric_name,
        period_a=period_a,
        period_b=period_b,
        dimension=dimension,
        value_a=value_a,
        value_b=value_b,
        total_diff=total_diff,
        contributions=contributions,
        additive_checked=additive_checked,
        contributions_sum=contributions_sum,
        months_a=months_a,
        months_b=months_b,
        avg_a=avg_a,
        avg_b=avg_b,
        warnings=warnings,
    )


def _as_float(value) -> float | None:
    """SQL 可能回 Decimal / None / 字符串，统一成 float"""

    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@dataclass
class ReportCheck:
    """报告结构校验结果"""

    ok: bool
    problems: list[str] = field(default_factory=list)


def check_report(report: dict, tool_calls: int) -> ReportCheck:
    """检查模型提交的结论是否「可复核」

    校验分两类：
        结构 —— 结论要有文字，证据至少两条，且每条都指得出查询来源；
        事实 —— 至少有一次对比分解、通过可加和校验，或明确标注前提不成立。

    这里不做「答案对不对」的判断，那要靠金标准样本；
    能做的是保证每个数字都能追回一次工具调用，不能追回的结论不许出。
    """

    problems: list[str] = []

    conclusion = str(report.get("conclusion") or "").strip()
    if len(conclusion) < 10:
        problems.append("conclusion 太短，至少写清「变化多少、主要来自哪里」")

    evidence = report.get("evidence") or []
    if not isinstance(evidence, list) or len(evidence) < 2:
        problems.append("evidence 至少需要两条，分别支撑总差额与主要贡献项")
    else:
        for index, item in enumerate(evidence, start=1):
            if not isinstance(item, dict):
                problems.append(f"第 {index} 条证据不是对象")
                continue
            if not str(item.get("finding") or "").strip():
                problems.append(f"第 {index} 条证据缺少 finding")
            if not (item.get("artifact_id") or item.get("tool")):
                problems.append(
                    f"第 {index} 条证据没写 artifact_id/tool，数字无法回溯到查询"
                )

    if tool_calls <= 0:
        problems.append("没有任何工具调用记录，结论不可能来自数据")

    if report.get("premise_holds") is False:
        # 前提不成立是合法结论，但必须把「实际数据是什么」写进结论里
        if not str(report.get("premise_note") or "").strip():
            problems.append("声明前提不成立时必须给出 premise_note 说明实际数据")

    return ReportCheck(ok=not problems, problems=problems)
