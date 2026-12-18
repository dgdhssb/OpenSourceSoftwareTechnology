"""启动本机服务。可交互输入本次进程使用的百炼密钥。"""

from getpass import getpass
import os
import sys

import uvicorn


def main():
    if not os.environ.get("TRACE_AI_KEY", "").strip() and sys.stdin and sys.stdin.isatty():
        secret = getpass("百炼 API Key（输入时隐藏，直接回车仅使用本地功能）：").strip()
        if secret:
            os.environ["TRACE_AI_KEY"] = secret
    uvicorn.run("server.main:app", host="127.0.0.1", port=8765)


if __name__ == "__main__":
    main()
