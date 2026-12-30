"""在指定的独立目录生成 Windows x64 程序。仅打包白名单内资源，不读取本地配置。"""

import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]).resolve()
if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
    raise SystemExit("此脚本需在 Windows x64 运行")
if (out / "dist/agent-usage").exists():
    raise SystemExit("请指定新的构建目录，已有程序和本机账本不会被覆盖")
out.mkdir(exist_ok=True, parents=True)
cmd = [
    sys.executable,
    "-m",
    "PyInstaller",
    "--name",
    "agent-usage",
    "--onedir",
    "--noupx",
    "--distpath",
    str(out / "dist"),
    "--workpath",
    str(out / "build"),
    "--specpath",
    str(out),
]
for path in (
    "web",
    "usage/catalog.json",
    "plugins/.codex-plugin/plugin.json",
    "plugins/.claude-plugin/plugin.json",
):
    origin = root / path
    cmd += [
        "--add-data",
        str(origin)
        + os.pathsep
        + (path if origin.is_dir() else Path(path).parent.as_posix()),
    ]
subprocess.run([*cmd, str(root / "agent_usage.py")], cwd=root, check=True)
dest = out / "dist/agent-usage"
for name in ("README.md", "config.example.json"):
    if (root / name).exists():
        shutil.copyfile(root / name, dest / name)
shutil.copytree(root / "licenses", dest / "licenses")
for filename in ("agent-usage.mjs", "agent_usage_sdk.py"):
    shutil.copyfile(root / "plugins" / filename, dest / filename)
for name, args in (("Start", "serve"), ("Setup-Plugins", "bundle")):
    (dest / (name + ".cmd")).write_bytes(
        (
            '@echo off\r\ncd /d "%~dp0"\r\n"%~dp0agent-usage.exe" '
            + args
            + (
                '\r\nif not errorlevel 1 start "" "%~dp0data\\clients"'
                if name == "Setup-Plugins"
                else ""
            )
            + "\r\nif errorlevel 1 pause\r\n"
        ).encode("ascii")
    )
