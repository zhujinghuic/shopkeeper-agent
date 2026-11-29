"""
SQL 安全校验（执行白名单）

模型生成的 SQL 不可信：它可能被话术诱导成多语句、DDL/DML、跨库读 information_schema，
也可能拖着一条百万行的全表扫描回来。所以真正的边界不能写在提示词里，要在执行前拦。

这一层用 AST 而不是正则：正则会被注释拼接、大小写变形、换行写法绕过，
而 AST 能精确判断语句类型、引用了哪些表、调用了哪些函数。

它只回答"能不能执行"，不判断业务语义对不对；语法可执行性仍然交给 explain。
"""

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

# 没有显式 LIMIT 时补上的行数上限，防止一次全表扫描把服务和数据库一起拖慢
DEFAULT_ROW_LIMIT = 500

# 单表预估扫描行数上限
# LIMIT 只截结果集，不限制扫描量：select * from fact_order 没有 where 时
# 数据库仍然会一路扫下去，直到凑够 LIMIT 行。这里用 EXPLAIN 的 rows 估算兜住这种
# 「合法但昂贵」的查询，阈值给得宽松一些，只拦明显不合理的全表扫描
DEFAULT_MAX_SCAN_ROWS = 200_000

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
    """

    allowed: bool
    sql: str
    rule: str = ""
    reason: str = ""

    def as_dict(self) -> dict:
        """给 state 和审计表用的扁平结构"""

        return {
            "allowed": self.allowed,
            "rule": self.rule,
            "reason": self.reason,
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


def guard_plan(
    plan: list[dict],
    sql: str,
    max_scan_rows: int = DEFAULT_MAX_SCAN_ROWS,
) -> GuardResult:
    """用 EXPLAIN 的执行计划判断扫描量

    MySQL 的 EXPLAIN 对每张表给一个 rows 估算，取其中最大的一张表作为判定依据。
    这里没有把多表 rows 相乘：demo 数据量小，相乘会频繁误杀正常的多表关联；
    真正要防的是「单表一把梭」，单表最大值已经够用。
    """

    scanned = 0
    worst_table = ""
    for row in plan or []:
        if not isinstance(row, dict):
            continue
        rows = row.get("rows")
        # bool 是 int 的子类，先排除，避免 True 被当成 1
        if isinstance(rows, bool) or not isinstance(rows, (int, float)):
            continue
        if int(rows) > scanned:
            scanned = int(rows)
            worst_table = str(row.get("table") or "")

    if scanned > max_scan_rows:
        return GuardResult(
            False,
            sql,
            "scan_too_large",
            f"预计扫描 {scanned} 行（表 {worst_table or '未知'}），"
            f"超过上限 {max_scan_rows}；请补充时间范围或过滤条件",
        )

    return GuardResult(True, sql)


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
