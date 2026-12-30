"""Agent Usage 命令行、可执行程序与插件入口。"""

import argparse
import contextlib
import json
from pathlib import Path
from usage import VERSION
from usage.store import database, insert, view
from usage import mcp, server, scan, quotas, report


def main():
    ap = argparse.ArgumentParser(description="Agent Usage · 本地用量和额度")
    ap.add_argument("--version", action="version", version=VERSION)
    cmd = ap.add_subparsers(dest="command")
    serve = cmd.add_parser("serve", help="启动面板")
    serve.add_argument("--port", type=int, default=server.PORT)
    serve.add_argument("--no-browser", action="store_true")
    for name in ("scan", "quota", "mcp", "config", "bundle"):
        cmd.add_parser(name)
    cmd.add_parser("import").add_argument("file", type=Path)
    query = cmd.add_parser("report")
    query.add_argument("--from", dest="since")
    query.add_argument("--to")
    query.add_argument("--dimension", choices=report.DIMS, default="model")
    args = ap.parse_args()
    if args.command in ("serve", None):
        server.serve(
            getattr(args, "port", server.PORT), not getattr(args, "no_browser", False)
        )
        return
    if args.command == "mcp":
        return mcp.run()
    with contextlib.closing(database()) as db:
        if args.command == "scan":
            result = scan.scan(db)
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
            with db:
                result = {
                    "inserted": insert(db, rows if isinstance(rows, list) else [rows])
                }
        else:
            view(db)
            if args.command == "quota":
                result = {"errors": quotas.refresh(db), **quotas.balances(db)}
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
