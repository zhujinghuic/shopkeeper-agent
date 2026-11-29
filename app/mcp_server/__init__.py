"""MCP Server 协议层

tools.py 定义工具，__main__.py 是 stdio 入口，业务链路全部复用 app.services 下的实现。

注意：本文件（以及包内其他模块的导入顺序）必须保持不 import 任何 app.* 模块。
`python -m app.mcp_server` 会先执行本文件、再执行 __main__.py，若在这里触发
app.core.log 的导入，日志 sink 会在 MCP_STDIO 设上之前就绑定到 stdout，
stdio 模式下第一条日志就会写进 JSON-RPC 通道，把协议打断。
"""
