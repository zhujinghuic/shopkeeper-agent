"""
SQL 安全校验（执行白名单）

模型生成的 SQL 不可信：它可能被话术诱导成多语句、DDL/DML、跨库读 information_schema，
也可能拖着一条百万行的全表扫描回来。所以真正的边界不能写在提示词里，要在执行前拦。

这一层用 AST 而不是正则：正则会被注释拼接、大小写变形、换行写法绕过，
而 AST 能精确判断语句类型、引用了哪些表、调用了哪些函数。

它只回答"能不能执行"，不判断业务语义对不对；语法可执行性仍然交给 explain。
"""

import re
from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

# 没有显式 LIMIT 时补上的行数上限，防止一次全表扫描把服务和数据库一起拖慢
DEFAULT_ROW_LIMIT = 500

# 单表预估扫描行数上限
# LIMIT 只截结果集，不限制扫描量：select * from fact_order 没有 where 时
# 数据库仍然会一路扫下去，直到凑够 LIMIT 行。这里用 EXPLAIN 的 rows 估算兜住这种
# 「合法但昂贵」的查询，阈值给得宽松一些，只拦明显不合理的全表扫描
DEFAULT_MAX_SCAN_ROWS = 200_000

# 有效扫描行数上限：Σ(rows × filtered / 100)
# 单表 rows 看不出多表关联的代价，两张十万行的表做无索引关联，单表都没超标，
# 中间结果却是一百亿行。这个指标比单表最大值更接近真实代价
DEFAULT_MAX_EFFECTIVE_ROWS = 1_000_000

# 可疑阈值：低于它认为「数据量小、怎么扫都不慢」，不产生告警
# 触发软提示用它做分界，也和 join buffer 的硬拦截配合使用
SUSPECT_ROWS = 10_000

# 这些库保存数据库自身的元信息，允许查询等于允许把整个库结构拖走
# 一条合法的 SELECT 就能读它们，所以必须按库名单独拦
FORBIDDEN_SCHEMAS = {"information_schema", "mysql", "performance_schema", "sys"}

# 拖库、打挂数据库、加锁阻塞的经典函数
FORBIDDEN_FUNCTIONS = {"sleep", "benchmark", "load_file", "get_lock", "release_lock"}

# 顶层语句只允许查询：UNION / INTERSECT / EXCEPT 也是查询，不能误杀
QUERY_STATEMENTS = (exp.Select, exp.Union, exp.Intersect, exp.Except)

