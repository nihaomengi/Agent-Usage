"""stdio MCP 插件，仅提供只读统计。MCP 客户端默认看不到本机路径、会话原文或原始响应。"""

import datetime as dt
import hashlib
import json
import sys
from . import VERSION
from .store import ROOT, database, view
from .report import DIMS, report, details
from .quotas import balances

WIDGET = "ui://agent-usage/overview.html"
MIME = "text/html;profile=mcp-app"
LABELS = {
    "prices": "按模型 ID 或中文厂商名搜索已保存的报价，每百万 Token 的输入、缓存读、缓存写和输出单价",
    "summary": "汇总用量、缓存、已上报费用与估算费用",
    "table": "按模型、项目、Agent、平台、角色、模式或会话列出排名和用量表格",
    "trend": "每日用量，单日按小时统计",
    "quota": "查看本地保存的账户额度、余额、组织费用和月度预算快照",
    "session": "用会话表中的短编号查看单次会话的模型、时间与逐请求用量",
    "dashboard": "显示交互统计卡片和排行，客户端不支持卡片时返回文本表格",
}
ALIASES = {
    "agent": "Agent",
    "provider": "平台",
    "project": "项目",
    "session": "会话",
    "model": "模型",
    "role": "角色",
    "mode": "模式",
}


def tools():
    result = []
    for suffix, label in LABELS.items():
        fields = {
            "days": {"type": "integer", "minimum": 1, "maximum": 365, "default": 7},
            "from": {
                "type": "string",
                "format": "date",
                "description": "开始日期，优先于 days",
            },
            "to": {
                "type": "string",
                "format": "date",
                "description": "结束日期，含当天",
            },
            **{k: {"type": "string"} for k in ("agent", "model", "provider")},
        }
        if suffix == "prices":
            fields = {
                "q": {
                    "type": "string",
                    "description": "例如 千问、智谱、豆包、deepseek-flash",
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 100000,
                    "default": 0,
                },
            }
        if suffix == "quota":
            fields = {
                "model": {
                    "type": "string",
                    "description": "模型名或额度组。组内共用，不可相加。",
                },
                "provider": {
                    "type": "string",
                    "description": "例如 Gemini CLI、Antigravity 或 Codex",
                },
            }
        if suffix in ("table", "dashboard"):
            fields["dimension"] = {
                "type": "string",
                "enum": list(DIMS),
                "default": "model",
            }
        if suffix in ("table", "trend", "session", "dashboard"):
            fields["limit"] = {
                "type": "integer",
                "minimum": 1,
                "maximum": 100,
                "default": 100 if suffix == "trend" else 15,
            }
        if suffix == "session":
            fields["session"] = {
                "type": "string",
                "description": "从相同日期范围内的会话排行复制短编号",
            }
        schema = {"type": "object", "properties": fields, "additionalProperties": False}
        if suffix == "session":
            schema["required"] = ["session"]
        tool = {
            "name": "agent_usage_" + suffix,
            "description": label,
            "inputSchema": schema,
            "annotations": {
                "readOnlyHint": True,
                "destructiveHint": False,
                "openWorldHint": False,
                "idempotentHint": True,
            },
        }
        if suffix == "dashboard":
            tool["_meta"] = {"ui": {"resourceUri": WIDGET}, "ui/resourceUri": WIDGET}
        result.append(tool)
    return result


def short_id(key):
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def compact(row):
    return dict(
        tokens=row["tokens"],
        input=row["inp"],
        cached_input=row["cache"],
        cache_write=row["writing"],
        output=row["out"],
        reasoning=row["reason"],
        sessions=row["sessions"],
        records=row["requests"],
        reported_usd=row["reported"] / 1e9,
        estimated_usd=row["estimated"] / 1e9,
        workbuddy_credits=row["credits"],
        qoder_credits=row["qoder_credits"],
        trae_credits=row["trae_credits"],
        unmetered_records=row["unmetered"],
        priced_subtotal_usd=row["usd"],
        unpriced_tokens=row["unknown"],
        errors=row["failures"],
        mean_latency_ms=row["ms"],
        first=row["first"],
        last=row["last"],
    )


