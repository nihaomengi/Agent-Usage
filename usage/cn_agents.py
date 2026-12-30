"""国内客户端的本机用量适配。仅保存计量元数据，绝不访问登录配置、提示词或附件目录。"""

import hashlib
import json
from .store import timestamp, number

NAMES = {
    "dsh": "DeepSeek Harness",
    "workbuddy": "WorkBuddy",
    "codebuddy": "CodeBuddy",
    "qwen": "Qwen Code",
    "kimi": "Kimi CLI",
    "kimi_code": "Kimi Code",
}


def roots(folder):
    return {
        k: folder / path
        for k, path in {
            "dsh": ".dsh/sessions",
            "workbuddy": ".workbuddy/projects",
            "codebuddy": ".codebuddy/projects",
            "qwen": ".qwen/projects",
            "kimi": ".kimi/sessions",
            "kimi_code": ".kimi-code/sessions",
        }.items()
    }


def files(kind, root):
    if kind == "dsh":
        for pattern in ("session*.jsonl.zstd", "session*.jsonl.zst", "session*.jsonl"):
            yield from root.rglob(pattern)
    elif kind in ("kimi", "kimi_code"):
        yield from root.rglob("wire.jsonl")
    else:
        yield from root.rglob("*.jsonl")


def wb_limit(row, raw, limits):
    """免费模型的 percent 为窗口已用比例，reset_at 为 Unix 秒（部分版本以字符串传输）。"""
    q = raw.get("quota") or {}
    if q.get("percent") is None:
        return
    pct = float(number(q["percent"], 100))
    mid = q.get("model") or row["model"]
    models = sorted(
        set([mid, *[m for m in (q.get("shared_models") or []) if isinstance(m, str)]])
    )
    account = row["agent"]
    name = (
        account
        + " · "
        + (" / ".join(models) if len(models) < 4 else models[0] + " 等共享模型")
    )
    at = timestamp(row["timestamp"])
    if limits.get(name, {}).get("at", 0) > at:
        return
    reset = q.get("reset_at")
    if str(reset).isdigit():
        reset = int(reset)
    limits[name] = dict(
        name=name,
        source=account,
        models=list(dict.fromkeys(models + [row["model"]])),
        shared=len(models) > 1,
        at=at,
        kind="window",
        remaining=100 - pct,
        limit=100,
        used=pct,
        unit="%",
        reset=reset or None,
        note="本机会话快照 · 免费模型窗口",
    )


def buddy(d, kind, sub, limits, stats):
    """同一请求可能拆为消息与多个工具调用。以提供方 messageId 和账本唯一约束去重。"""
    pd = d.get("providerData") or {}
    msg = d.get("message") or {}
    if not isinstance(msg, dict):
        return
    raw = pd.get("rawUsage") or {}
    u = msg.get("usage") or {}
    if not u or d.get("type") not in ("assistant", "message", "function_call"):
        return
    if d.get("role", msg.get("role", "assistant")) not in ("assistant", "model"):
        return
    model = pd.get("model") or msg.get("model") or d.get("model") or ""
    uid = pd.get("messageId") or msg.get("id") or d.get("id") or d.get("uuid")
    if not uid:
        raise ValueError("缺少消息 ID")
    row = dict(
        id=uid,
        agent=NAMES[kind],
        provider="腾讯",
        project=d.get("cwd") or "",
        session_id=d.get("sessionId") or "",
        timestamp=d["timestamp"],
        model=model,
        role="subagent" if sub or d.get("isSidechain") else "main",
        quality=kind,
    )
    if (
        raw.get("prompt_tokens") is not None
        and raw.get("completion_tokens") is not None
    ):
        # WorkBuddy 的输入已含缓存；用原生 OpenAI 计量字段，不重复加 cache_read_input_tokens。
        row.update(
            input_tokens=raw["prompt_tokens"],
            output_tokens=raw["completion_tokens"],
            total_tokens=raw.get("total_tokens"),
            cached_input_tokens=(raw.get("prompt_tokens_details") or {}).get(
                "cached_tokens",
                raw.get("prompt_cache_hit_tokens", u.get("cache_read_input_tokens", 0)),
            ),
            reasoning_output_tokens=(raw.get("completion_tokens_details") or {}).get(
                "reasoning_tokens", raw.get("completion_thinking_tokens", 0)
            ),
        )
    elif (
        u.get("total_tokens") is not None
        and u.get("input_tokens", 0) + u.get("output_tokens", 0) == u["total_tokens"]
    ):
        row.update(
            input_tokens=u.get("input_tokens", 0),
            output_tokens=u.get("output_tokens", 0),
            cached_input_tokens=u.get("cache_read_input_tokens", 0),
            cache_write_input_tokens=u.get("cache_creation_input_tokens", 0),
        )
    else:
        row["usage"] = u
    if kind == "workbuddy" and raw.get("credit") is not None:
        row["wb_credit"] = raw["credit"]
    try:
        wb_limit(row, raw, limits)
    except (ValueError, TypeError, KeyError):
        stats["issues"] += 1
    return row


