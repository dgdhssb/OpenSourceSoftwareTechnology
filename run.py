"""可移动的本机启动入口。只向独立虚拟环境安装依赖，不使用系统 site-packages。"""
import argparse
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
OFFLINE = ROOT / "offline"
LINUX_WHEELS = OFFLINE / "linux-cp310-x64"


def supports_offline():
    return (sys.platform == "linux" and sys.implementation.name == "cpython"
            and sys.version_info[:2] == (3, 10) and platform.machine() == "x86_64"
            and platform.libc_ver()[0] == "glibc" and (LINUX_WHEELS / "requirements.lock").is_file())


def pip_wheel():
    wheels = list(OFFLINE.glob("pip-*-py3-none-any.whl"))
    if len(wheels) != 1:
        raise SystemExit("安装工具缺失。请完整解压仓库或按 README 手动安装。")
    expected = (OFFLINE / "pip.sha256").read_text("ascii").split()[0]
    if hashlib.sha256(wheels[0].read_bytes()).hexdigest() != expected:
        raise SystemExit("安装工具校验失败，请重新下载。")
    return wheels[0]


def bootstrap():
    local = supports_offline()
    req = LINUX_WHEELS / "requirements.lock" if local else ROOT / "requirements.txt"
    signature = hashlib.sha256(
        req.read_bytes() + (ROOT / "requirements.txt").read_bytes() +
        str((sys.version_info[:2], platform.machine(), str(ROOT))).encode()
    ).hexdigest()
    if os.name == "nt":
        env = ROOT / ".venv-windows"
        python = env / "Scripts" / "python.exe"
    else:
        # 不在 /mnt/c 或 /mnt/d 上安装虚拟环境，避免跨系统的权限与 I/O 问题。
        location = hashlib.sha256(os.fsencode(ROOT)).hexdigest()[:16]
        env = Path.home() / ".cache" / "tracewrite" / location / f"py{sys.version_info.major}{sys.version_info.minor}"
        python = env / "bin" / "python"
    stamp = env / "installed.sha256"
    if python.is_file() and stamp.is_file() and stamp.read_text().strip() == signature:
        return python
    print("正在创建独立运行环境…", flush=True)
    venv.EnvBuilder(with_pip=False, symlinks=os.name != "nt").create(env)
    proc_env = dict(os.environ, PYTHONPATH=str(pip_wheel()), PYTHONNOUSERSITE="1",
                    PIP_DISABLE_PIP_VERSION_CHECK="1")
    command = [str(python), "-m", "pip", "install", "--no-input", "--no-compile", "--disable-pip-version-check"]
    if local:
        print("使用随仓库提供的 Ubuntu 22.04 离线依赖。", flush=True)
        command += ["--no-index", "--find-links", str(LINUX_WHEELS), "--require-hashes", "--only-binary=:all:"]
    else:
        print("此平台首次运行需联网安装 requirements.txt 中的依赖。", flush=True)
    subprocess.run([*command, "-r", str(req)], check=True, env=proc_env)
    subprocess.run([str(python), "-m", "pip", "check"], check=True, env=proc_env)
    stamp.write_text(signature + "\n", encoding="ascii")
    return python


def ai_options(prompt):
    # 仅在安装完成后的服务进程读取。私有配置与源码、演示数据分开。
    config = ROOT / "data" / "ai.local.json"
    if prompt:
        if not sys.stdin.isatty():
            raise SystemExit("请从交互式终端运行 --ai。")
        endpoint = input("百炼兼容接口地址（留空使用公共接口） ").strip()
        secret = getpass.getpass("API Key（隐藏输入，回车跳过 AI） ").strip()
        os.environ["TRACE_AI_KEY"] = secret
        os.environ["TRACE_AI_BASE"] = endpoint or "https://dashscope.aliyuncs.com/compatible-mode/v1"
    elif config.is_file() and not os.environ.get("TRACE_AI_KEY"):
        try:
            fields = json.loads(config.read_text("utf-8-sig"))
            address = fields["base_url"].strip()
            key = fields["api_key"].strip()
            if not address or not key:
                raise ValueError()
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            raise SystemExit("请检查 data/ai.local.json 中的 base_url 和 api_key。") from None
        os.environ.update(TRACE_AI_BASE=address, TRACE_AI_KEY=key)


def main():
    os.chdir(ROOT)
    cli = argparse.ArgumentParser(description="溯文 · 本机启动")
    cli.add_argument("--port", type=int, default=8765, help="本机端口，默认 8765")
    cli.add_argument("--ai", action="store_true", help="在终端输入本次使用的百炼地址和密钥")
    cli.add_argument("--test", action="store_true", help="运行隔离测试后退出")
    cli.add_argument("--ready", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    if not 1 <= args.port <= 65535:
        cli.error("端口范围为 1 到 65535。")
    if sys.version_info < (3, 10):
        raise SystemExit("需要 Python 3.10 或以上版本。")
    if not args.ready:
        try:
            python = bootstrap()
        except (subprocess.CalledProcessError, OSError) as exc:
            raise SystemExit(f"依赖准备失败（{type(exc).__name__}），请查看上方提示及 README 的故障排查。")
        os.environ.pop("PYTHONPATH", None)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        cmd = [str(python), "-X", "utf8", str(Path(__file__).resolve()), "--ready", *sys.argv[1:]]
        if os.name == "nt":
            return subprocess.call(cmd)
        os.execv(cmd[0], cmd)
    if args.test:
        import unittest
        os.environ.pop("TRACE_AI_KEY", None)
        suite = unittest.defaultTestLoader.discover("tests")
        return int(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
    if not (ROOT / "web" / "dist" / "index.html").is_file():
        raise SystemExit("缺少 web/dist/index.html，请完整下载仓库或按 README 构建网页。")
    os.environ.setdefault("TRACE_COURSE_DEMO", "1")
    ai_options(args.ai)
    import uvicorn
    print(f"服务启动完成后，在浏览器访问 http://127.0.0.1:{args.port}/ 。按 Ctrl+C 停止。", flush=True)
    uvicorn.run("server.main:app", host="127.0.0.1", port=args.port)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
