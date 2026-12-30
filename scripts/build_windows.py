"""在指定的独立目录生成 Windows x64 程序。仅打包白名单内资源，不读取本地配置。"""

import os
from importlib import metadata
from pathlib import Path
import platform
import shutil
import ssl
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
# 部分 Python Windows 发行版会在创建 SSLContext 时读取随附的根证书拒绝列表。
# 保留解释器自带的限制，避免打包后 HTTPS 初始化因缺少此资源而失败。
denied = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
if denied.is_file():
    raw = denied.read_bytes()
    if b"PRIVATE KEY" in raw or b"BEGIN TRUSTED CERTIFICATE" not in raw:
        raise SystemExit("TLS 运行时资源格式异常")
    cmd += ["--add-data", str(denied) + os.pathsep + "."]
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
# 百度官方 SDK 的 wheel 没有包含其许可证，仓库保留上游许可；依赖许可随实际安装版本打包。
for package in (
    "future",
    "six",
    "pycryptodome",
    "crc32c",
    "aliyun-python-sdk-core",
    "tencentcloud-sdk-python-common",
    "volcengine",
    "pytz",
    "PyYAML",
    "requests",
    "urllib3",
    "certifi",
    "idna",
    "charset-normalizer",
    "jmespath",
    "cryptography",
    "cffi",
    "pycparser",
):
    dist = metadata.distribution(package)
    for rel in dist.files or ():
        if ".dist-info" in str(rel) and rel.name.startswith("LICENSE"):
            target = dest / "licenses" / package / Path(*rel.parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(rel), target)
shutil.copyfile(root / "scripts/install_daily.ps1", dest / "install_daily.ps1")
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
