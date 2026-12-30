"""TRAE、Qoder、Cherry Studio 和 iFlow 的本地计量，不读取登录信息或推算缺失的 Token。"""

import csv
import io
import json
import os
import sqlite3
import sys
import zipfile
from contextlib import closing
from pathlib import Path
from .store import count, home, timestamp

NAMES = {
    "trae": "TRAE",
    "qoder": "Qoder",
    "cherry": "Cherry Studio",
    "iflow": "iFlow CLI",
}
DB_FILES = {"database.db", "local.db", "cherrystudio.sqlite"}
BAD = (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError)


def roots(folder):
    """一个客户端有多种发行版，按目录去重。显式 sources 设置替换整组默认路径。"""
    mac = sys.platform == "darwin"
    app = Path(
        os.getenv("APPDATA")
        or (
            folder / "Library/Application Support"
            if mac
            else os.getenv("XDG_CONFIG_HOME") or folder / ".config"
        )
    )
    legacy = (
        Path(os.getenv("LOCALAPPDATA") or folder / "AppData/Local")
        / "trae-cli/cache/sessions"
        if sys.platform == "win32"
        else (
            folder / "Library/Caches"
            if mac
            else Path(os.getenv("XDG_CACHE_HOME") or folder / ".cache")
        )
        / "trae-cli/sessions"
    )
    cli = Path(
        os.getenv("TRAECLI_HOME")
        or Path(os.getenv("TRAE_HOME") or folder / ".trae") / "cli"
    )
    default = {
        "trae": [
            cli / "sessions",
            cli / "archived_sessions",
            legacy,
            *[app / ed / "ModularData/ai-agent" for ed in ("Trae CN", "Trae")],
        ],
        "qoder": [
            Path(os.getenv("QODERCN_CONFIG_DIR") or folder / ".qoder-cn") / "projects",
            Path(os.getenv("QODER_CONFIG_DIR") or folder / ".qoder") / "projects",
            *[app / ed / "SharedClientCache/cache/db" for ed in ("QoderCN", "Qoder")],
        ],
        "cherry": [app / "CherryStudio/Data", app / "Cherry Studio/Data"],
        "iflow": [folder / ".iflow/projects"],
    }
    return {
        kind: tuple(dict.fromkeys([*paths, home() / "inbox" / kind]))
        for kind, paths in default.items()
    }


def files(kind, root):
    # 只匹配固定的计量路径，不遍历整个桌面数据库目录或附件目录。
    if kind == "trae":
        for path in ("database.db", "ModularData/ai-agent/database.db"):
            if (root / path).is_file():
                yield root / path
        if not (root / "database.db").exists():
            yield from root.rglob("rollout-*.jsonl")
            yield from root.rglob("traces.jsonl")
        yield from root.glob("*.csv")
        yield from root.glob("*.json")
    elif kind == "qoder":
        for path in ("local.db", "SharedClientCache/cache/db/local.db"):
            if (root / path).is_file():
                yield root / path
        for f in root.rglob("*.jsonl"):
            if f.name != "traces.jsonl":
                yield f
        yield from root.glob("*.csv")
    elif kind == "cherry":
        for folder in (root, root / "Data"):
            if (folder / "cherrystudio.sqlite").is_file():
                yield folder / "cherrystudio.sqlite"
            yield from (folder / "Agents/.claude/projects").rglob("*.jsonl")
        # 旧版备份含密钥，只允许用户放入专用导入目录或显式选择备份目录。
        if root.name != "Data" or root.parent.name not in (
            "CherryStudio",
            "Cherry Studio",
        ):
            for pat in ("*.json", "*.zip"):
                yield from root.glob(pat)
    else:
        yield from root.rglob("*.jsonl")


def stamp(value):
    if isinstance(value, str) and value.isdigit():
        value = int(value)
    if isinstance(value, (int, float)) and value >= 10**15:
        value /= 1000
    return timestamp(value)


def usage_row(kind, uid, at, sid, model, project="", provider="", **fields):
    if not uid:
        raise ValueError("缺少记录标识")
    return dict(
        agent=NAMES[kind],
        id=str(uid),
        provider=provider or NAMES[kind],
        timestamp=stamp(at),
        model=model or "",
        project=project or "",
        session_id=str(sid or ""),
        quality=kind,
        **fields,
    )


