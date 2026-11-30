"""
指标口径查询服务

MCP 的 get_metric 工具用它读取指标元数据。和问数链路共用 MetaMySQLRepository，
不另建一套访问逻辑，避免两处口径描述慢慢分叉。
"""

from app.entities.metric_info import MetricInfo
from app.repositories.mysql.meta.meta_mysql_repository import MetaMySQLRepository


class MetricService:
    """只读的指标口径查询"""

    def __init__(self, meta_mysql_repository: MetaMySQLRepository):
        self.meta_mysql_repository = meta_mysql_repository

    async def search(self, keyword: str = "", limit: int = 20) -> list[dict]:
        """按关键词查指标，返回可以直接交给模型阅读的扁平结构"""

        metrics = await self.meta_mysql_repository.search_metrics(keyword, limit)
        return [self._to_dict(metric) for metric in metrics]

    @staticmethod
    def _to_dict(metric: MetricInfo) -> dict:
        return {
            "id": metric.id,
            "name": metric.name,
            "description": metric.description,
            "alias": metric.alias,
            "relevant_columns": metric.relevant_columns,
        }
