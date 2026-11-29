"""元数据配置一致性检查

只连 dw 一个库，不初始化 Qdrant / ES / Embedding —— 校验是纯结构对比，
没必要把整条构建链路的依赖都拉起来。

检查三类问题：
    1. yaml 里声明的表，dw 中不存在        -> 错误，构建时必崩
    2. yaml 里声明的字段，dw 中不存在      -> 错误，生成 SQL 时会报未知列
    3. dw 中有、yaml 里没声明的字段/表     -> 提示，模型永远不知道它存在

用法：
    python -m app.scripts.check_meta_config -c conf/meta_config.yaml

有错误时退出码为 1，只有提示时退出码为 0，方便挂到 CI 或 ELT 之后。
"""

import argparse
import asyncio
import sys
from pathlib import Path

from omegaconf import OmegaConf
from sqlalchemy import text

from app.clients.mysql_client_manager import dw_mysql_client_manager
from app.conf.meta_config import MetaConfig

# dw 里常有手工留的副本表，不该被当成"漏登记"报出来
SKIP_TABLE_KEYWORDS = ("_copy", "_bak", "_tmp", "_old", "_test")


def load_meta_config(path: Path) -> MetaConfig:
    """用和构建流程完全一致的方式解析 yaml，避免两套规则读出两种结果"""
    context = OmegaConf.load(path)
    schema = OmegaConf.structured(MetaConfig)
    return OmegaConf.to_object(OmegaConf.merge(schema, context))


async def fetch_dw_columns(schema: str) -> dict[str, dict[str, str]]:
    """一次取回 dw 全部字段，返回 {表名: {字段名: 主键标记}}

    比按表逐个 show columns 少打 N 次库，字段多了也不怕。
    """
    sql = text(
        """
        select table_name, column_name, column_key
        from information_schema.columns
        where table_schema = :schema
        order by table_name, ordinal_position
        """
    )
    async with dw_mysql_client_manager.session_factory() as session:
        rows = (await session.execute(sql, {"schema": schema})).fetchall()

    tables: dict[str, dict[str, str]] = {}
    for table_name, column_name, column_key in rows:
        tables.setdefault(table_name, {})[column_name] = column_key
    return tables


def diff(config: MetaConfig, dw_columns: dict[str, dict[str, str]]):
    """比对配置与真实结构，返回 (错误列表, 提示列表)"""
    errors: list[str] = []
    warnings: list[str] = []

    declared_tables = {table.name for table in config.tables or []}

    for table in config.tables or []:
        actual_columns = dw_columns.get(table.name)
        if actual_columns is None:
            errors.append(f"[表缺失] {table.name} 在 dw 中不存在")
            continue

        declared_columns = {column.name for column in table.columns}
        for column in table.columns:
            if column.name not in actual_columns:
                errors.append(f"[字段缺失] {table.name}.{column.name} 在 dw 中不存在")
                continue
            # 反向不查：联合主键里的第二个字段，建模上常写成 foreign_key，是合理的
            if column.role == "primary_key" and actual_columns[column.name] != "PRI":
                errors.append(
                    f"[主键不符] {table.name}.{column.name} 标为 primary_key，但库里不是主键"
                )

        for column_name in sorted(set(actual_columns) - declared_columns):
            warnings.append(
                f"[字段未登记] {table.name}.{column_name} 存在于 dw，但 yaml 没有声明"
            )

    for table_name in sorted(set(dw_columns) - declared_tables):
        if any(keyword in table_name for keyword in SKIP_TABLE_KEYWORDS):
            continue
        warnings.append(f"[表未登记] dw.{table_name} 没有出现在 yaml 里")

    return errors, warnings


async def check(config_path: Path, schema: str = "dw") -> int:
    config = load_meta_config(config_path)
    dw_columns = await fetch_dw_columns(schema)

    errors, warnings = diff(config, dw_columns)

    print(f"配置：{config_path}")
    print(f"范围：{schema} 库 {len(dw_columns)} 张表 / yaml 声明 "
          f"{len(config.tables or [])} 张表")

    if not errors and not warnings:
        print("\n一致，没有发现问题")
        return 0

    for item in errors:
        print(f"  错误  {item}")
    for item in warnings:
        print(f"  提示  {item}")

    print(f"\n合计 {len(errors)} 个错误、{len(warnings)} 个提示")
    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="检查 meta_config.yaml 与数仓结构是否一致")
    parser.add_argument("-c", "--conf", required=True, help="元数据配置文件路径")
    parser.add_argument("-s", "--schema", default="dw", help="要比对的数仓库名，默认 dw")
    args = parser.parse_args()

    async def run() -> int:
        # init 和 close 必须在同一个事件循环里，否则 engine 会绑到已关闭的 loop 上
        dw_mysql_client_manager.init()
        try:
            return await check(Path(args.conf), args.schema)
        finally:
            await dw_mysql_client_manager.close()

    return asyncio.run(run())


if __name__ == "__main__":
    raise SystemExit(main())