def meter(u, exclusive=False):
    """各家缓存有两种口径。显式总量可用时用总量校准，歧义数据留给统一校验器拒绝。"""
    if "promptTokenCount" in u:
        return {"usage": u}

    def n(*names):
        return next((count(u[k]) for k in names if u.get(k) is not None), 0)

    inp = n("prompt_tokens", "input_tokens", "inputTokens")
    out = n("completion_tokens", "output_tokens", "outputTokens")
    read = n(
        "cached_tokens",
        "cached_input_tokens",
        "cache_read_input_tokens",
        "cache_read_tokens",
        "cacheReadTokens",
        "prompt_cache_hit_tokens",
    ) or count(
        (u.get("prompt_tokens_details") or u.get("input_tokens_details") or {}).get(
            "cached_tokens"
        )
        or 0
    )
    write = n(
        "cache_creation_input_tokens",
        "cache_write_input_tokens",
        "cache_write_tokens",
        "cacheWriteTokens",
    )
    reason = n(
        "reasoning_tokens", "reasoning_output_tokens", "reasoningTokens"
    ) or count(
        (
            u.get("completion_tokens_details") or u.get("output_tokens_details") or {}
        ).get("reasoning_tokens")
        or 0
    )
    total = n("total_tokens", "totalTokens")
    if total and inp + out + read + write == total or not total and exclusive:
        inp += read + write
    return dict(
        input_tokens=inp,
        cached_input_tokens=read,
        cache_write_input_tokens=write,
        output_tokens=out,
        reasoning_output_tokens=reason,
        total_tokens=total or None,
    )


def metered(row):
    return bool(
        row.get("input_tokens")
        or row.get("output_tokens")
        or (row.get("usage") or {}).get("totalTokenCount")
        or (row.get("usage") or {}).get("promptTokenCount")
        or (row.get("usage") or {}).get("candidatesTokenCount")
        or row.get("cost_usd") is not None
        or row.get("cost_cny") is not None
        or row.get("agent_credit") is not None
    )


def columns(db, table):
    # 表名、投影均为代码内白名单，不执行客户端数据库里的视图、脚本或触发器。
    if not db.execute(
        "select 1 from sqlite_master where type='table' and name=?", (table,)
    ).fetchone():
        return set()
    return {c[1] for c in db.execute(f'pragma table_info("{table}")')}


def select(db, table, names, required):
    cols = columns(db, table)
    if not set(required.split()) <= cols:
        raise ValueError("客户端计量表版本不兼容")
    keys = ",".join('"' + k + '"' for k in names.split() if k in cols)
    for row in db.execute(f'select {keys} from "{table}"'):
        yield dict(row)


def by_id(db, table, pk, fields):
    if pk not in columns(db, table):
        return {}
    return {r[pk]: r for r in select(db, table, pk + " " + fields, pk)}


def obj(raw):
    return raw if isinstance(raw, dict) else json.loads(raw or "{}")


def trae_turns(db, stats):
    projects = by_id(db, "project", "project_id", "absolute_path name")
    sessions = by_id(db, "chat_session", "session_id", "project_id")
    for t in select(
        db,
        "chat_turn",
        "session_id turn_id turn_status context created_at deleted_at",
        "session_id turn_id context",
    ):
        try:
            if t.get("deleted_at") or t.get("turn_status") in (
                "running",
                "pending",
                "streaming",
            ):
                continue
            ctx = obj(t["context"])
            u = ctx.get("token_usage")
            if not u:
                continue
            info = (ctx.get("persist_user_message_context") or {}).get(
                "model_info"
            ) or {}
            sid = t["session_id"]
            proj = projects.get(sessions.get(sid, {}).get("project_id"), {})
            mid = (
                info.get("config_name")
                or info.get("model_name")
                or info.get("display_model_name")
            )
            start = ctx.get("chat_start_time") or t.get("created_at")
            row = usage_row(
                "trae",
                t["turn_id"],
                start,
                sid,
                mid,
                proj.get("absolute_path") or proj.get("name"),
                info.get("provider"),
                **meter(u),
            )
            if t.get("turn_status") == "failed":
                row["status"] = "failed"
            if ctx.get("chat_end_time") and ctx.get("chat_start_time"):
                row["latency_ms"] = max(
                    0, ctx["chat_end_time"] - ctx["chat_start_time"]
                )
            if metered(row):
                yield row
        except BAD:
            stats["issues"] += 1


