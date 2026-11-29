"""
MCP Server 入口

通过 stdio 启动，由宿主进程（Claude Desktop、Cursor 等）拉起：

    python -m app.mcp_server

环境变量：
    MCP_STDIO       默认置为 1，让日志走 stderr，避免污染 JSON-RPC 通道
    MCP_TRANSPORT   传输方式，默认 stdio；远程调试可用 streamable-http
"""

import os
import sys

# 必须早于 app.* 的导入：log.py 在模块导入时就会决定日志 sink，
# 而 stdio 模式用 stdout 收发协议消息，任何写进 stdout 的日志都会打断协议。
os.environ.setdefault("MCP_STDIO", "1")

# 宿主把 stderr 接成管道时，Windows 默认按 GBK 编码，日志里的中文会变成乱码。
# reconfigure 改的是同一个流对象，loguru 在导入时绑定的 sink 也会跟着生效。
sys.stderr.reconfigure(encoding="utf-8")

from app.mcp_server.tools import server  # noqa: E402  依赖上面的环境变量先就位


def main() -> None:
    transport = os.getenv("MCP_TRANSPORT", "stdio")
    server.run(transport=transport)


if __name__ == "__main__":
    main()
