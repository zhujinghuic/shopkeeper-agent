"""ELT 执行器：按文件名顺序执行 elt/sql 下的全部转换脚本

用法：
    python -m elt.run_etl          # 全量跑（10 -> 11 -> 12 -> 13 -> 20）
    python -m elt.run_etl 20       # 只跑文件名包含 "20" 的脚本
    python -m elt.run_etl 10 20    # 跑多个编号

约定（加表加字段时照这个来）：
- 文件名前缀就是执行顺序，补零对齐方便字符串排序
- 10~19 放维度，20+ 放事实，同类新增直接顺延编号（14_、21_…）
- 每个文件一个事务，文件内多条语句一起成功或一起回滚

数据直接从业务库 shop 读，不设贴源层：对当前这个体量的 demo，
中间多一层 raw 只是把同样全量的数据多搬一遍，查问题时还多一处要对照。
将来真要接 canal 做实时同步，再按需加回中间层即可，转换 SQL 只改 FROM 的表名。

脚本只负责「执行 + 打印」，不拼 SQL。转换逻辑全部在 .sql 里，
这样改口径是改 SQL，Review 和 diff 都看得见。
"""

import asyncio
import sys
from pathlib import Path

from sqlalchemy import text

from app.clients.mysql_client_manager import dw_mysql_client_manager

SQL_DIR = Path(__file__).resolve().parent / "sql"


def split_statements(sql: str) -> list[str]:
    """按分号切语句，同时丢掉整行注释和空行

    只处理本项目自己写的 SQL，不用考虑字符串字面量里带分号的极端情况。
    """
    body = "\n".join(
        line
        for line in sql.splitlines()
        if line.strip() and not line.strip().startswith("--")
    )
    return [stmt.strip() for stmt in body.split(";") if stmt.strip()]


async def run_file(path: Path) -> int:
    """执行单个 SQL 文件，返回执行的语句条数"""
    statements = split_statements(path.read_text(encoding="utf-8"))
    if not statements:
        return 0
    # 一个文件一个事务：DELETE 和 INSERT 之间失败不会留下空表
    async with dw_mysql_client_manager.engine.begin() as conn:
        for stmt in statements:
            await conn.execute(text(stmt))
    return len(statements)


async def run_all(keywords: list[str] | None = None) -> list[tuple[str, int]]:
    """按顺序跑完全部脚本，返回 [(文件名, 语句数)]"""
    files = sorted(SQL_DIR.glob("*.sql"))
    if keywords:
        files = [f for f in files if any(k in f.name for k in keywords)]
    if not files:
        return []

    dw_mysql_client_manager.init()
    done: list[tuple[str, int]] = []
    try:
        for path in files:
            count = await run_file(path)
            done.append((path.name, count))
            print(f"[ok] {path.name:<22} {count} 条")
    finally:
        await dw_mysql_client_manager.close()
    return done


def main() -> int:
    keywords = sys.argv[1:] or None
    try:
        done = asyncio.run(run_all(keywords))
    except Exception as exc:  # noqa: BLE001 直接抛出原始堆栈更利于定位是哪条 SQL 挂了
        print(f"[fail] {type(exc).__name__}: {exc}")
        return 1
    print(f"\n完成 {len(done)} 个脚本，共 {sum(n for _, n in done)} 条语句")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