def qoder_messages(db, stats):
    sessions = by_id(
        db,
        "chat_session",
        "session_id",
        "project_uri project_name preferred_model_info",
    )
    for r in select(
        db,
        "chat_message",
        "id session_id request_id role token_info model_info gmt_create",
        "session_id role token_info gmt_create",
    ):
        try:
            if r["role"] != "assistant" or not r["token_info"]:
                continue
            u = obj(r["token_info"])
            s = sessions.get(r["session_id"], {})
            model = obj(r.get("model_info")) or obj(s.get("preferred_model_info"))
            # 同一轮用户请求可能产生多条真实模型调用，IDE 消息 ID 比轮次 request_id 更细。
            row = usage_row(
                "qoder",
                r.get("id") or r.get("request_id"),
                r["gmt_create"],
                r["session_id"],
                model.get("model_key") or model.get("modelKey"),
                s.get("project_uri") or s.get("project_name"),
                agent_credit=u.get("credits"),
                **meter(u),
            )
            if metered(row):
                yield row
        except BAD:
            stats["issues"] += 1


def cherry_ledger(db, stats):
    messages = by_id(db, "message", "id", "topic_id")
    agents = by_id(db, "agent_session_message", "id", "session_id")
    keys = "id request_id record_kind message_id message_kind provider_id provider_name model_id model_name source_type source_id input_tokens output_tokens total_tokens reasoning_tokens no_cache_tokens cache_read_tokens cache_write_tokens cost cost_currency cost_source time_completion_ms created_at"
    for r in select(db, "ai_usage_record", keys, "id created_at"):
        try:
            # 通过话题或 Agent 消息回到原始会话。缺少会话映射的 Agent 记录可能已在 transcript 里。
            if r.get("record_kind", "invocation") != "invocation" or r.get(
                "message_kind"
            ) not in (None, "chat", "agent-session"):
                continue
            is_agent = r.get("message_kind") == "agent-session"
            if is_agent:
                sid = agents.get(r.get("message_id"), {}).get("session_id")
                if not sid:
                    continue
            else:
                sid = messages.get(r.get("message_id"), {}).get("topic_id") or ""
            if r.get("input_tokens") is None and r.get("no_cache_tokens") is not None:
                r["input_tokens"] = sum(
                    r.get(k) or 0
                    for k in (
                        "no_cache_tokens",
                        "cache_read_tokens",
                        "cache_write_tokens",
                    )
                )
            row = usage_row(
                "cherry",
                r.get("request_id") or r["id"],
                r["created_at"],
                sid,
                r.get("model_id") or r.get("model_name"),
                provider=r.get("provider_id") or r.get("provider_name"),
                latency_ms=r.get("time_completion_ms"),
                **meter(r),
            )
            if is_agent:
                row["quality"] = "cherry-agent"
                row["id"] = "agent-db:" + row["id"]
            # 只认上游提供的金额，原始人民币单列留存；本地计算的参考费用不作实扣。
            currency = str(r.get("cost_currency") or "").upper()
            if (
                r.get("cost_source") != "computed"
                and currency in ("USD", "CNY")
                and r.get("cost") is not None
            ):
                row["cost_" + currency.lower()] = r["cost"]
            if metered(row):
                yield row
            elif r.get("total_tokens"):
                stats["issues"] += 1
        except BAD:
            stats["issues"] += 1


def sqlite_rows(kind, path, stats):
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute("pragma trusted_schema=off")
        db.execute("pragma query_only=on")
        db.execute("begin")
        yield from {
            "trae": trae_turns,
            "qoder": qoder_messages,
            "cherry": cherry_ledger,
        }[kind](db, stats)


def messages(path, lines, stats):
    for i, line in enumerate(lines(path)):
        if line.strip():
            try:
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError()
                yield i, obj
            except BAD:
                stats["issues"] += 1


