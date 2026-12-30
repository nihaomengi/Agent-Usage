"""多客户端数据源与 OpenTelemetry JSON 接收器，仅从约定的计量字段生成账本行。"""

import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from .store import config, home, insert, count
from .google_usage import antigravity_event, quota_rows
from .quotas import snapshot


def spans(data):
    """解析 OTLP/HTTP 的 JSON 编码。只取生成调用，跳过汇总整条链路的父 span。"""

    def attributes(obj):
        return {
            a["key"]: next(iter(a.get("value", {}).values()), None)
            for a in obj.get("attributes", [])
        }

    for resource in data["resourceSpans"]:
        meta = attributes(resource.get("resource", {}))
        for scope in resource.get("scopeSpans", []):
            for span in scope.get("spans", []):
                a = attributes(span)
                if a.get("gen_ai.operation.name") in (
                    "invoke_agent",
                    "execute_tool",
                    "invoke_workflow",
                    "create_agent",
                ):
                    continue
                if not any(
                    k in a
                    for k in (
                        "gen_ai.usage.input_tokens",
                        "gen_ai.usage.output_tokens",
                        "gen_ai.usage.prompt_tokens",
                    )
                ):
                    continue
                start = int(span["startTimeUnixNano"])
                end = int(span.get("endTimeUnixNano", start))
                yield dict(
                    id=span["traceId"] + ":" + span["spanId"],
                    agent=a.get("gen_ai.agent.name")
                    or meta.get("service.name")
                    or "OpenTelemetry",
                    provider=a.get("gen_ai.provider.name")
                    or a.get("gen_ai.system")
                    or "API",
                    session_id=a.get("gen_ai.conversation.id")
                    or a.get("session.id")
                    or span["traceId"],
                    project=a.get("project.name")
                    or meta.get("service.namespace")
                    or "",
                    timestamp=start / 1e9,
                    model=a.get("gen_ai.response.model")
                    or a.get("gen_ai.request.model")
                    or "",
                    input_tokens=a.get(
                        "gen_ai.usage.input_tokens",
                        a.get("gen_ai.usage.prompt_tokens", 0),
                    ),
                    output_tokens=a.get(
                        "gen_ai.usage.output_tokens",
                        a.get("gen_ai.usage.completion_tokens", 0),
                    ),
                    cached_input_tokens=a.get(
                        "gen_ai.usage.cache_read.input_tokens", 0
                    ),
                    cache_write_input_tokens=a.get(
                        "gen_ai.usage.cache_creation.input_tokens", 0
                    ),
                    reasoning_output_tokens=a.get(
                        "gen_ai.usage.reasoning.output_tokens", 0
                    ),
                    cost_usd=a.get("gen_ai.usage.cost_usd"),
                    latency_ms=max(0, round((end - start) / 1e6)),
                    status=(
                        "error"
                        if span.get("status", {}).get("code")
                        in (2, "STATUS_CODE_ERROR")
                        else "ok"
                    ),
                    quality="otlp",
                )


