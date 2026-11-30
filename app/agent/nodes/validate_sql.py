"""
SQL 校验节点

负责在真正执行查询前做两道校验：
1. 执行白名单（本地 AST 校验）：只允许单条 SELECT、禁用系统库和危险函数、强制行数上限
2. 语法可执行性：交给数据库 explain

安全校验不通过时不抛异常，而是把原因写进 state["error"]，
由 graph.py 的条件边决定进入 correct_sql 让模型改，还是直接中止。
注意 correct_sql 的产物不会回到这个节点，所以 run_sql 里还有最后一道闸门。
"""

from langgraph.runtime import Runtime

from app.agent.context import DataAgentContext
from app.agent.sql_guard import (
    allowed_tables_from_infos,
    guard_plan,
    guard_record,
    guard_sql,
)
from app.agent.state import DataAgentState
from app.core.log import logger
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository


async def validate_sql(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    """校验 SQL，并返回 error 字段控制后续条件分支"""

    writer = runtime.stream_writer
    step = "校验SQL"
    writer({"type": "progress", "step": step, "status": "running"})

    try:
        # 读取 generate_sql 或 correct_sql 写入状态的候选 SQL
        sql = state["sql"]

        # 第一道：本地安全校验。只允许查本次召回到的表，挡住跨库和拖库写法
        guard = guard_sql(sql, allowed_tables_from_infos(state.get("table_infos")))
        if not guard.allowed:
            logger.warning(f"SQL 未通过安全校验：{guard.rule} - {guard.reason}")
            writer({"type": "progress", "step": step, "status": "success"})
            return {
                "error": f"[安全校验] {guard.reason}",
                "sql_guards": [guard_record(guard, "validate")],
            }

        # 通过校验时 SQL 可能被补了 LIMIT，必须写回 state，否则执行的是旧语句
        if guard.sql != sql:
            logger.info(f"SQL 已被安全策略调整：{guard.rule} - {guard.reason}")

        # SQL 可用性必须交给真实数仓判断，这里从运行时上下文取 DW Repository
        dw_mysql_repository: DWMySQLRepository = runtime.context["dw_mysql_repository"]

        try:
            # explain 一次拿到两件事：数据库能不能解析（语法错），以及扫描量估算
            plan = await dw_mysql_repository.explain(guard.sql)
        except Exception as e:
            # 不抛出异常中断图执行，而是把错误写入状态，供条件分支进入 correct_sql
            # 这条审计的 allowed 仍为 True：安全白名单是放行的，错在语法，由 error 表达
            logger.info(f"SQL语法错误：{str(e)}")
            writer({"type": "progress", "step": step, "status": "success"})
            return {
                "error": str(e),
                "sql_guards": [guard_record(guard, "validate")],
            }

        # 第二道：扫描量。语法正确不代表便宜，没有过滤条件的全表扫描照样能拖垮数据库。
        # 这里让错误走 correct_sql，模型还有机会补时间范围或过滤条件，比直接失败更有用
        cost = guard_plan(plan, guard.sql)
        if not cost.allowed:
            logger.warning(f"SQL 扫描量超限：{cost.reason}")
            writer({"type": "progress", "step": step, "status": "success"})
            return {
                "error": f"[扫描量] {cost.reason}",
                "sql_guards": [guard_record(cost, "validate")],
            }

        # 放行但计划不理想时只记告警：全表扫描、选择性差、临时表排序本身不是错误，
        # 拦下来会让「统计全量订单」这类正常聚合查不出结果，留痕即可
        for warning in cost.warnings:
            logger.warning(f"SQL 执行计划告警：{warning}")

        writer({"type": "progress", "step": step, "status": "success"})
        # 只记执行计划的摘要，不打印整份计划：计划里带着完整 SQL，日志会被撑爆
        scanned = max((int(row.get("rows") or 0) for row in plan), default=0)
        logger.info(f"SQL语法正确，估算最大扫描行数：{scanned}")
        return {
            "sql": guard.sql,
            "error": None,
            "sql_guards": [guard_record(guard, "validate")]
            + ([guard_record(cost, "validate")] if cost.warnings else []),
        }

    except Exception as e:
        logger.error(f"{step} failed: {e}")
        writer({"type": "progress", "step": step, "status": "error"})
        raise
