"""
SQL 执行节点

负责执行最终 SQL，并记录查询结果。
它是当前 SQL 闭环的结束节点，执行完成后流程进入 END。

这里还有一道安全闸门：correct_sql 修正后的 SQL 不会回到 validate_sql，
所以执行前必须再校验一次，否则"模型改一改就能绕过校验"。
除了 AST 白名单，这里还要复查扫描量和执行耗时：前者防止修正时把过滤条件删掉，
后者防止一条慢查询一直占着连接，让前端看起来像卡死。
"""

import os
import time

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

# 单次查询的执行上限。超时不会让数据库那边立刻停，但会释放客户端连接，
# 避免慢查询把连接池占满；需要更宽松时用环境变量覆盖，不必改代码
SQL_TIMEOUT_SECONDS = float(os.getenv("SQL_TIMEOUT_SECONDS", "30"))


async def run_sql(state: DataAgentState, runtime: Runtime[DataAgentContext]):
    """执行 SQL 并产出最终问数结果"""

    writer = runtime.stream_writer
    step = "执行SQL"
    writer({"type": "progress", "step": step, "status": "running"})

    try:
        # 这里拿到的可能是 generate_sql 直接通过校验的 SQL，也可能是 correct_sql 覆盖后的 SQL
        sql = state["sql"]

        # 最后一道闸门：correct_sql 的产物没经过 validate_sql，必须再校验
        guard = guard_sql(
            sql,
            allowed_tables_from_infos(state.get("table_infos")),
        )
        if not guard.allowed:
            logger.warning(f"SQL 在执行前被拦截：{guard.rule} - {guard.reason}")
            writer({"type": "progress", "step": step, "status": "error"})
            writer(
                {
                    "type": "error",
                    "message": f"SQL 被安全策略拦截：{guard.reason}",
                }
            )
            return {
                "error": guard.reason,
                "sql_guards": [guard_record(guard, "run")],
            }

        dw_mysql_repository = runtime.context["dw_mysql_repository"]

        # 扫描量在这里再判一次：修正后的 SQL 没有经过 validate_sql 的成本检查，
        # 如果只在校验节点判，模型在修正时把 where 去掉就能绕过
        try:
            plan = await dw_mysql_repository.explain(guard.sql)
        except Exception as e:
            logger.warning(f"SQL 执行前解析失败：{e}")
            writer({"type": "progress", "step": step, "status": "error"})
            writer({"type": "error", "message": f"SQL 无法执行：{e}"})
            return {"error": str(e), "sql_guards": [guard_record(guard, "run")]}

        cost = guard_plan(plan, guard.sql)
        if not cost.allowed:
            logger.warning(f"SQL 扫描量超限：{cost.reason}")
            writer({"type": "progress", "step": step, "status": "error"})
            writer({"type": "error", "message": f"SQL 被安全策略拦截：{cost.reason}"})
            return {
                "error": cost.reason,
                "sql_guards": [guard_record(cost, "run")],
            }

        # 计划告警不影响执行，只在执行前的日志里留一笔，方便事后定位为什么慢
        for warning in cost.warnings:
            logger.warning(f"SQL 执行计划告警：{warning}")

        # 真实数据库访问统一封装在仓储层，节点只负责从状态取 SQL 并触发执行
        started = time.perf_counter()
        try:
            result = await dw_mysql_repository.run(
                guard.sql, timeout_seconds=SQL_TIMEOUT_SECONDS
            )
        except TimeoutError:
            # 超时按普通错误返回，不往上抛：抛出去 SSE 会断流，前端连提示都拿不到
            message = (
                f"查询超时（超过 {SQL_TIMEOUT_SECONDS:.0f} 秒），"
                "请缩小时间范围或补充过滤条件"
            )
            logger.error(message)
            writer({"type": "progress", "step": step, "status": "error"})
            writer({"type": "error", "message": message})
            return {"error": message, "sql_guards": [guard_record(guard, "run")]}

        elapsed_ms = int((time.perf_counter() - started) * 1000)

        logger.info(f"SQL执行结果：{result}")
        writer({"type": "progress", "step": step, "status": "success"})
        # 把 SQL 一起回传给前端：多轮场景下用户需要确认"刚才那句话到底查了什么"
        # 注意回传的是实际执行的 guard.sql，可能比模型生成的多了 LIMIT
        writer({"type": "result", "data": result, "sql": guard.sql})

        return {
            "sql": guard.sql,
            "sql_guards": [guard_record(guard, "run")],
            "sql_elapsed_ms": elapsed_ms,
        }

    except Exception as e:
        logger.error(f"{step} failed: {e}")
        writer({"type": "progress", "step": step, "status": "error"})
        raise
