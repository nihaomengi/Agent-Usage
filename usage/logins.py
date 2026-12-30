"""用户主动发起的官方浏览器登录。既不读取第三方登录文件，也不接收网页登录密码。"""

import os
from pathlib import Path
import subprocess
import threading
import time

from . import google_usage
from .store import home


def executable(kind):
    if kind == "antigravity":
        return google_usage.agy_path()
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    if kind == "codex":
        roots = [local / "OpenAI/Codex/bin"]
        options = [p for root in roots for p in root.glob("*/codex.exe") if p.is_file()]
        if options:
            return max(options, key=lambda p: p.stat().st_mtime_ns)
        paths = [
            Path.home() / ".local/bin/codex",
            Path("/usr/local/bin/codex"),
            Path("/opt/homebrew/bin/codex"),
        ]
    elif kind == "gemini":
        paths = [
            p / "Google/Cloud SDK/google-cloud-sdk/bin/gcloud.cmd"
            for p in (
                local,
                Path(os.getenv("ProgramFiles", r"C:\Program Files")),
                Path(os.getenv("ProgramFiles(x86)", r"C:\Program Files (x86)")),
            )
        ]
        paths.extend(
            [
                Path.home() / "google-cloud-sdk/bin/gcloud",
                Path("/usr/bin/gcloud"),
                Path("/usr/local/bin/gcloud"),
            ]
        )
    else:
        return None
    # 只接受固定安装位置。禁止把请求参数、工作目录或任意 PATH 命中当成登录程序。
    return next((p for p in paths if p.is_absolute() and p.is_file()), None)


def run(kind, args, timeout, read=False):
    exe = executable(kind)
    if not exe:
        raise ValueError("未检测到官方登录工具")
    result = subprocess.run(
        [str(exe), *args],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE if read else subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=home(),
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise PermissionError("未完成授权")
    if read:
        return result.stdout.decode("ascii").strip()


def google_access():
    value = run("gemini", ["auth", "print-access-token", "--quiet"], 25, True)
    if not value or len(value) > 8192 or any(c.isspace() for c in value):
        raise PermissionError("未获得访问令牌")
    return value


class Logins:
    """授权可跨越多个 HTTP 请求。每个客户端只允许一个进程，五分钟后结束等待。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}

    def state(self):
        with self.lock:
            return {k: dict(v) for k, v in self.jobs.items()}

    def start(self, kind):
        if kind not in ("codex", "antigravity", "gemini") or not executable(kind):
            raise ValueError("未检测到官方登录工具")
        with self.lock:
            if self.jobs.get(kind, {}).get("status") == "waiting":
                return
            self.jobs[kind] = dict(status="waiting", at=int(time.time()))

        def wait():
            try:
                args = ["auth", "login", "--quiet"] if kind == "gemini" else ["login"]
                run(kind, args, 300)
                status = "done"
            except Exception:
                status = "failed"
            with self.lock:
                self.jobs[kind] = dict(status=status, at=int(time.time()))

        threading.Thread(target=wait, daemon=True).start()
