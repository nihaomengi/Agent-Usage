"""Agent Usage 命令行、可执行程序与插件入口。"""

import argparse
import contextlib
import json
import sys
from pathlib import Path
from usage import VERSION
from usage.store import database, view
from usage import report, prices


def main():
    # Windows 打包版的重定向输出可能沿用系统代码页。Google 状态行、插件以及 JSON 都要求 UTF-8。
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Agent Usage · 本地用量和额度")
    ap.add_argument("--version", action="version", version=VERSION)
    cmd = ap.add_subparsers(dest="command")
    serve = cmd.add_parser("serve", help="启动面板")
    serve.add_argument("--port", type=int)
    serve.add_argument("--no-browser", action="store_true")
    cmd.add_parser("prices", help="更新公开价格表").add_argument(
        "--force", action="store_true"
    )
    cmd.add_parser("agy-status", help="从标准输入接收 Antigravity 官方状态行数据")
    cap = cmd.add_parser(
        "capture", help="从标准输入采集最终 JSON 或流式 JSONL 计量数据"
    )
    for flag in ("agent", "provider", "session-id", "project", "model"):
        cap.add_argument("--" + flag, default="")
    from usage.cn_quota import TIPS

    cmd.add_parser("quota", help="查询已配置的额度").add_argument(
        "--provider", choices=tuple(TIPS), help="只刷新选定的国内平台，不查询其他账号"
    )
    cmd.add_parser("panel-account", help="从标准输入接收单次面板账号操作")
    for name in ("scan", "mcp", "config", "bundle"):
        cmd.add_parser(name)
    cmd.add_parser("import").add_argument("file", type=Path)
    query = cmd.add_parser("report")
    query.add_argument("--from", dest="since")
    query.add_argument("--to")
    query.add_argument("--dimension", choices=report.DIMS, default="model")
    args = ap.parse_args()
    # 高频的 MCP 只读查询不需要加载 Web 服务、账号登录和日志扫描模块。
    if args.command in ("serve", "bundle", "config", None):
        from usage import server

    if args.command in ("serve", None):
        port = getattr(args, "port", None)
        server.serve(server.PORT if port is None else port, not getattr(args, "no_browser", False))
        return
    if args.command == "mcp":
        from usage import mcp

        return mcp.run()
    with contextlib.closing(database()) as db:
        if args.command == "panel-account":
            # 与只读 MCP 隔离。凭据只从标准输入传入，不进入进程参数、日志或错误输出。
            from usage.accounts import panel_action

            try:
                raw = sys.stdin.buffer.read(20481)
                if len(raw) > 20480:
                    raise ValueError()
                answer = panel_action(db, json.loads(raw))
            except Exception:
                answer = {"error": "接入参数无效或操作失败，请检查平台和凭据。"}
            print(json.dumps(answer, ensure_ascii=False))
            return
        if args.command == "agy-status":
            from usage.google_usage import statusline

            print(statusline(db, json.loads(sys.stdin.buffer.read(2_000_000))))
            return
        if args.command == "capture":
            from usage.adapters import ingest
            import time

            raw = sys.stdin.buffer.read().decode("utf-8-sig")
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = [json.loads(s) for s in raw.splitlines() if s.strip()]
            print(
                json.dumps(
                    ingest(db, body, {**vars(args), "timestamp": int(time.time())})
                )
            )
            return
        if args.command == "scan":
            from usage import scan

            result = scan.scan(db)
        elif args.command == "prices":
            result = prices.update(db, args.force)
        elif args.command == "config":
            result = server.plugin_config()
        elif args.command == "bundle":
            result = {"directory": server.bundle()}
        elif args.command == "import":
            raw = args.file.read_text("utf-8-sig")
            rows = (
                [json.loads(s) for s in raw.splitlines() if s.strip()]
                if args.file.suffix.lower() == ".jsonl"
                else json.loads(raw)
            )
            from usage.adapters import ingest

            result = ingest(db, rows)
        else:
            view(db)
            if args.command == "quota":
                from usage import quotas

                result = {
                    "errors": quotas.refresh(db, args.provider),
                    **quotas.balances(db),
                }
                if args.provider:
                    name = quotas.MANDATORY[args.provider][0]
                    result["items"] = [
                        x for x in result["items"] if x.get("source") == name
                    ]
                    result["providers"] = [
                        x for x in result["providers"] if x.get("id") == args.provider
                    ]
            else:
                data = report.report(
                    db, {"from": args.since, "to": args.to, "dimension": args.dimension}
                )
                result = {
                    "summary": data["summary"],
                    "rows": data["groups"][args.dimension],
                }
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