def transcript(kind, path, lines, stats):
    """先在当前文件内合并流式片段，保留末条带用量的记录，账本再按请求 ID 跨文件去重。"""
    sid, model, project = path.stem, "", ""
    sub = "subagents" in path.parts
    found = {}
    for i, d in messages(path, lines, stats):
        try:
            if d.get("type") == "runtime-config":
                model = d.get("model") or model
                continue
            if d.get("type") == "workspace-directories" and d.get("directories"):
                project = d["directories"][0]
                continue
            msg = d["message"] if isinstance(d.get("message"), dict) else d
            if msg.get("role", d.get("type")) not in ("assistant", "model", "gemini"):
                continue
            u = (
                msg.get("usage")
                or d.get("usage")
                or d.get("usageMetadata")
                or msg.get("usageMetadata")
            )
            if not u:
                continue
            key = (
                u.get("request_id")
                or d.get("requestId")
                or (d.get("requestTokenAnchor") or {}).get("requestId")
                or msg.get("id")
                or d.get("uuid")
                or d.get("id")
            )
            session = d.get("sessionId") or d.get("session_id") or sid
            mid = msg.get("model") or d.get("model") or d.get("modelName") or model
            if isinstance(mid, dict):
                mid = mid.get("id")
            at = d.get("timestamp") or d.get("createdAt") or msg.get("timestamp")
            row = usage_row(
                kind,
                key or f"{session}:{i}:{at}",
                at,
                session,
                mid,
                d.get("cwd") or project,
                msg.get("provider") or d.get("provider") or "",
                role="subagent" if sub or d.get("isSidechain") else "main",
                **meter(u, "prompt_tokens" not in u and "cached_input_tokens" not in u),
            )
            if kind == "qoder":
                row["agent_credit"] = u.get("credits")
            if kind == "cherry":
                row["quality"] = "cherry-transcript"
            if not metered(row):
                continue
            old = found.get(row["id"])
            if old:
                if (
                    old.get("agent_credit") is not None
                    and row.get("agent_credit") is None
                ):
                    row["agent_credit"] = old["agent_credit"]
                if (
                    not row.get("input_tokens")
                    and not row.get("output_tokens")
                    and (old.get("input_tokens") or old.get("output_tokens"))
                ):
                    old["agent_credit"] = row.get("agent_credit")
                    continue
            found[row["id"]] = row
        except BAD:
            stats["issues"] += 1
    yield from found.values()


def rollout(f, lines, stats):
    sid, project, model = f.stem, "", ""
    primary = {}
    fallback = {}
    sub = False
    replay = False
    for i, d in messages(f, lines, stats):
        try:
            t = d.get("type")
            p = d.get("payload") or {}
            if t == "session_meta":
                identity = p.get("session_id") or p.get("id")
                if sid != f.stem and identity and identity != sid:
                    replay = True
                    continue
                sid = identity or sid
                project = p.get("cwd") or project
                sub = bool(
                    p.get("parent_thread_id") or "subagent" in (p.get("source") or {})
                )
            if (
                t == "event_msg"
                and p.get("type") == "thread_settings_applied"
                and p.get("thread_id") == sid
            ):
                replay = False
            if replay or p.get("thread_id", sid) != sid:
                continue
            if t == "turn_context":
                model = p.get("model") or model
            if t == "token_usage_record":
                u = p.get("usage")
                if not u:
                    continue
                info = p.get("model_identity") or {}
                mid = info.get("model") or p.get("model") or model
                uid = p.get("response_id") or f"{sid}:{p.get('turn_id')}:{i}"
                primary[uid] = usage_row(
                    "trae",
                    uid,
                    d["timestamp"],
                    sid,
                    mid,
                    project,
                    info.get("modelProviderId"),
                    role="subagent" if sub else "main",
                    **meter(u),
                )
            elif t == "event_msg" and p.get("type") == "token_count":
                info = p.get("info") or {}
                u = info.get("last_token_usage")
                if not u:
                    continue
                total = (info.get("total_token_usage") or {}).get("total_tokens")
                uid = f"{sid}:{total or i}"
                fallback.setdefault(
                    uid,
                    usage_row(
                        "trae",
                        uid,
                        d["timestamp"],
                        sid,
                        (p.get("context") or {}).get("model") or model,
                        project,
                        **meter(u),
                    ),
                )
        except BAD:
            stats["issues"] += 1
    # 客户端可能同时记录逐次回执和 UI 累计统计，不能把两种来源相加。
    for row in (primary or fallback).values():
        if metered(row):
            yield row