def points_text(row):
    return (
        " / ".join(
            f"{label} {row[k]}"
            for k, label in (
                ("workbuddy_credits", "WorkBuddy"),
                ("qoder_credits", "Qoder"),
                ("trae_credits", "TRAE"),
            )
            if row[k] is not None
        )
        or "—"
    )


def call(db, name, args):
    spec = next((t for t in tools() if t["name"] == name), None)
    if not spec or not isinstance(args, dict):
        raise ValueError("未知工具")
    fields = spec["inputSchema"]["properties"]
    for k, v in args.items():
        if k not in fields:
            raise ValueError("参数不支持")
        d = fields[k]
        if d["type"] == "integer":
            if type(v) is not int or not d["minimum"] <= v <= d["maximum"]:
                raise ValueError("数值超出范围")
        elif (
            not isinstance(v, str)
            or len(v) > 160
            or ("enum" in d and v not in d["enum"])
        ):
            raise ValueError("参数类型不正确")
    suffix = name.removeprefix("agent_usage_")
    if suffix == "prices":
        from .prices import Book
        from .store import preferences

        data = Book(db).search(args)
        data.update(
            unit="USD / 1M Token",
            fx_cny=preferences(db)["fx"],
            order=["输入", "缓存读", "缓存写", "输出"],
            note="tiers 按单次输入超过的阈值计价。空值代表未提供价格。",
        )
        return data, json.dumps(data, ensure_ascii=False)
    if suffix == "quota":
        records = balances(db)["items"]
        for k in ("provider", "model"):
            needle = args.get(k, "").lower()
            if not needle:
                continue
            records = [
                r
                for r in records
                if needle
                in " ".join(
                    [
                        r.get("source", ""),
                        r["name"],
                        r.get("bucket", ""),
                        *r.get("models", []),
                    ]
                ).lower()
                or (
                    k == "model"
                    and r.get("shared")
                    and not r.get("models")
                    and (
                        (
                            needle.startswith("gemini-")
                            and r.get("bucket", "").startswith("gemini-")
                        )
                        or (
                            needle.startswith(("claude-", "gpt-"))
                            and r.get("bucket", "").startswith("3p-")
                        )
                    )
                )
            ]
        data = {
            "items": records,
            "warning": "快照按 at 记录。expired 或 disabled 时当前额度未知或不可用。shared 是整组共用，不能逐模型累加。seconds_left 为重置剩余秒数。",
        }
        return data, json.dumps(data, ensure_ascii=False)
    end = dt.date.fromisoformat(args["to"]) if args.get("to") else dt.date.today()
    start = (
        dt.date.fromisoformat(args["from"])
        if args.get("from")
        else end - dt.timedelta(days=args.get("days", 7) - 1)
    )
    q = {**args, "from": str(start), "to": str(end)}
    q.pop("session", None)
    dim = q.get("dimension", "model")
    # 趋势默认覆盖单日全部 24 个小时，不沿用表格只取前 15 行的限制。
    cap = q.get("limit", 100 if suffix == "trend" else 15)
    doc = report(db, q)
    data = {
        "from": str(start),
        "to": str(end),
        "summary": compact(doc["summary"]),
        "note": "费用为逐记录上报金额加其余已定价估算，未定价单列，缓存和推理分别包含在输入和输出中。积分按平台独立统计，缺 Token 的记录只计积分和次数。",
    }
    if suffix == "session":
        sid = next(
            (
                s["key"]
                for s in doc["groups"]["session"]
                if s["sid"] and short_id(s["key"]) == args.get("session")
            ),
            None,
        )
        if not sid:
            raise ValueError("该时段中找不到会话。请先按 session 查询排行")
        q["session"] = sid
        doc = report(db, q)
        data["summary"] = compact(doc["summary"])
        data["items"] = [
            {
                k: r[k]
                for k in (
                    "stamp",
                    "model",
                    "role",
                    "inp",
                    "cache",
                    "writing",
                    "out",
                    "reason",
                    "status",
                    "usd",
                    "unknown",
                    "latency",
                    "price_source",
                    "price_day",
                    "price_tier",
                    "unit_price",
                    "price_model",
                    "credits",
                    "qoder_credits",
                    "trae_credits",
                    "unmetered",
                )
            }
            for r in details(db, {**q, "limit": cap})["items"]
        ]
    if suffix in ("trend", "dashboard"):
        points = doc["trend"][-(cap if suffix == "trend" else 31) :]
        data["trend_truncated"] = len(points) < len(doc["trend"])
        data["grain"] = doc["grain"]
        data["trend"] = [
            dict(
                label=t["key"],
                tokens=t["tokens"],
                usd=t["usd"],
                records=t["requests"],
                unpriced_tokens=t["unknown"],
                unmetered_records=t["unmetered"],
                workbuddy_credits=t["credits"],
                qoder_credits=t["qoder_credits"],
                trae_credits=t["trae_credits"],
            )
            for t in points
        ]
    if suffix in ("table", "dashboard", "session"):

        def label(k):
            if dim == "session":
                return short_id(k) if k.split("\x1f")[-1] else "缺少会话 ID"
            return (
                k.replace("\\", "/").split("/")[-1] + " · " + short_id(k)[:5]
                if dim == "project"
                else k
            )

        data["dimension"] = dim
        data["rows"] = [
            dict(label=label(r["key"]), **compact(r)) for r in doc["groups"][dim][:cap]
        ]
    text = json.dumps(data, ensure_ascii=False)
    if suffix in ("table", "dashboard"):
        lines = [
            f"{start} — {end} · {data['summary']['tokens']:,} Token",
            f"| {ALIASES[dim]} | Token | 会话 | 上报 $ | 估算 $ | 分平台积分 | 缺 Token 记录 | 未计价 Token |",
            "|--|--:|--:|--:|--:|--:|--:|--:|",
        ]
        for r in data["rows"]:
            title = r["label"].replace("|", "／").replace("\n", " ")
            lines.append(
                f"| {title} | {r['tokens']:,} | {r['sessions']} | {r['reported_usd']:.5f} | {r['estimated_usd']:.5f} | {points_text(r)} | {r['unmetered_records']} | {r['unpriced_tokens']:,} |"
            )
        text = "\n".join([*lines, data["note"]])
    return data, text


