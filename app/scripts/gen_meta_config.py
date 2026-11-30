"""元数据配置骨架生成

从 dw 的 information_schema 读出真实表结构，生成 meta_config.yaml 的骨架。
机器能查到的部分（表名、字段名、类型、主键）自动填，机器猜不出的部分
（description、alias、sync）留占位符，人只需要补这三样。

role 的猜测规则：
    primary_key  库里的主键成员
    foreign_key  以 _id 结尾但不是本表主键
    measure      数值类型且名字命中度量关键词（amount / quantity / price ...）
    dimension    其余

用法：
    python -m app.scripts.gen_meta_config                              # 打印到屏幕，先看
    python -m app.scripts.gen_meta_config -o conf/meta_config.yaml     # 全量覆盖写文件
    python -m app.scripts.gen_meta_config -o conf/meta_config.yaml --merge
                                                                       # 只补缺失的表和字段

--merge 是只增不改：已有的表、字段、description、alias、sync 全部原样保留，
只把 dw 里新增的表和字段追加进来。加表加字段时用这个，别用全量覆盖。

生成后必须把 description 里的 TODO 补掉再跑 build —— 带 TODO 的描述会被
写进 Qdrant 向量，检索质量会明显变差。
"""

import argparse
import asyncio
from pathlib import Path

from omegaconf import OmegaConf
from sqlalchemy import text

from app.clients.mysql_client_manager import dw_mysql_client_manager

# dw 里手工留的副本表不该被生成进配置
SKIP_TABLE_KEYWORDS = ("_copy", "_bak", "_tmp", "_old", "_test")

FACT_TABLE_PREFIX = ("fact_", "dwd_", "dws_", "ads_")

MEASURE_NAME_HINTS = (
    "amount",
    "quantity",
    "qty",
    "price",
    "count",
    "total",
    "sum",
    "cost",
    "revenue",
    "num",
    "score",
)

NUMERIC_TYPES = (
    "int",
    "bigint",
    "smallint",
    "tinyint",
    "mediumint",
    "decimal",
    "numeric",
    "float",
    "double",
)

HEADER = """\
# 元数据配置
#
# 结构部分（表名 / 字段名 / role）可以由 app/scripts/gen_meta_config.py 从 dw 生成，
# description / alias / sync 必须人工补充，机器猜不出来：
#   - description 会进 Qdrant 向量，是字段语义召回的主要依据
#   - alias 是业务口语到字段名的桥，决定「销售额」能不能命中 order_amount
#   - sync 决定字段值要不要进 ES 全文索引，枚举值少的维度才开
#
# 改完跑一次一致性检查：
#   python -m app.scripts.check_meta_config -c conf/meta_config.yaml

"""


def guess_table_role(table_name: str) -> str:
    return "fact" if table_name.startswith(FACT_TABLE_PREFIX) else "dim"


def collect_single_primary_keys(
    tables: dict[str, list[tuple[str, str, str]]],
) -> set[str]:
    """收集所有"单列主键"的字段名，用来识别联合主键里的外键列"""
    names: set[str] = set()
    for columns in tables.values():
        primary = [column for column in columns if column[2] == "PRI"]
        if len(primary) == 1:
            names.add(primary[0][0])
    return names


def guess_column_role(
    column_name: str,
    column_key: str,
    data_type: str,
    primary_key_count: int,
    single_pk_names: set[str],
) -> str:
    if column_key == "PRI":
        # 联合主键里指向别的维度表的那一列（如 fact_order.product_id），
        # 标成 foreign_key 更能提示模型"这里可以 join dim_product"
        if primary_key_count > 1 and column_name in single_pk_names:
            return "foreign_key"
        return "primary_key"
    if column_name.endswith("_id"):
        return "foreign_key"
    if data_type in NUMERIC_TYPES and any(
        hint in column_name for hint in MEASURE_NAME_HINTS
    ):
        return "measure"
    return "dimension"


async def fetch_table_columns(schema: str) -> dict[str, list[tuple[str, str, str]]]:
    """返回 {表名: [(字段名, 数据类型, 主键标记), ...]}，字段保持库里的原始顺序"""
    sql = text(
        """
        select table_name, column_name, data_type, column_key
        from information_schema.columns
        where table_schema = :schema
        order by table_name, ordinal_position
        """
    )
    async with dw_mysql_client_manager.session_factory() as session:
        rows = (await session.execute(sql, {"schema": schema})).fetchall()

    tables: dict[str, list[tuple[str, str, str]]] = {}
    for table_name, column_name, data_type, column_key in rows:
        if any(keyword in table_name for keyword in SKIP_TABLE_KEYWORDS):
            continue
        tables.setdefault(table_name, []).append((column_name, data_type, column_key))
    return tables


