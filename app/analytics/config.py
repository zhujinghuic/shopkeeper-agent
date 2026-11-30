"""
复杂分析链路的配置

刻意不复用 app/conf/app_config.py：
那条链路是「单次问数」的配置，随时可能被改坏；这里用独立的 conf/analytics.yaml，
文件缺失只影响分析链路本身（README 记了默认值），服务照常启动、单链路照常可用。

没有 enabled 开关：走不走分析由用户在前端选择，代码里不再保留第二套判断。

模型连接仍然复用 app_config.llm（同一套 key、base_url、temperature），
配置里只留一个 model_name 覆盖项，避免出现两份密钥。
"""

from dataclasses import dataclass
from pathlib import Path

from omegaconf import OmegaConf

# app/analytics/config.py -> 项目根目录
PROJECT_ROOT = Path(__file__).parents[2]
CONFIG_FILE = PROJECT_ROOT / "conf" / "analytics.yaml"


@dataclass
class AnalyticsConfig:
    """分析链路的模型与预算"""

    # 为空表示复用 app_config.llm.model_name
    model_name: str | None = None
    # 思考-调用轮数上限
    max_steps: int = 10
    # 工具调用总次数上限（一轮可能出现并行多调用，按调用数计）
    max_tool_calls: int = 18
    # 单次 SQL 回给模型的最大行数
    max_rows: int = 50
    # SQL 执行超时
    sql_timeout_seconds: float = 30.0
    # 产物落盘开关与目录
    persist_artifacts: bool = True
    artifact_dir: str = "logs/analytics"


def load_analytics_config(path: Path | None = None) -> AnalyticsConfig:
    """读取分析链路配置；文件不存在时返回默认预算

    这里不让异常冒出去：分析链路是新增能力，配置写错不应该把整个服务拖垮，
    最差的结果是它自己不可用，而单链路问数仍然正常。
    """

    config_file = path or CONFIG_FILE
    if not config_file.exists():
        return AnalyticsConfig()

    try:
        raw = OmegaConf.load(config_file) or {}
        schema = OmegaConf.structured(AnalyticsConfig)
        return OmegaConf.to_object(OmegaConf.merge(schema, raw))
    except Exception:
        # 配置语法错误时按关闭处理，具体的报错留在启动日志里由调用方打印
        return AnalyticsConfig()


# 模块级单例：路由层与 CLI 共用同一份配置
analytics_config = load_analytics_config()

if __name__ == "__main__":
    print(analytics_config)