def handle(db, method, params):
    if method == "initialize":
        protocol = params.get("protocolVersion")
        return {
            "protocolVersion": (
                protocol
                if protocol in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
                else "2025-11-25"
            ),
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "agent-usage", "version": VERSION},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": tools()}
    if method == "resources/list":
        return {"resources": [{"uri": WIDGET, "name": "Agent Usage", "mimeType": MIME}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read" and params.get("uri") == WIDGET:
        return {
            "contents": [
                {
                    "uri": WIDGET,
                    "mimeType": MIME,
                    "text": (ROOT / "web/widget.html").read_text("utf-8"),
                }
            ]
        }
    if method == "tools/call":
        try:
            data, text = call(db, params["name"], params.get("arguments", {}))
            return {
                "structuredContent": data,
                "content": [{"type": "text", "text": text}],
            }
        except (ValueError, KeyError, TypeError) as e:
            return {
                "isError": True,
                "content": [{"type": "text", "text": str(e)[:180]}],
            }
    raise LookupError()


def run():
    db = database()
    view(db)
    # 每行一条 JSON-RPC 消息。标准输出仅用于协议，避免日志污染插件客户端。
    for line in sys.stdin.buffer:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            msg = json.loads(line)
            if not isinstance(msg, dict) or "method" not in msg:
                raise ValueError()
            if "id" not in msg:
                continue
            response["id"] = msg["id"]
            response["result"] = handle(db, msg["method"], msg.get("params", {}))
        except json.JSONDecodeError:
            response["error"] = {"code": -32700, "message": "Invalid JSON"}
        except LookupError:
            response["error"] = {"code": -32601, "message": "Method not found"}
        except (ValueError, TypeError):
            response["error"] = {"code": -32600, "message": "Invalid request"}
        except Exception:
            response["error"] = {
                "code": -32603,
                "message": "Local database unavailable",
            }
        sys.stdout.buffer.write(
            json.dumps(response, ensure_ascii=False).encode() + b"\n"
        )
        sys.stdout.buffer.flush()
