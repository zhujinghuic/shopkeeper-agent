"""
一键刷新入口：ELT 同步 → 元数据校验 → 重建知识库

定时任务只跑这一条：

    python -m app.scripts.refresh

对应 README「场景一」：业务库数据变了，表结构没变。三步串行，任何一步失败
立即中止，不会带着错的配置去写 Qdrant / ES。

为什么校验插在中间而不是放最后：build 会用 yaml 里的字段去查 dw，字段对不上
会直接抛错；晚失败不如早失败，也避免把半套索引写进去。

用法：
    python -m app.scripts.refresh                     # 默认读 conf/meta_config.yaml
    python -m app.scripts.refresh -c 其它配置.yaml
    python -m app.scripts.refresh --skip-check        # 应急跳过校验，直接重建
    python -m app.scripts.refresh --etl-only          # 只同步数据，不动知识库
"""

import argparse
import asyncio
from pathlib import Path

from app.clients.mysql_client_manager import dw_mysql_client_manager
from app.scripts.build_meta_knowledge import build
from app.scripts.check_meta_config import check
from elt.run_etl import run_all

# 从 app/scripts/refresh.py 上两级回到项目根目录，默认配置直接在 conf 下
DEFAULT_CONF = Path(__file__).parents[2] / "conf" / "meta_config.yaml"


async def refresh(conf: Path, skip_check: bool = False, etl_only: bool = False) -> int:
    # 1. ELT：22 个转换脚本全量覆盖，每张表先 DELETE 再 INSERT，天然幂等
    print("=" * 56)
    print("[1/3] ELT 同步 dw")
    print("=" * 56)
    done = await run_all()
    if not done:
        print("[fail] elt/sql 下没有可执行的脚本")
        return 1
    if etl_only:
        print("\n--etl-only 已生效，跳过校验与构建")
        return 0

    # 2. 校验：yaml 声明了但库里没有会返回 1，这类错误必须挡住，否则 build 必挂
    if not skip_check:
        print("\n" + "=" * 56)
        print("[2/3] 校验 meta_config 与 dw 结构")
        print("=" * 56)
        # check 内部不建连接，init 与 close 必须留在同一个事件循环里
        dw_mysql_client_manager.init()
        try:
            code = await check(conf)
        finally:
            await dw_mysql_client_manager.close()
        if code != 0:
            print("\n[fail] 元数据与 dw 不一致，已中止，知识库保持原样")
            return code
    else:
        print("\n[2/3] 已跳过校验（--skip-check）")

    # 3. 构建：字段/指标写 Qdrant，枚举取值写 ES，全量重建
    print("\n" + "=" * 56)
    print("[3/3] 重建元数据知识库")
    print("=" * 56)
    await build(conf)

    print("\n[ok] 刷新完成")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="ELT + 校验 + 重建知识库，一条命令跑完")
    parser.add_argument("-c", "--conf", default=str(DEFAULT_CONF), help="元数据配置文件路径")
    parser.add_argument("--skip-check", action="store_true", help="跳过一致性校验")
    parser.add_argument("--etl-only", action="store_true", help="只跑 ELT，不校验也不建库")
    args = parser.parse_args()

    try:
        return asyncio.run(refresh(Path(args.conf), args.skip_check, args.etl_only))
    except Exception as exc:  # noqa: BLE001 打印原始异常，定时任务日志里能直接定位
        print(f"[fail] {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
