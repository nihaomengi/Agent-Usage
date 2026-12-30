"""stdio MCP 插件，仅提供只读统计。MCP 客户端默认看不到本机路径、会话原文或原始响应。"""

import datetime as dt
import hashlib
import json
import sys
from . import VERSION
from .store import ROOT, database, view
from .report import DIMS, PanelGroups, report, details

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
        if suffix in ("dashboard", "session"):
            fields["project_id"] = {
                "type": "string", "pattern": "^[0-9a-f]{12}$",
                "description": "从项目列表取得的项目短引用",
            }
            for key, label_time in (("from_time", "开始"), ("to_time", "结束")):
                fields[key] = {
                    "type": "string",
                    "description": f"本地{label_time}时分 HH:MM，起止成对指定，含结束分钟",
                    "pattern": "^(?:[01][0-9]|2[0-3]):[0-5][0-9]$",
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


def call(db, name, args, *, panel=False, groups=None, conversation=None):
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
        from .quotas import balances

        snapshot = balances(db)
        records = snapshot["items"]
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
        if panel:
            # 面板只显示预设平台的接入状态。不要把用户的网关、账号标识或凭据发到前端。
            from .accounts import CONSOLES
            from .store import preferences

            keys = ("id", "name", "kind", "host", "note", "url", "saved", "legacy", "login")
            data["accounts"] = [
                {key: row[key] for key in keys if key in row}
                for row in snapshot["accounts"] if row["id"] in CONSOLES
            ]
            data.update(canSave=snapshot["canSave"], fx=preferences(db)["fx"])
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
    project_id = q.get("project_id")
    if project_id is not None and (
        len(project_id) != 12 or any(ch not in "0123456789abcdef" for ch in project_id)
    ):
        raise ValueError("无效的项目引用")
    # 新面板扩展只传短引用和分页位置，MCP 普通调用保持原有 schema、响应和条数上限。
    enabled = panel and isinstance(conversation, dict)
    family = conversation.get("family") if enabled else None
    offset = conversation.get("offset", 0) if enabled else 0
    if type(offset) is not int or not 0 <= offset <= 10_000_000:
        raise ValueError("请求分页位置无效")
    if family is not None and (
        not isinstance(family, list) or not 1 <= len(family) <= 4096
        or any(not isinstance(v, str) or len(v) != 12 or any(c not in "0123456789abcdef" for c in v) for v in family)
    ):
        raise ValueError("对话引用无效")
    doc = report(
        db, q, project_key=short_id if panel or project_id else None,
        groups_cache=groups if panel else None, conversations=enabled,
    )
    data = {
        "from": str(start),
        "to": str(end),
        "summary": compact(doc["summary"]),
        "note": "费用为逐记录上报金额加其余已定价估算，未定价单列，缓存和推理分别包含在输入和输出中。积分按平台独立统计，缺 Token 的记录只计积分和次数。",
    }
    if panel:
        data["projects"] = doc["projects"]
        data["fx"] = doc["fx"]
    if suffix == "session":
        if family:
            refs = set(family)
            keys = [s["key"] for s in doc["groups"]["session"] if s["sid"] and
                    s["agent"] == "DeepSeek Harness" and short_id(s["sid"]) in refs]
            if not keys or args.get("session") not in refs:
                raise ValueError("此项目和时段中找不到该对话")
            q["_panel_sessions"] = keys
        else:
            sid = next((s["key"] for s in doc["groups"]["session"]
                        if s["sid"] and short_id(s["key"]) == args.get("session")), None)
            if not sid:
                raise ValueError("该时段中找不到会话。请先按 session 查询排行")
            q["session"] = sid
        if enabled:
            data["offset"] = offset
        # 会话可能跨项目切换目录。二次汇总和逐条查询都必须带上同一个原始项目键。
        if project_id:
            q["project"] = doc["groups"]["project"][0]["key"]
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
            for r in details(db, {**q, "limit": cap, "offset": offset})["items"]
        ]
    if panel:
        # 分项在账本内以十亿分之一美元累加，上报金额无单价拆分，单独展示。
        data["summary"]["costs"] = {
            key: doc["summary"][key] / 1e9
            for key in ("cost_in", "cost_read", "cost_write", "cost_out", "reported")
        }
    if suffix in ("trend", "dashboard"):
        # 面板使用完整区间绘图。其他 MCP 客户端继续沿用原来的返回条数。
        points = doc["trend"]
        if not panel or suffix != "dashboard":
            points = points[-(cap if suffix == "trend" else 31) :]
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

        def ranking(kind):
            # 账本一次聚合已生成所有维度。只在本机面板请求时复用，常规 MCP 表格仍返回原有结构。
            rows = []
            for row in doc["groups"][kind][:cap]:
                key = row["key"]
                item = compact(row)
                if kind == "session":
                    key = short_id(key) if row["sid"] else "缺少会话 ID"
                    if panel:
                        # 仅传目录末段。短引用供插件匹配宿主的标题缓存，绝不返回原始会话 ID。
                        leaf = (row["project"] or "").replace("\\", "/").rstrip("/").split("/")[-1]
                        item["projectName"] = leaf[:128] if not leaf.endswith(":") else ""
                        item["agent"] = row["agent"]
                        if row["agent"] == "DeepSeek Harness" and row["sid"]:
                            item["sessionRef"] = short_id(row["sid"])
                elif kind == "project":
                    key = key.replace("\\", "/").split("/")[-1] + " · " + short_id(key)[:5]
                rows.append(dict(label=key, **item))
            return rows

        data["dimension"] = dim
        data["rows"] = ranking(dim)
        if panel and suffix == "dashboard":
            data["rankings"] = {
                kind: data["rows"] if kind == dim else ranking(kind) for kind in DIMS
            }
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


def handle(db, method, params, *, groups=None):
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
            # 可选的界面扩展不改变工具参数或默认响应。旧服务端会忽略 _meta。
            meta = params.get("_meta")
            panel = (
                params["name"] in ("agent_usage_dashboard", "agent_usage_session", "agent_usage_quota")
                and isinstance(meta, dict)
                and meta.get("io.github.nihaomengi/usage-panel") == 1
            )
            if (panel and params["name"] != "agent_usage_quota"
                    and groups is not None and meta.get("io.github.nihaomengi/fresh") == 1):
                groups.clear()
            data, text = call(db, params["name"], params.get("arguments", {}), panel=panel, groups=groups,
                              conversation=meta.get("io.github.nihaomengi/conversations") if panel else None)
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
    groups = PanelGroups(db)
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
            response["result"] = handle(db, msg["method"], msg.get("params", {}), groups=groups)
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
