"""
数仓 MySQL 仓储

这一层对应文档里的 DW Repository，职责是到真实数仓中补齐配置文件里
没有显式维护的信息，例如字段类型和字段示例值。Service 层只关心
“需要哪些信息”，具体怎样查数仓由仓储层统一封装
SQL 生成闭环中的数据库环境读取 SQL 校验和最终查询执行也集中放在这里
"""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.serialization import rows_to_jsonable, to_jsonable


class DWMySQLRepository:
    """负责查询数仓真实表结构和字段样例值"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_column_types(self, table_name: str) -> dict[str, str]:
        """查询整张表的字段类型，作为 ColumnInfo.type 的真实来源"""
        sql = f"show columns from {table_name}"
        result = await self.session.execute(text(sql))
        result_dict = result.mappings().fetchall()
        return {row["Field"]: row["Type"] for row in result_dict}

    async def get_column_values(
        self, table_name: str, column_name: str, limit: int = 10
    ) -> list:
        """抽样查询字段示例值，供元数据入库和后续检索链路复用"""
        sql = f"select distinct {column_name} from {table_name} limit {limit}"
        result = await self.session.execute(text(sql))
        # 时间列返回 datetime、金额列返回 Decimal，都要转成基础类型才能写进 JSON 列
        return [to_jsonable(row[0]) for row in result.fetchall()]

    async def get_db_info(self):
        """读取当前数仓数据库的方言和版本，供 SQL 生成提示词使用"""

        sql = "select version()"
        result = await self.session.execute(text(sql))
        version = result.scalar()

        # dialect 来自 SQLAlchemy 当前绑定的数据库方言，例如 mysql
        dialect = self.session.bind.dialect.name
        return {"dialect": dialect, "version": version}

    async def validate(self, sql: str):
        """用 EXPLAIN 让数据库提前解析 SQL，发现语法 表名 字段名等错误"""
        await self.explain(sql)

    async def explain(self, sql: str) -> list[dict]:
        """执行 EXPLAIN 并返回执行计划

        一次 EXPLAIN 同时满足两个用途：数据库解析不了就说明语法或字段有问题，
        解析成功则拿到每张表的 rows 估算，供扫描量守卫判断这条 SQL 有多贵。
        EXPLAIN 只做计划不扫数据，重复调用代价可以忽略。
        """

        result = await self.session.execute(text(f"explain {sql}"))
        return [dict(row) for row in result.mappings().fetchall()]

    async def run(self, sql: str, timeout_seconds: float | None = None) -> list[dict]:
        """执行最终 SQL，并把 SQLAlchemy 行对象转换成前端更易消费的字典列表

        DECIMAL / 日期等类型要先转成 float、str，
        否则 Decimal 既进不了 JSON 列，也无法 SSE 序列化成数字

        timeout_seconds 用来兜住慢查询：超时会取消这次等待并抛 TimeoutError，
        驱动侧随之关闭连接，不会让一条查询一直占着连接池。
        注意它取消的是客户端等待，数据库那条语句要等自己跑完或连接断开才结束。
        """

        query = self.session.execute(text(sql))
        result = (
            await asyncio.wait_for(query, timeout=timeout_seconds)
            if timeout_seconds
            else await query
        )
        return rows_to_jsonable([dict(row) for row in result.mappings().fetchall()])
