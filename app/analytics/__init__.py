"""
复杂分析链路（多步归因）

与 app/agent 的单链路问数并列存在，互不依赖：
    app/agent      一次查询：改写 → 召回 → 生成 SQL → 校验 → 执行 → 表格
    app/analytics  多次查询：确认前提 → 维度分解 → 下钻 → 交叉验证 → 结论报告

分层：
    router     HTTP 单入口，按 mode 分发（query / analysis）
    service    一次请求的资源、SSE 编排与落库
    engine     思考-调用循环（模型、预算、上下文瘦身）
    tools      模型可用的五个只读工具
    registry   指标与维度定义（口径唯一来源之一，另一处是 meta_config）
    sql_builder 受控 SQL 生成
    attribution 纯函数：贡献分解与可加和校验
    artifacts  中间结果仓库（上下文 offload）
"""

from app.analytics.config import analytics_config

__all__ = ["analytics_config"]