def translate(docs, meta=None):
    """流式数据只记录最终用量。没有 ID 的导出使用原始记录摘要，重导同一文件不会加倍。"""
    opts = meta or {}
    ctx = {
        k: opts.get(k) or ""
        for k in ("agent", "provider", "project", "session_id", "model", "timestamp")
    }
    for obj in docs:
        if not isinstance(obj, dict):
            raise ValueError("记录应为 JSON 对象")
        if obj.get("event") == "init":
            ctx["session_id"] = obj.get("conversation_id", ctx["session_id"])
            ctx["project"] = obj.get("init", {}).get("cwd", ctx["project"])
            continue
        if obj.get("event") in (
            "step_update",
            "message",
            "tool_use",
            "tool_result",
            "error",
        ):
            continue
        if "resourceSpans" in obj:
            yield from spans(obj)
            continue
        if (obj.get("stats") or {}).get("models"):
            # Gemini CLI 的 JSON 汇总是一次命令中的模型合计，不能再与同一命令的本机日志叠加。
            for mid, entry in obj["stats"]["models"].items():
                u = entry.get("tokens") or {}
                sid = obj.get("session_id") or obj.get("sessionId") or ctx["session_id"]
                key = hashlib.sha256(
                    json.dumps(obj, sort_keys=True).encode()
                ).hexdigest()[:32]
                yield dict(
                    id=key + ":" + mid,
                    agent="Gemini CLI",
                    provider="Google",
                    session_id=sid,
                    timestamp=obj.get("timestamp") or ctx["timestamp"],
                    model=mid,
                    project=ctx["project"],
                    quality="gemini-command",
                    input_tokens=(
                        u.get("prompt", u.get("input", 0)) + u.get("tool", 0)
                    ),
                    cached_input_tokens=u.get("cached", 0),
                    output_tokens=u.get("candidates", u.get("output", 0))
                    + u.get("thoughts", 0),
                    reasoning_output_tokens=u.get("thoughts", 0),
                    total_tokens=u.get("total") or None,
                )
            continue
        if "agent" in obj and "id" in obj and "timestamp" in obj:
            yield obj
            continue
        key = hashlib.sha256(
            json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()[:32]
        if (
            obj.get("event") == "result"
            or "conversation_id" in obj
            or ctx["agent"] == "Antigravity"
        ):
            row = antigravity_event(
                obj,
                uid=key,
                sid=ctx["session_id"],
                model=ctx["model"],
                project=ctx["project"],
                at=ctx["timestamp"],
            )
            if row:
                yield row
            continue
        info = obj.get("response") if isinstance(obj.get("response"), dict) else obj
        u = info.get("usage") or info.get("usageMetadata") or info.get("usage_metadata")
        if obj.get("event.name") in ("api_response", "gemini_cli.api_response"):
            u = obj.get("usage") or obj
        if not u and "input_tokens" in obj:
            u = obj
        if not isinstance(u, dict):
            raise ValueError("找不到 usage 或可识别的计量字段")
        google = any(
            k in u
            for k in ("promptTokenCount", "prompt_token_count", "input_token_count")
        )
        default = "Gemini CLI" if obj.get("event.name") else "Gemini API"
        yield dict(
            id=info.get("id")
            or info.get("responseId")
            or info.get("response_id")
            or obj.get("request_id")
            or key,
            agent=ctx["agent"] or obj.get("agent") or (default if google else "API"),
            provider=ctx["provider"]
            or obj.get("provider")
            or ("Google" if google else "API"),
            model=info.get("modelVersion")
            or info.get("model_version")
            or info.get("model")
            or obj.get("model")
            or ctx["model"],
            session_id=obj.get("session_id")
            or obj.get("sessionId")
            or ctx["session_id"],
            timestamp=obj.get("timestamp")
            or info.get("created_at")
            or info.get("createTime")
            or info.get("create_time")
            or info.get("created")
            or ctx["timestamp"],
            project=obj.get("project") or ctx["project"],
            usage=u,
            cost_usd=obj.get("cost_usd"),
            latency_ms=obj.get("latency_ms"),
        )


def ingest(db, body, meta=None):
    rows = body if isinstance(body, list) else [body]
    if not rows:
        raise ValueError("文件为空")
    bills = []
    quotas = []
    for obj in rows:
        if isinstance(obj, dict) and "quota_provider" in obj:
            from .cn_quota import parse

            quotas.extend(parse(obj["quota_provider"], obj["payload"], obj["at"]))
            continue
        if isinstance(obj, dict) and (
            "buckets" in obj
            or "groups" in obj
            or (obj.get("command") or {}).get("name") == "usage"
            or "quota" in obj
        ):
            quotas.extend(quota_rows(obj))
        elif isinstance(obj, dict) and "kind" in obj and "unit" in obj:
            quotas.append(obj)
        else:
            bills.append(obj)
    records = list(translate(bills, meta))
    if not records and not quotas:
        raise ValueError("没有可计量的记录或可用额度")
    with db:
        for r in quotas:
            snapshot(db, r)
        added = insert(db, records)
    return dict(inserted=added, duplicates=len(records) - added, snapshots=len(quotas))


def defaults():
    from .cn_agents import roots
    from . import cn_desktop

    folder = Path.home()
    appdata = Path(os.environ.get("APPDATA", folder / ".config"))
    extensions = appdata / "Code/User/globalStorage"
    return {
        **roots(folder),
        **cn_desktop.roots(folder),
        "antigravity": folder / ".gemini/antigravity",
        "agy": folder / ".gemini/antigravity-cli",
        "opencode": folder / ".local/share/opencode",
        "pi": folder / ".pi/agent/sessions",
        "cline": extensions / "saoudrizwan.claude-dev/tasks",
        "roo": extensions / "rooveterinaryinc.roo-cline/tasks",
        "kilo": extensions / "kilocode.kilo-code/tasks",
        "inbox": home() / "inbox",
    }


def extra_sources():
    custom = config().get("sources", {})
    for k, root in defaults().items():
        value = custom.get(k, root)
        if value:
            if isinstance(value, (tuple, list)):
                yield k, tuple(Path(p).expanduser() for p in value)
            else:
                yield k, Path(value).expanduser()


def extra_files(kind, root):
    from .cn_agents import NAMES, files
    from . import cn_desktop

    if kind in cn_desktop.NAMES:
        yield from cn_desktop.files(kind, root)
        return

    if kind in NAMES:
        yield from files(kind, root)
        return
    if kind == "agy":
        kind = "antigravity"
    if kind == "antigravity":
        for glob in (
            "brain/*/.system_generated/logs/transcript.jsonl",
            "usage/*.jsonl",
            "usage/*.json",
        ):
            yield from root.glob(glob)
    elif kind == "opencode":
        if (root / "opencode.db").exists():
            yield root / "opencode.db"
    elif kind == "pi":
        yield from root.rglob("*.jsonl")
    elif kind == "inbox":
        for ext in ("*.json", "*.jsonl", "*.csv"):
            yield from root.glob(ext)
    else:
        yield from root.glob("*/ui_messages.json")


def opencode(f):
    # 只读 SQLite。排除用户消息，服务端存储的输入不含缓存，推理单独计算。
    conn = sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        sql = """select m.id,m.session_id,m.time_created,json_extract(m.data,'$.modelID'),
          json_extract(m.data,'$.providerID'),json_extract(m.data,'$.tokens'),
          json_extract(m.data,'$.cost'),s.directory from message m left join session s on s.id=m.session_id
          where json_valid(m.data) and json_extract(m.data,'$.role')='assistant' and json_extract(m.data,'$.tokens') is not null"""
        for uid, sid, at, model, provider, raw, cost, project in conn.execute(sql):
            u = json.loads(raw)
            cache = u.get("cache") or {}
            if not any(
                [
                    u.get("input"),
                    u.get("output"),
                    u.get("reasoning"),
                    cache.get("read"),
                    cache.get("write"),
                ]
            ):
                continue
            yield dict(
                id=uid,
                session_id=sid,
                agent="OpenCode",
                model=model or "",
                provider=provider or "API",
                timestamp=at,
                project=project or "",
                input_tokens=u.get("input", 0),
                output_tokens=u.get("output", 0) + u.get("reasoning", 0),
                reasoning_output_tokens=u.get("reasoning", 0),
                cache_read_input_tokens=cache.get("read", 0),
                cache_creation_input_tokens=cache.get("write", 0),
                cost_usd=cost if cost and cost > 0 else None,
                quality="opencode",
            )
    finally:
        conn.close()


def extra_parse(kind, f, stats, limits):
    if kind == "agy":
        kind = "antigravity"
    if kind == "opencode":
        yield from opencode(f)
        return
    if kind in ("cline", "roo", "kilo"):
        for msg in json.loads(f.read_bytes()):
            if msg.get("say") != "api_req_started" or msg.get("partial"):
                continue
            try:
                data = json.loads(msg["text"])
                if not any(
                    data.get(k)
                    for k in ("tokensIn", "tokensOut", "cacheWrites", "cacheReads")
                ):
                    continue
                yield dict(
                    id=f.parent.name + ":" + str(msg["ts"]),
                    session_id=f.parent.name,
                    agent={"cline": "Cline", "roo": "Roo Code", "kilo": "Kilo Code"}[
                        kind
                    ],
                    provider=data.get("provider") or "API",
                    model=data.get("modelId") or data.get("model") or "",
                    timestamp=msg["ts"],
                    input_tokens=data.get("tokensIn", 0),
                    output_tokens=data.get("tokensOut", 0),
                    cache_read_input_tokens=data.get("cacheReads", 0),
                    cache_creation_input_tokens=data.get("cacheWrites", 0),
                    cost_usd=data.get("cost") if data.get("cost") else None,
                    quality=kind,
                )
            except (ValueError, KeyError, TypeError):
                stats["issues"] += 1
        return
    if f.suffix == ".csv":
        with f.open("r", encoding="utf-8-sig", newline="") as fd:
            for record in csv.DictReader(fd):
                # 能识别 Cursor 导出及使用统一字段名的通用 CSV；缺账单金额时使用模型单价。
                if "Model" in record and "Date" in record:
                    token = lambda k: count((record.get(k) or "0").replace(",", ""))
                    cache = token("Cache Read")
                    write = token("Input (w/ Cache Write)")
                    cost = (record.get("Cost") or "").replace("$", "").strip()
                    yield dict(
                        id=record.get("Request ID")
                        or hashlib.sha256(
                            json.dumps(record, sort_keys=True).encode()
                        ).hexdigest(),
                        agent="Cursor",
                        provider="Cursor",
                        timestamp=record["Date"],
                        model=record["Model"],
                        input_tokens=(
                            token("Input (w/o Cache Write)")
                            if "Input (w/o Cache Write)" in record
                            else token("Input Tokens")
                        ),
                        cache_read_input_tokens=cache,
                        cache_creation_input_tokens=write,
                        output_tokens=token("Output Tokens"),
                        cost_usd=(
                            cost
                            if cost and cost.replace(".", "", 1).isdigit()
                            else None
                        ),
                        session_id=record.get("Session ID", ""),
                    )
                else:
                    yield {k: v for k, v in record.items() if v}
        return
    sid, project = f.stem, ""
    if kind == "antigravity" and f.name == "transcript.jsonl":
        sid = f.parents[2].name

    def objects():
        if f.suffix == ".json":
            body = json.loads(f.read_bytes())
            yield from body if isinstance(body, list) else [body]
        else:
            with f.open("rb") as data:
                for line in data:
                    if not line.strip():
                        continue
                    try:
                        yield json.loads(line)
                    except ValueError:
                        stats["issues"] += 1

    for obj in objects():
        try:
            if kind == "pi":
                if obj.get("type") == "session":
                    sid = obj.get("id", sid)
                    project = obj.get("cwd", "")
                    continue
                msg = obj.get("message") or {}
                u = msg.get("usage")
                if not u or msg.get("role") != "assistant":
                    continue
                yield dict(
                    id=sid + ":" + obj["id"],
                    agent="Pi",
                    provider=msg.get("provider") or "API",
                    session_id=sid,
                    project=project,
                    model=msg.get("model") or "",
                    timestamp=obj["timestamp"],
                    input_tokens=u.get("input", 0),
                    cache_read_input_tokens=u.get("cacheRead", 0),
                    cache_creation_input_tokens=u.get("cacheWrite", 0),
                    output_tokens=u.get("output", 0),
                    cost_usd=(u.get("cost") or {}).get("total") or None,
                    quality="pi",
                )
            elif (
                "buckets" in obj
                or "quota" in obj
                or (obj.get("command") or {}).get("name") == "usage"
            ):
                for row in quota_rows(obj, now=int(f.stat().st_mtime)):
                    limits[row["identity"]] = row
            elif kind == "antigravity":
                if obj.get("event") == "init":
                    sid = obj.get("conversation_id", sid)
                    project = obj.get("init", {}).get("cwd", "")
                    continue
                key = hashlib.sha256(
                    json.dumps(obj, sort_keys=True).encode()
                ).hexdigest()[:32]
                row = antigravity_event(
                    obj,
                    uid=key,
                    sid=sid,
                    project=project,
                    at=int(f.stat().st_mtime) if f.name != "transcript.jsonl" else None,
                )
                if row:
                    yield row
            elif "kind" in obj and "unit" in obj:
                limits[obj["name"]] = obj
            else:
                yield from translate([obj])
        except (KeyError, TypeError, ValueError, AttributeError):
            stats["issues"] += 1


def ag_index(root):
    """桌面端索引只提供会话/步骤计数，绝不把步骤数或对话长度当作 Token。"""
    path = root / "conversation_summaries.db"
    if not path.is_file():
        return None
    c = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        n, steps = c.execute(
            "select count(*),sum(step_count) from conversation_summaries"
        ).fetchone()
        return {"sessions": n, "steps": steps or 0}
    finally:
        c.close()