def traces(f, lines, stats):
    groups = {}
    for i, d in messages(f, lines, stats):
        try:
            tags = {a["key"]: a.get("value") for a in d.get("tags", []) if a.get("key")}
            layer = tags.get("span.category")
            if layer not in (
                "model.stream.eino",
                "model.generate",
                "model.real_call",
                "model.call",
            ):
                continue
            u = {k[6:]: v for k, v in tags.items() if k.startswith("usage.")}
            row = usage_row(
                "trae",
                d.get("spanID") or f"{f.parent.name}:{i}",
                d["startTime"],
                f.parent.name,
                tags.get("model.name") or tags.get("semantic.name"),
                **meter(u, True),
            )
            if metered(row):
                groups.setdefault(layer, []).append(row)
        except BAD:
            stats["issues"] += 1
    # 旧版同一次调用嵌套多个 trace。主模型只取一层，单独保留故障转移的调用。
    yield from groups.get("model.stream.eino") or groups.get(
        "model.real_call"
    ) or groups.get("model.call") or []
    yield from groups.get("model.generate", [])


def load_json(f):
    # 只在本机从旧版 Cherry 备份读取指定成员，不解压路径、不加载附件、不输出原文。
    cap = 128 * 1024 * 1024
    if f.suffix.lower() == ".zip":
        with zipfile.ZipFile(f) as z:
            members = [
                p
                for p in z.infolist()
                if p.filename.rsplit("/", 1)[-1] in ("data.json", "backup.json")
            ]
            if len(members) != 1 or members[0].file_size > cap:
                raise ValueError("备份格式或大小不支持")
            with z.open(members[0]) as content:
                raw = content.read(cap + 1)
    else:
        if f.stat().st_size > cap:
            raise ValueError("导出过大")
        raw = f.read_bytes()
    if len(raw) > cap:
        raise ValueError("导出过大")
    return json.loads(raw)


def cherry_topics(data, stats):
    if isinstance(data, dict):
        data = data.get("indexedDB", data)
    if isinstance(data, dict):
        data = data.get("topics", [data])
    for topic in data:
        if isinstance(topic, dict) and "value" in topic:
            topic = topic["value"]
        if not isinstance(topic, dict):
            continue
        for m in topic.get("messages", []):
            try:
                if m.get("role") != "assistant" or not m.get("usage"):
                    continue
                model = m.get("model") or {}
                mid = m.get("modelId") or (
                    model if isinstance(model, str) else model.get("id")
                )
                vendor = model.get("provider") if isinstance(model, dict) else ""
                row = usage_row(
                    "cherry",
                    m["id"],
                    m["createdAt"],
                    m.get("topicId") or topic.get("id"),
                    mid,
                    provider=vendor,
                    **meter(m["usage"]),
                )
                row["quality"] = "cherry-legacy"
                if metered(row):
                    yield row
            except BAD:
                stats["issues"] += 1


def trae_export(data, stats):
    if isinstance(data, dict):
        data = data.get("data", data)
        if isinstance(data, dict):
            data = (
                data.get("user_usage_group_by_sessions")
                or data.get("sessions")
                or data.get("list")
                or [data]
            )
    for item in data:
        try:
            u = obj(item.get("extra_info"))
            if not u and item.get("credits") is None:
                continue
            sid = item["session_id"]
            at = item["usage_time"]
            uid = item.get("request_id") or f"{sid}:{at}"
            row = usage_row(
                "trae",
                uid,
                at,
                sid,
                item.get("model_name") or item.get("mode"),
                agent_credit=item.get("credits"),
                input_tokens=u.get("input_token", 0),
                cache_read_input_tokens=u.get("cache_read_token", 0),
                cache_creation_input_tokens=u.get("cache_write_token", 0),
                output_tokens=u.get("output_token", 0),
                cost_usd=item.get("dollar_float"),
            )
            row["quality"] = "trae-export"
            if metered(row):
                yield row
        except BAD:
            stats["issues"] += 1


