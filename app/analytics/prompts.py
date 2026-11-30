"""
分析链路提示词组装

模板全部放在 prompts/analyst_system.prompt，运行时只注入变量：
日期、预算、以及 registry 渲染出来的指标目录与事实表清单。

指标和维度会随 registry 变，所以不写死在模板里——加一个指标就要改一次提示词，
改漏了模型就会去编。

注意：模板用 {} 做插值，正文里如果需要字面花括号（例如 JSON 示例），必须写成 {{}}。
"""

from datetime import date

from langchain_core.prompts import PromptTemplate

from app.analytics.registry import render_catalog, render_tables
from app.prompt.prompt_loader import load_prompt


def build_system_prompt(
    today: date | None = None, max_steps: int = 12, max_tool_calls: int = 18
) -> str:
    """拼出完整的系统提示词

    today 可注入，便于回归测试固定「今天」，否则模型对「今年」的理解会随运行日期漂移。
    max_steps / max_tool_calls 写进提示词，配合中间件的硬上限：提前告诉模型余量，
    它才会主动收尾，而不是跑到上限被掐断、一行结论都没有。
    """

    current = today or date.today()
    prompt = PromptTemplate(
        template=load_prompt("analyst_system"),
        input_variables=[
            "today",
            "year",
            "max_steps",
            "max_tool_calls",
            "wrap_up_step",
            "wrap_up_call",
            "catalog",
            "tables",
        ],
    )
    return prompt.format(
        today=current.isoformat(),
        year=current.year,
        max_steps=max_steps,
        max_tool_calls=max_tool_calls,
        # 提前 4 轮提示收尾，与正文「第 N 次调用之后必须提交」形成同一个节奏
        wrap_up_step=max(2, max_steps - 4),
        wrap_up_call=max(2, max_tool_calls // 2),
        catalog=render_catalog(),
        tables=render_tables(),
    )