def parse(kind, f, stats, limits, lines):
    """顺序读压缩帧。只有可独立计量的回复写入账本，累计、草稿和被复制的历史不重复入账。"""
    sid, project, model, created, seeded, sub = f.stem, "", "", 0, False, False
    if kind == "kimi_code":
        sid = f.parents[2].name if f.parent.parent.name == "agents" else f.parent.name
    elif kind == "kimi":
        sid = f.parent.name
    if kind in ("workbuddy", "codebuddy"):
        sub = "subagents" in f.parts or f.stem.startswith("agent-")
    for index, line in enumerate(lines(f)):
        if not line.strip():
            continue
        if kind in ("workbuddy", "codebuddy") and b'"usage"' not in line:
            continue
        try:
            d = json.loads(line)
            t = d.get("type")
            if kind == "dsh":
                if t == "session":
                    sid = d["id"]
                    project = d.get("cwd") or ""
                    seeded = bool(d.get("isSeeded"))
                    sub = bool(d.get("parentSession") or d.get("delegationDepth"))
                    created = d.get("createdAt") or 0
                    continue
                data = d.get("data") or {}
                if t in ("request/context", "model/selection"):
                    model = data.get("model") or model
                    continue
                if t != "assistant/message" or not data.get("usage"):
                    continue
                # 子会话头之后会重放父会话历史，原始毫秒时间早于子会话创建时刻。
                if seeded and created and d["time"] < created:
                    continue
                msg = data.get("message") or {}
                src = msg.get("source") or {}
                u = data["usage"]
                provider = src.get("provider") or "DeepSeek"
                mid = src.get("model") or model
                # Harness 的 inputTokens 仅指未缓存部分。四项相加应等于 totalTokens。
                yield dict(
                    id=msg.get("id") or sid + ":" + str(d["seq"]),
                    timestamp=d["time"],
                    agent=NAMES[kind],
                    provider=provider,
                    model=mid,
                    session_id=sid,
                    project=project,
                    quality=kind,
                    role="subagent" if sub else "main",
                    input_tokens=u.get("inputTokens", 0),
                    cache_read_input_tokens=u.get("cacheReadTokens", 0),
                    cache_creation_input_tokens=u.get("cacheWriteTokens", 0),
                    output_tokens=u.get("outputTokens", 0),
                    total_tokens=u.get("totalTokens"),
                )
            elif kind in ("workbuddy", "codebuddy"):
                row = buddy(d, kind, sub, limits, stats)
                if row:
                    yield row
            elif kind == "qwen":
                if t not in ("assistant", "gemini"):
                    continue
                msg = d.get("message") or {}
                u = (
                    d.get("usageMetadata")
                    or d.get("usage")
                    or (msg.get("usage") if isinstance(msg, dict) else None)
                )
                if not u:
                    continue
                yield dict(
                    id=d.get("uuid") or d["id"],
                    agent=NAMES[kind],
                    provider="百炼",
                    model=d.get("model")
                    or d.get("modelName")
                    or (msg.get("model") if isinstance(msg, dict) else "")
                    or "",
                    project=d.get("cwd") or f.parent.name,
                    session_id=d.get("sessionId") or sid,
                    timestamp=d["timestamp"],
                    usage=u,
                    quality=kind,
                )
            else:
                event = d.get("message") if isinstance(d.get("message"), dict) else d
                body = event.get("payload") or event
                t = event.get("type")
                if t in ("TurnBegin", "turn.begin", "session.start", "model.change"):
                    model = body.get("model") or model
                    continue
                if t == "StatusUpdate":
                    u = body.get("token_usage")
                elif t == "usage.record" and body.get("usageScope", "turn") == "turn":
                    u = body.get("usage")
                else:
                    continue
                if not u:
                    continue
                stamp = d.get("timestamp") or body.get("time") or d.get("time")
                mid = body.get("model") or model
                # 仅用相对会话位置和行号生成无 ID 记录的标识。Kimi 旧版可能没有提供模型。
                uid = (
                    body.get("id")
                    or hashlib.sha256(
                        f"{sid}/{f.parent.name}/{index}/{stamp}".encode()
                    ).hexdigest()
                )
                yield dict(
                    id=uid,
                    timestamp=stamp,
                    agent=NAMES[kind],
                    provider="月之暗面",
                    model=mid or "",
                    project=project,
                    session_id=sid,
                    quality=kind,
                    input_tokens=u.get("inputOther", u.get("input_other", 0)),
                    output_tokens=u.get("output", 0),
                    cache_read_input_tokens=u.get(
                        "inputCacheRead", u.get("input_cache_read", 0)
                    ),
                    cache_creation_input_tokens=u.get(
                        "inputCacheCreation", u.get("input_cache_creation", 0)
                    ),
                )
        except (KeyError, ValueError, TypeError, AttributeError, IndexError):
            stats["issues"] += 1