# 去掉字符串字面量、标识符反引号和注释后的文本，用于在解析前做兜底关键字判断
_LITERAL_PATTERN = re.compile(
    r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|`[^`]*`|--[^\n]*|#[^\n]*|/\*.*?\*/",
    re.S,
)
# INTO OUTFILE 部分方言解析器直接报错，先按文本兜一下，让拦截原因更准确
_INTO_FILE_PATTERN = re.compile(r"\binto\s+(?:out|dump)file\b", re.I)


def strip_literals(sql: str) -> str:
    """去掉字符串、反引号和注释，只留语句骨架"""

    return _LITERAL_PATTERN.sub(" ", sql)


@dataclass
class GuardResult:
    """一次安全校验的结论

    sql 可能和入参不同：补 LIMIT 或收紧 LIMIT 时会返回改写后的语句，
    调用方必须用 result.sql 去执行，否则改写等于没做。

    warnings 是「放行但值得提一句」的提示，例如全表扫描、选择性差、
    关联没走索引。它不影响执行，只进日志和审计记录，供后续调优或排查
    """

    allowed: bool
    sql: str
    rule: str = ""
    reason: str = ""
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        """给 state 和审计表用的扁平结构"""

        return {
            "allowed": self.allowed,
            "rule": self.rule,
            "reason": self.reason,
            "warnings": list(self.warnings),
        }


def allowed_tables_from_infos(table_infos) -> list[str]:
    """从召回结果里取本次允许查询的表名，作为白名单"""

    names: list[str] = []
    for info in table_infos or []:
        name = (
            info.get("name") if isinstance(info, dict) else getattr(info, "name", None)
        )
        if name:
            names.append(str(name))
    return names


def guard_record(guard: GuardResult, stage: str, sql: str | None = None) -> dict:
    """把一次判定组装成审计记录

    节点每次只 append 这一条，由 State 的 reducer 累积；
    stage 用来区分意图判断、校验节点和执行前闸门——
    同一条 SQL 可能先被拦下、被 correct_sql 改好后又被放行，两条都要留痕。
    记的是判定时那条 SQL（可能被补过 LIMIT），方便回溯到底拦了什么、放了什么。
    """

    return {"stage": stage, "sql": guard.sql if sql is None else sql, **guard.as_dict()}


def guard_sql(
    sql: str,
    allowed_tables: list[str] | None = None,
    row_limit: int = DEFAULT_ROW_LIMIT,
) -> GuardResult:
    """按执行白名单校验一条 SQL

    allowed_tables 为空表示不做表白名单限制（例如单元测试），
    非空时任何不在名单里的表都会被拒——这能挡住模型去查没召回的表。
    """

    text = (sql or "").strip()
    if not text:
        return GuardResult(False, text, "empty", "SQL 为空")

    if _INTO_FILE_PATTERN.search(strip_literals(text)):
        return GuardResult(
            False, text, "into_outfile", "禁止 SELECT ... INTO OUTFILE / DUMPFILE"
        )

    try:
        statements = [item for item in sqlglot.parse(text, read="mysql") if item]
    except Exception as e:
        # 解析不了就无法证明它安全，按拒绝处理，不给"可能没问题"留口子
        return GuardResult(False, text, "parse", f"SQL 解析失败，无法确认安全性：{e}")

    if len(statements) != 1:
        # "select 1; delete from t" 会被解析成两条，必须在这里拦下
        return GuardResult(
            False,
            text,
            "multi_statement",
            f"只允许单条语句，实际解析出 {len(statements)} 条",
        )

    stmt = statements[0]

    if not isinstance(stmt, QUERY_STATEMENTS):
        return GuardResult(
            False,
            text,
            "not_select",
            f"只允许 SELECT 查询，当前语句类型是 {stmt.key.upper()}",
        )

    if stmt.find(exp.Into):
        return GuardResult(
            False, text, "into_outfile", "禁止 SELECT ... INTO OUTFILE / DUMPFILE"
        )

    if stmt.args.get("locks"):
        return GuardResult(False, text, "lock", "禁止 FOR UPDATE 等加锁查询")

    allowed = {str(name).lower() for name in allowed_tables or []}
    for table in _iter_tables(stmt):
        schema = (table.db or "").lower()
        if schema in FORBIDDEN_SCHEMAS:
            return GuardResult(
                False,
                text,
                "system_schema",
                f"禁止访问系统库：{schema}.{table.name}",
            )
        if allowed and table.name.lower() not in allowed:
            return GuardResult(
                False,
                text,
                "table_not_allowed",
                f"表 {table.name} 不在本次召回的候选表范围内",
            )

    for func in stmt.find_all(exp.Func):
        name = _function_name(func)
        if name in FORBIDDEN_FUNCTIONS:
            return GuardResult(
                False, text, "forbidden_function", f"禁止调用函数 {name.upper()}"
            )

    return _apply_row_limit(stmt, row_limit)


def _normalize_plan(plan: list[dict]) -> list[dict]:
    """把 EXPLAIN 的每一行统一成固定结构，缺字段的给默认值

    MySQL 的 EXPLAIN 输出里 type / rows / filtered / Extra 都可能为空，
    CTE 物化出来的 <derivedN> 经常连 rows 都给不出来，这里统一成 None 好判断
    """

    steps: list[dict] = []
    for row in plan or []:
        if not isinstance(row, dict):
            continue
        rows = row.get("rows")
        # bool 是 int 的子类，先排除，避免 True 被当成 1
        if isinstance(rows, bool) or not isinstance(rows, (int, float)):
            rows = None
        filtered = row.get("filtered")
        if isinstance(filtered, bool) or not isinstance(filtered, (int, float)):
            filtered = 100.0
        steps.append(
            {
                "table": str(row.get("table") or ""),
                "access": str(row.get("type") or "").upper(),
                "rows": int(rows) if rows is not None else None,
                "filtered": float(filtered),
                "extra": str(row.get("Extra") or ""),
            }
        )
    return steps


def guard_plan(
    plan: list[dict],
    sql: str,
    max_scan_rows: int = DEFAULT_MAX_SCAN_ROWS,
    max_effective_rows: int = DEFAULT_MAX_EFFECTIVE_ROWS,
    suspect_rows: int = SUSPECT_ROWS,
) -> GuardResult:
    """用 EXPLAIN 的执行计划判断这条 SQL 有多贵

    判定分三档，依据都是 MySQL 自己能给出的估算值：

    硬拦截（写 error，走 correct_sql 让模型补过滤条件）
      1. 单表估算扫描行数超过 max_scan_rows：典型的没写 WHERE 的全表一把梭
      2. 有效扫描行数 Σ(rows × filtered/100) 超过 max_effective_rows：
         多表关联时单表都不超标，中间结果却可能相乘，这个值更接近真实代价
      3. 计划里出现 Using join buffer（关联字段没索引）且扫描量已过 suspect_rows：
         这是笛卡尔积的前兆

    软提示（放行，写 warnings 进审计）
      - 某张表 type=ALL 且行数过万：全表扫描，可能缺索引或缺过滤条件
      - filtered 低于 10% 且行数过万：条件选择性差，走完索引还要回表筛掉九成
      - Using temporary / Using filesort 且行数过万：结果集排序或临时表落盘

    只用记录（不进 warnings）
      - Using index：覆盖索引，是好计划，没有提示价值

    CTE 物化出来的 <derivedN> 行没有 rows 估算，这类行直接跳过；
    整份计划都拿不到行数时不拦截——没有依据的判断不如不判。
    """

    steps = [step for step in _normalize_plan(plan) if step["rows"] is not None]
    if not steps:
        return GuardResult(True, sql)

    worst = max(steps, key=lambda step: step["rows"])
    scanned = worst["rows"]
    effective = int(sum(step["rows"] * step["filtered"] / 100 for step in steps))

    if scanned > max_scan_rows:
        return GuardResult(
            False,
            sql,
            "scan_too_large",
            f"预计扫描 {scanned} 行（表 {worst['table'] or '未知'}），"
            f"超过上限 {max_scan_rows}；请补充时间范围或过滤条件",
        )

    if effective > max_effective_rows:
        return GuardResult(
            False,
            sql,
            "effective_rows_too_large",
            f"多表关联的有效扫描量约 {effective} 行（上限 {max_effective_rows}），"
            f"中间结果过大；请减少关联表或补充过滤条件",
        )

    join_buffer_tables = [
        step["table"] for step in steps if "join buffer" in step["extra"].lower()
    ]
    if join_buffer_tables and scanned > suspect_rows:
        return GuardResult(
            False,
            sql,
            "join_buffer_scan",
            f"表 {'、'.join(name or '未知' for name in join_buffer_tables)} 走了 join buffer"
            f"（关联字段无索引），叠加 {scanned} 行的扫描量会放大成笛卡尔积；"
            f"请检查关联条件或先补索引",
        )

    warnings: list[str] = []
    for step in steps:
        if step["rows"] < suspect_rows:
            continue
        table = step["table"] or "未知表"
        extra = step["extra"].lower()
        if step["access"] == "ALL":
            warnings.append(f"{table} 全表扫描（type=ALL，约 {step['rows']} 行）")
        if step["filtered"] < 10:
            warnings.append(
                f"{table} 条件选择性差（filtered={step['filtered']:.2f}%）"
            )
        if "using temporary" in extra or "using filesort" in extra:
            warnings.append(f"{table} 需要临时表或文件排序（{step['extra']}）")
        if "join buffer" in extra:
            warnings.append(f"{table} 关联走了 join buffer，关联字段可能缺索引")

    return GuardResult(
        True,
        sql,
        "plan_warning" if warnings else "",
        "；".join(warnings),
        warnings,
    )


def _iter_tables(stmt):
    """遍历真实表引用，跳过 CTE 名

    WITH order_stats AS (...) 里的 order_stats 不是表，如果不去掉，
    会被表白名单误判成"查了不在召回范围内的表"。
    """

    cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
    for table in stmt.find_all(exp.Table):
        name = (table.name or "").lower()
        if not name or name in cte_names:
            continue
        yield table


def _function_name(func) -> str:
    """取函数名，兼容 MySQL 方言下解析成 Anonymous 的函数（SLEEP、BENCHMARK 等）"""

    if isinstance(func, exp.Anonymous):
        return (func.name or "").lower()
    return (func.sql_name() or "").lower()


def _apply_row_limit(stmt, row_limit: int) -> GuardResult:
    """保证查询有 LIMIT，且不超过上限

    没有 LIMIT 就补上；写了 LIMIT 但超过上限就收紧。
    LIMIT 是变量或表达式时不动它，避免把正确 SQL 改坏。

    改动过 AST 之后必须重新序列化，这里统一用 pretty=True：默认输出是压成一行，
    前端 <pre> 里几乎没法读，多行缩进只是展示差异，执行语义完全一致。
    """

    limit_node = stmt.args.get("limit")
    if limit_node is None:
        guarded = stmt.limit(row_limit)
        return GuardResult(
            True,
            guarded.sql(dialect="mysql", pretty=True),
            "limit_added",
            f"未指定 LIMIT，已自动限制为 {row_limit} 行",
        )

    value = limit_node.expression
    if isinstance(value, exp.Literal) and value.is_int:
        if int(value.this) > row_limit:
            guarded = stmt.limit(row_limit)
            return GuardResult(
                True,
                guarded.sql(dialect="mysql", pretty=True),
                "limit_capped",
                f"LIMIT {value.this} 超过上限，已收紧为 {row_limit} 行",
            )

    # 不需要改 AST，但同样要重新序列化：模型自己写了 LIMIT 1 这类合法上限时
    # 走的是这一支，直接返回原文会让同一条链路里"有的 SQL 格式化、有的没有"
    return GuardResult(True, stmt.sql(dialect="mysql", pretty=True))