def build_skeleton(tables: dict[str, list[tuple[str, str, str]]]) -> dict:
    """把库结构转成 meta_config 的字典形态"""
    single_pk_names = collect_single_primary_keys(tables)

    table_items = []
    for table_name in sorted(tables):
        primary_key_count = sum(1 for column in tables[table_name] if column[2] == "PRI")
        columns = [
            {
                "name": column_name,
                # role 是猜测值，主键、外键基本可靠，measure 和 dimension 需要人工确认
                "role": guess_column_role(
                    column_name,
                    column_key,
                    data_type,
                    primary_key_count,
                    single_pk_names,
                ),
                "description": f"TODO 待补充：{column_name} 的业务含义",
                "alias": [],
                "sync": False,
            }
            for column_name, data_type, column_key in tables[table_name]
        ]
        table_items.append(
            {
                "name": table_name,
                "role": guess_table_role(table_name),
                "description": f"TODO 待补充：{table_name} 的业务定位",
                "columns": columns,
            }
        )

    # metrics 没法从结构推出来，留空，由人写
    return {"tables": table_items, "metrics": []}


def merge_skeleton(existing: dict, skeleton: dict) -> tuple[dict, int, int]:
    """只增不改地合并，返回 (合并结果, 新增表数, 新增字段数)"""
    existing.setdefault("tables", [])
    existing.setdefault("metrics", [])

    by_name = {table["name"]: table for table in existing["tables"]}
    new_tables = 0
    new_columns = 0

    for table in skeleton["tables"]:
        current = by_name.get(table["name"])
        if current is None:
            existing["tables"].append(table)
            by_name[table["name"]] = table
            new_tables += 1
            continue

        # 已有表：只补它没有的字段，已有字段的描述、别名、sync 一律不动
        current.setdefault("columns", [])
        existing_columns = {column["name"] for column in current["columns"]}
        for column in table["columns"]:
            if column["name"] not in existing_columns:
                current["columns"].append(column)
                new_columns += 1

    return existing, new_tables, new_columns


def to_yaml(data: dict) -> str:
    return HEADER + OmegaConf.to_yaml(OmegaConf.create(data), resolve=True)


async def run(schema: str, output: Path | None, merge: bool) -> int:
    dw_mysql_client_manager.init()
    try:
        tables = await fetch_table_columns(schema)
    finally:
        await dw_mysql_client_manager.close()

    if not tables:
        print(f"{schema} 库里没有可用的表")
        return 1

    skeleton = build_skeleton(tables)

    if merge:
        if output is None:
            print("--merge 需要配合 -o 指定已有配置文件")
            return 1
        if output.exists():
            existing = OmegaConf.to_container(OmegaConf.load(output), resolve=True)
            merged, new_tables, new_columns = merge_skeleton(dict(existing), skeleton)
            content = to_yaml(merged)
            output.write_text(content, encoding="utf-8")
            print(f"已合并到 {output}")
            print(f"新增 {new_tables} 张表、{new_columns} 个字段；原有内容未改动")
            if not new_tables and not new_columns:
                print("结构和现有配置完全一致，没有需要补的")
        else:
            output.write_text(to_yaml(skeleton), encoding="utf-8")
            print(f"{output} 不存在，已按全量骨架生成")
        return 0

    content = to_yaml(skeleton)

    if output is None:
        print(content)
        return 0

    output.write_text(content, encoding="utf-8")
    column_total = sum(len(columns) for columns in tables.values())
    print(f"已生成 {output}：{len(tables)} 张表、{column_total} 个字段")
    print("下一步：补掉所有 TODO 的 description，补 alias，确认 role 和 sync")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="从数仓结构生成 meta_config.yaml 骨架")
    parser.add_argument("-s", "--schema", default="dw", help="数仓库名，默认 dw")
    parser.add_argument("-o", "--output", help="输出文件，不填则打印到屏幕")
    parser.add_argument(
        "--merge",
        action="store_true",
        help="只补缺失的表和字段，保留已有内容（加表加字段时用这个）",
    )
    args = parser.parse_args()

    output = Path(args.output) if args.output else None
    return asyncio.run(run(args.schema, output, args.merge))


if __name__ == "__main__":
    raise SystemExit(main())