def csv_rows(kind, f, stats):
    # 只接受明细行，拒绝把周期汇总或成员排行误作一次调用。
    with (
        f
        if isinstance(f, io.StringIO)
        else f.open("r", encoding="utf-8-sig", newline="")
    ) as src:
        for raw in csv.DictReader(src):
            try:
                r = {
                    k.strip().lower().replace(" ", "_"): v.strip()
                    for k, v in raw.items()
                    if k and v
                }

                def pick(*keys):
                    return next((r[k] for k in keys if k in r), None)

                at = pick(
                    "timestamp",
                    "usage_time",
                    "time",
                    "时间",
                    "请求时间",
                    "使用时间",
                    "消耗时间",
                    "会话时间",
                )
                sid = pick("session_id", "会话id", "会话_id", "会话编号")
                uid = pick("request_id", "id", "请求id", "请求_id", "记录id")
                if not at or not (sid or uid):
                    raise ValueError()
                model = pick("model", "model_name", "模型", "模型名称")
                u = {
                    k: v.replace(",", "")
                    for k, v in {
                        "input_tokens": pick(
                            "input_tokens",
                            "prompt_tokens",
                            "输入token",
                            "输入_token",
                            "输入",
                        ),
                        "cached_tokens": pick(
                            "cached_tokens", "cache_read_tokens", "缓存读取", "缓存命中"
                        ),
                        "cache_write_tokens": pick("cache_write_tokens", "缓存写入"),
                        "output_tokens": pick(
                            "output_tokens",
                            "completion_tokens",
                            "输出token",
                            "输出_token",
                            "输出",
                        ),
                        "total_tokens": pick(
                            "total_tokens", "总token", "总_token", "token_消耗"
                        ),
                    }.items()
                    if v
                }
                row = usage_row(
                    kind,
                    uid or f"{sid}:{at}",
                    at,
                    sid,
                    model,
                    pick("project", "项目"),
                    agent_credit=pick("credits", "积分", "消耗积分", "积分消耗"),
                    cost_usd=pick("cost_usd", "费用(美元)"),
                    **meter(u),
                )
                row["quality"] = kind + "-export"
                if not metered(row):
                    raise ValueError()
                yield row
            except BAD:
                stats["issues"] += 1


def parse(kind, f, stats, lines):
    if f.name in DB_FILES:
        yield from sqlite_rows(kind, f, stats)
    elif f.suffix.lower() == ".csv":
        yield from csv_rows(kind, f, stats)
    elif kind == "trae":
        if f.name == "traces.jsonl":
            yield from traces(f, lines, stats)
        elif f.suffix.lower() == ".jsonl":
            yield from rollout(f, lines, stats)
        else:
            yield from trae_export(load_json(f), stats)
    elif kind == "cherry" and f.suffix.lower() in (".json", ".zip"):
        yield from cherry_topics(load_json(f), stats)
    else:
        yield from transcript(kind, f, lines, stats)


def import_text(db, body):
    """手动导入只处理内存中的内容。拒绝任意路径，发生解析异常时整批回滚。"""
    from .store import insert

    kind, fmt, raw = body.get("client"), body.get("format"), body.get("text")
    if kind not in NAMES or not isinstance(raw, str):
        raise ValueError("请选择受支持的客户端和用量文件")
    raw = raw.removeprefix("\ufeff")
    stats = {"issues": 0}
    if fmt == "csv" and kind in ("trae", "qoder"):
        rows = csv_rows(kind, io.StringIO(raw, newline=""), stats)
    elif fmt == "json" and kind in ("trae", "cherry"):
        data = json.loads(raw)
        rows = (trae_export if kind == "trae" else cherry_topics)(data, stats)
    elif fmt == "jsonl":
        # 使用受控的逻辑文件名；仅对没有原始会话 ID 的资料用文件摘要补充唯一标识。
        from hashlib import sha256

        name = Path(sha256(raw.encode()).hexdigest()[:24] + ".jsonl")

        def content(_):
            yield from io.StringIO(raw)

        rows = parse(kind, name, stats, content)
    else:
        raise ValueError("此客户端不支持该导出格式")
    with db:
        total = added = 0
        for r in rows:
            total += 1
            if total > 5000:
                raise ValueError("超过 5000 条，请使用本机目录导入")
            added += insert(db, [r])
        if stats["issues"] or not total:
            raise ValueError("未找到完整用量或存在异常行，未写入本批数据")
    return {"inserted": added, "duplicates": total - added}
