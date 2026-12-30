"""本机应用。浏览器面板与第三方写入通道分离，不提供任意文件读取或转发接口。"""

import contextlib
import http.server
import json
import os
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from . import VERSION
from .store import (
    field,
    home,
    database,
    view,
    insert,
    ROOT,
    preferences,
    save_settings,
    catalog,
    CATALOG,
)
from .report import report, details
from .scan import scan
from .quotas import balances, refresh, snapshot
from . import prices, accounts, local_agents, logins

PORT = 43821
HOST = "127.0.0.1"
STATIC = {
    "/": ("index.html", "text/html"),
    "/connect.js": ("connect.js", "text/javascript"),
    "/app.js": ("app.js", "text/javascript"),
    "/app.css": ("app.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}


def plugin_config():
    cmd = sys.executable
    args = [] if getattr(sys, "frozen", False) else [str(ROOT / "agent_usage.py")]
    args.append("mcp")
    entry = {"command": cmd, "args": args}
    if os.name == "nt":
        statusline = subprocess.list2cmdline([cmd, *args[:-1], "agy-status"])
    else:
        import shlex

        statusline = shlex.join([cmd, *args[:-1], "agy-status"])
    return {
        **{
            client: json.dumps(
                {"mcpServers": {"agent-usage": entry}}, indent=2, ensure_ascii=False
            )
            for client in [
                "Qwen Code",
                "Kimi Code",
                "WorkBuddy",
                "CodeBuddy",
                "TRAE",
                "Cherry Studio",
                "Qoder",
                "iFlow CLI",
            ]
        },
        # Harness 原生通过 Cordis 加载 MCP，每台服务是一项插件配置。JSON 转义同时符合 YAML 双引号语法。
        "DeepSeek Harness": (
            "- id: mcp-agent-usage\n  name: '@deepseek-ai/dsh-mcp-client'\n  config:\n"
            "    serverName: agent-usage\n    transport: stdio\n    command: "
            + json.dumps(cmd, ensure_ascii=False)
            + "\n    args: "
            + json.dumps(args, ensure_ascii=False)
        ),
        "Antigravity": json.dumps(
            {"mcpServers": {"agent-usage": entry}}, indent=2, ensure_ascii=False
        ),
        "Antigravity CLI · 状态行": json.dumps(
            {
                "statusLine": {
                    "type": "command",
                    "command": statusline,
                    "stack_with_default": True,
                }
            },
            indent=2,
            ensure_ascii=False,
        ),
        "Gemini CLI": json.dumps(
            {"mcpServers": {"agent-usage": entry}}, indent=2, ensure_ascii=False
        ),
        "Codex": "[mcp_servers.agent-usage]\ncommand = "
        + json.dumps(cmd, ensure_ascii=False)
        + "\nargs = "
        + json.dumps(args, ensure_ascii=False),
        "Claude Code · Cursor · Gemini CLI": json.dumps(
            {"mcpServers": {"agent-usage": entry}}, indent=2, ensure_ascii=False
        ),
        "VS Code": json.dumps(
            {"servers": {"agent-usage": {"type": "stdio", **entry}}},
            indent=2,
            ensure_ascii=False,
        ),
        "OpenCode": json.dumps(
            {
                "mcp": {
                    "agent-usage": {
                        "type": "local",
                        "command": [cmd, *args],
                        "enabled": True,
                    }
                }
            },
            indent=2,
            ensure_ascii=False,
        ),
        "CC Switch": json.dumps(
            {"type": "stdio", **entry}, indent=2, ensure_ascii=False
        ),
    }


def bundle():
    """生成引用实际可执行文件的独立插件目录，用户原有客户端配置保持原样。"""
    import shutil

    dest = home() / "clients"
    package = dest / "agent-usage"
    package.mkdir(parents=True, exist_ok=True)
    snippets = plugin_config()
    generic = "Claude Code · Cursor · Gemini CLI"
    for client, name in (
        ("Codex", "codex.toml"),
        (generic, "mcp.json"),
        ("Antigravity", "antigravity-mcp_config.json"),
        ("Antigravity CLI · 状态行", "antigravity-settings.json"),
        ("Gemini CLI", "gemini-settings.json"),
        ("DeepSeek Harness", "deepseek-harness-mcp.yml"),
        ("Qwen Code", "qwen-settings.json"),
        ("Kimi Code", "kimi-mcp.json"),
        ("WorkBuddy", "workbuddy-mcp.json"),
        ("CodeBuddy", "codebuddy-mcp.json"),
        ("TRAE", "trae-mcp.json"),
        ("Cherry Studio", "cherry-studio-mcp.json"),
        ("Qoder", "qoder-mcp.json"),
        ("iFlow CLI", "iflow-settings.json"),
        ("OpenCode", "opencode.json"),
        ("VS Code", "vscode.json"),
        ("CC Switch", "cc-switch.json"),
    ):
        (dest / name).write_text(snippets[client] + "\n", "utf-8")
    for part in (".claude-plugin", ".codex-plugin"):
        (package / part).mkdir(exist_ok=True)
        shutil.copyfile(
            ROOT / "plugins" / part / "plugin.json", package / part / "plugin.json"
        )
    (package / ".mcp.json").write_text(snippets[generic] + "\n", "utf-8")
    return str(dest)


def token():
    path = home() / "ingest.token"
    if not path.exists():
        try:
            with os.fdopen(
                os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
            ) as f:
                f.write(secrets.token_urlsafe(32))
        except FileExistsError:
            pass
    key = path.read_text().strip()
    if len(key) < 32:
        raise ValueError("本机写入令牌损坏")
    return key


class Service(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, port):
        super().__init__((HOST, port), Handler)
        self.origin = f"http://{HOST}:{self.server_port}"
        self.guard = threading.Lock()
        self.clients_lock = threading.Lock()
        self.logins = logins.Logins()
        self.nonce = secrets.token_urlsafe(32)
        self.status = {"busy": False, "at": 0, "sources": [], "errors": []}
        with contextlib.closing(database()):
            self.key = token()
        from .cn_desktop import NAMES

        # 给用户提供固定的导入位置。目录只存用户主动放入的离线文件。
        for kind in NAMES:
            (home() / "inbox" / kind).mkdir(parents=True, exist_ok=True)

    def update(self, external=False):
        if not self.guard.acquire(blocking=False):
            return self.status
        self.status = {**self.status, "busy": True}
        try:
            with contextlib.closing(database()) as db:
                sources = scan(db)
                errors = refresh(db) if external else self.status["errors"]
                self.status = {
                    "busy": False,
                    "at": int(time.time()),
                    "sources": sources,
                    "errors": errors,
                }
        except Exception:
            self.status = {
                **self.status,
                "busy": False,
                "errors": ["本地采集异常，请检查配置文件和文件权限"],
            }
        finally:
            self.guard.release()
        return self.status

    def monitor(self):
        # 价目更新使用单独线程，不阻塞本地会话扫描，也不触发任何付费模型调用。
        def daily():
            while True:
                try:
                    if os.environ.get("AGENT_USAGE_OFFLINE") != "1":
                        with contextlib.closing(database()) as db:
                            prices.update(db)
                except (sqlite3.Error, OSError):
                    pass
                time.sleep(1800)

        threading.Thread(target=daily, daemon=True).start()
        while True:
            self.update()
            time.sleep(120)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, status=200, mime="application/json"):
        blob = (
            data
            if isinstance(data, bytes)
            else json.dumps(
                data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode()
        )
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(blob)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(blob)

    def do_GET(self):
        try:
            self.handle_request()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            OverflowError,
            IndexError,
        ) as e:
            self.send(
                {
                    "error": (
                        str(e)[:140]
                        if isinstance(e, ValueError)
                        else "请检查字段和数据类型"
                    )
                },
                400,
            )
        except (sqlite3.Error, OSError):
            self.send({"error": "无法读取账本，请检查路径、版本和文件权限"}, 503)
        except Exception:
            self.send({"error": "请求未能完成，请检查服务状态"}, 500)

    do_POST = do_GET

    def management(self, path, body):
        """管理操作仅向同源页面开放，不能通过 MCP、上报令牌或外部链接发起。"""
        if self.headers.get(
            "Origin"
        ) != self.server.origin or not secrets.compare_digest(
            self.headers.get("X-Usage-Session", ""), self.server.nonce
        ):
            return self.send({"error": "页面已过期，请重新载入。"}, 403)
        if not isinstance(body, dict) or set(body) - {"id", "action", "fields"}:
            return self.send({"error": "操作参数无效"}, 400)
        k, action = body.get("id"), body.get("action")
        lock = self.server.clients_lock if path == "/api/client" else self.server.guard
        if not lock.acquire(blocking=False):
            return self.send({"error": "正在同步，请稍后再试。"}, 409)
        try:
            with contextlib.closing(database()) as db:
                if path == "/api/client":
                    result = local_agents.change(
                        db, k, action, self.server.status["sources"], plugin_config()
                    )
                elif action == "login":
                    self.server.logins.start(k)
                    result = {"ok": True}
                else:
                    result = accounts.action(db, body)
                    if result.get("ok"):
                        # 批量查询中某个账户失败后，单独重试成功即移除它的过期提示。
                        name = next(
                            (r["name"] for r in accounts.profiles(db) if r["id"] == k),
                            None,
                        )
                        if name:
                            self.server.status = {
                                **self.server.status,
                                "errors": [
                                    s
                                    for s in self.server.status["errors"]
                                    if not s.startswith(name + " · ")
                                ],
                            }
            return self.send(result, 400 if "error" in result else 200)
        except Exception:
            return self.send(
                {"error": "操作未完成，请刷新检测并核对客户端、权限和配置格式。"}, 400
            )
        finally:
            lock.release()

    def handle_request(self):
        self.connection.settimeout(12)
        method = self.command
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        args = dict(urllib.parse.parse_qsl(url.query, max_num_fields=32))
        origin = self.server.origin
        if (
            self.headers.get("Host") != origin[7:]
            or self.headers.get("Origin", origin) != origin
        ):
            return self.send({"error": "仅允许同源访问"}, 403)
        if method == "GET" and path in STATIC:
            name, mime = STATIC[path]
            return self.send((ROOT / "web" / name).read_bytes(), mime=mime)
        if method == "GET" and path == "/health":
            return self.send({"app": "agent-usage", "version": VERSION})
        if path in ("/v1/events", "/v1/quota", "/v1/traces") and method == "POST":
            if not secrets.compare_digest(
                self.headers.get("Authorization", ""), "Bearer " + self.server.key
            ):
                return self.send({"error": "请核对写入令牌"}, 401)
        elif (
            self.headers.get("X-Agent-Usage") != "dashboard"
            or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
        ):
            return self.send({"error": "仅支持本机应用请求"}, 403)
        if method == "POST":
            size = int(self.headers.get("Content-Length", "0"))
            if (
                not 0 < size <= 4_000_000
                or self.headers.get_content_type() != "application/json"
            ):
                raise ValueError("请使用 4 MB 以内的 JSON")
            if path in ("/api/account", "/api/client"):
                if size > 24000 or url.query:
                    return self.send({"error": "请使用受支持的请求格式"}, 400)
                try:
                    body = json.loads(self.rfile.read(size))
                except ValueError:
                    return self.send({"error": "管理请求格式无效"}, 400)
                return self.management(path, body)
            body = json.loads(self.rfile.read(size))
            if path == "/api/desktop-import":
                from .cn_desktop import import_text

                with contextlib.closing(database()) as db:
                    return self.send(import_text(db, body))
            if path == "/api/scan":
                if "provider" in body:
                    # 单平台刷新不触发其他账号请求，也不将表单密钥放入常驻状态。
                    provider = field(body["provider"], 40)
                    if not provider:
                        raise ValueError("缺少查询来源")
                    with contextlib.closing(database()) as db:
                        return self.send(
                            {"errors": refresh(db, provider, body.get("temporary_key"))}
                        )
                return self.send(self.server.update(bool(body.get("external"))))
        with contextlib.closing(database()) as db:
            if method == "GET":
                if path == "/api/clients":
                    snippets = plugin_config()
                    return self.send(
                        {
                            "clients": local_agents.describe(
                                db, self.server.status["sources"], snippets
                            ),
                            "cc": local_agents.cc_url(snippets),
                        }
                    )
                if path == "/api/logins":
                    return self.send(self.server.logins.state())
                if path == "/api/status":
                    return self.send(
                        {
                            **self.server.status,
                            "nonce": self.server.nonce,
                            "logins": self.server.logins.state(),
                            "version": VERSION,
                            "prefs": preferences(db),
                            "catalog": catalog(),
                            "catalog_date": CATALOG["as_of"],
                            "price_status": prices.status(db),
                            "plugin": plugin_config(),
                            "data_dir": str(home()),
                        }
                    )
                if path == "/api/prices":
                    return self.send(prices.Book(db).search(args))
                view(db)
                for target, fn in [("/api/report", report), ("/api/events", details)]:
                    if path == target:
                        return self.send(fn(db, args))
                if path == "/api/quotas":
                    return self.send(balances(db))
            elif path == "/api/prices":
                return self.send(prices.update(db, True))
            elif path == "/api/settings":
                return self.send(save_settings(db, body))
            elif path in ("/api/import", "/v1/events", "/v1/quota", "/v1/traces"):
                rows = body if isinstance(body, list) else [body]
                if not 1 <= len(rows) <= 5000:
                    raise ValueError("一次请提交 1 至 5000 条记录")
                if path in ("/api/import", "/v1/traces") or (
                    path == "/v1/quota" and "kind" not in rows[0]
                ):
                    from .adapters import ingest

                    result = ingest(db, rows)
                    return self.send({} if path == "/v1/traces" else result)
                with db:
                    if path == "/v1/quota":
                        for item in rows:
                            snapshot(db, item)
                        result = {"snapshots": len(rows)}
                    else:
                        added = insert(db, rows)
                        result = {"inserted": added, "duplicates": len(rows) - added}
                return self.send(result)
        self.send({"error": "未知路径"}, 404)


def serve(port, browser):
    try:
        server = Service(port)
    except OSError:
        # 仅在目标端口确认为 Agent Usage 时复用已启动的窗口入口。
        import urllib.request

        url = f"http://{HOST}:{port}"
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            url + "/health", timeout=2
        ) as response:
            if json.load(response).get("app") != "agent-usage":
                raise
        if browser:
            webbrowser.open(url)
        return
    threading.Thread(target=server.monitor, daemon=True).start()
    if browser:
        threading.Timer(0.25, lambda: webbrowser.open(server.origin)).start()
    if sys.stdout:
        print(server.origin, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
