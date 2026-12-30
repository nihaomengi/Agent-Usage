"""Google 原生额度、状态行和会话适配。只使用明确提供的接口，不读取登录文件和私有会话正文。"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.request
from .store import field, insert, number, timestamp, config, home, count

GEMINI_ENDPOINT = "https://cloudcode-pa.googleapis.com/v1internal:retrieveUserQuota"


def quota_rows(body, now=None, account=""):
    """模型配额与共享额度池分开。未开始窗口的 epoch 哨兵不是已经过期的重置时间。"""
    now = int(now or time.time())
    account = field(account, 48)
    data = (body.get("command") or {}).get("data") or body
    entries = []
    for group in data.get("groups") or []:
        group_name = (
            group.get("name")
            or group.get("display_name")
            or group.get("id")
            or "模型共享组"
        )
        ids = group.get("models") or group.get("model_ids") or []
        for item in group.get("buckets", []):
            entries.append(("Antigravity", group_name, ids, item))
    for key, item in (data.get("quota") or {}).items():
        if isinstance(item, dict):
            label = key.rsplit("-", 1)[0]
            entries.append(
                (
                    "Antigravity",
                    {"gemini": "Gemini Models", "3p": "第三方模型"}.get(label, label),
                    [],
                    {**item, "id": key},
                )
            )
    for item in data.get("buckets") or []:
        mid = item.get("modelId") or item.get("model_id") or "共享额度"
        entries.append(("Gemini CLI", mid, [mid] if mid != "共享额度" else [], item))
    for provider, group, ids, r in entries:
        key = field(
            str(r.get("id") or r.get("bucketId") or r.get("modelId") or group), 120
        )
        origin = " · ".join(filter(None, [provider, account]))
        period = (
            r.get("window")
            or r.get("windowName")
            or r.get("tokenType")
            or (key.rsplit("-", 1)[-1] if provider == "Antigravity" else "")
        )
        period = {
            "weekly": "7 天",
            "5h": "5 小时",
            "daily": "每日",
            "hourly": "每小时",
        }.get(period, period)
        label = " · ".join(filter(None, [origin, group, str(period)]))
        # 标识使用接口稳定的 bucket ID，状态行与主动刷新写入同一个窗口。
        unique = origin + "|" + key + "|" + str(period)
        rec = dict(
            name=label[:160],
            source=provider,
            kind="window",
            unit="%",
            at=now,
            group=group,
            account=account,
            bucket=key,
            window=str(period),
            shared=provider == "Antigravity" or group == "共享额度",
            models=[
                str(m.get("id", m.get("name", "")) if isinstance(m, dict) else m)
                for m in ids
            ][:50],
            note="模型组共享" if provider == "Antigravity" else "Code Assist 配额",
            identity=hashlib.sha256(unique.encode()).hexdigest()[:28],
        )
        fraction = r.get("remaining_fraction", r.get("remainingFraction"))
        remaining = r.get("remaining_amount", r.get("remainingAmount"))
        if r.get("disabled"):
            rec.update(disabled=True, note="该窗口当前不可用")
        if rec.get("disabled"):
            pass
        elif fraction is not None:
            pct = float(number(fraction, 1) * 100)
            rec.update(remaining=pct, limit=100, used=round(100 - pct, 8))
            if remaining is not None:
                rec.update(
                    amount=float(number(remaining)),
                    amount_unit=r.get("tokenType") or "次",
                )
        elif remaining is not None:
            rec.update(
                remaining=float(number(remaining)),
                unit=r.get("tokenType") or r.get("unit") or "次",
            )
        elif not rec.get("disabled"):
            continue
        reset = r.get("reset_time", r.get("resetTime"))
        if reset and not str(reset).startswith(("1970-01-01", "0001-01-01")):
            rec["reset"] = timestamp(reset)
        elif r.get("reset_in_seconds") is not None and int(r["reset_in_seconds"]) > 0:
            rec["reset"] = now + int(number(r["reset_in_seconds"], 366 * 86400))
        yield rec


def agy_path():
    # 只信任用户显式配置或官方安装路径，不在项目的当前目录查找同名程序。
    explicit = os.getenv("AGENT_USAGE_AGY") or config().get("agy_path")
    candidates = (
        [Path(explicit).expanduser()]
        if explicit
        else [
            Path.home() / ".local/bin/agy",
            Path.home() / ".local/bin/agy.exe",
            Path.home() / ".antigravity/bin/agy",
            Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "agy/bin/agy.exe",
            Path(os.environ.get("LOCALAPPDATA") or Path.home())
            / "Programs/Antigravity CLI/agy.exe",
            Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Antigravity/agy.exe",
            Path("/usr/local/bin/agy"),
            Path("/opt/homebrew/bin/agy"),
        ]
    )
    return next(
        (
            p
            for p in candidates
            if p.is_absolute() and p.name.lower() in ("agy", "agy.exe") and p.is_file()
        ),
        None,
    )


def agy_quota(exe):
    """调用官方只读 usage 命令，不启动对话或在失败时尝试交互登录。"""
    proc = subprocess.run(
        [str(exe), "usage", "--json"],
        cwd=home(),
        timeout=22,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if proc.returncode:
        if any(
            s in (proc.stderr + proc.stdout).lower()
            for s in (b"sign in", b"login", b"not logged in")
        ):
            raise PermissionError("待登录")
        raise ValueError("额度命令失败")
    if len(proc.stdout) > 2_000_000:
        raise ValueError("返回结果过大")
    doc = json.loads(proc.stdout)
    if (
        doc.get("status") not in (None, "SUCCESS", "success")
        or doc.get("num_turns", 0) != 0
    ):
        raise ValueError("额度查询未返回可用结果")
    return doc


def gemini_quota(project, token):
    # 与 Gemini CLI 的 Code Assist 查询格式一致。仅使用专用 OAuth 访问令牌，API Key 不适用。
    from .quotas import NoRedirect

    req = urllib.request.Request(
        GEMINI_ENDPOINT,
        data=json.dumps({"project": project}).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "User-Agent": "Agent-Usage/1.1",
        },
    )
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=14) as resp:
        return json.loads(resp.read(1_000_000))


def providers(db):
    states = {r["k"]: r["status"] for r in db.execute("select * from source_status")}
    return [
        {
            "name": "Antigravity · 官方 CLI",
            "variable": "agy usage --json",
            "connected": bool(agy_path()),
            "state": states.get("Antigravity", "尚未查询"),
        },
        {
            "name": "Gemini CLI · Code Assist",
            "variable": "AGENT_USAGE_GEMINI_PROJECT + AGENT_USAGE_GEMINI_ACCESS_TOKEN",
            "state": states.get("Gemini CLI", "尚未查询"),
            "connected": all(
                os.getenv("AGENT_USAGE_GEMINI_" + k)
                for k in ("PROJECT", "ACCESS_TOKEN")
            ),
        },
    ]


def refresh(db):
    from .quotas import snapshot

    jobs = []
    exe = agy_path()
    if exe:
        jobs.append(("Antigravity", lambda: agy_quota(exe)))
    project = os.getenv("AGENT_USAGE_GEMINI_PROJECT")
    token = os.getenv("AGENT_USAGE_GEMINI_ACCESS_TOKEN")
    from .accounts import saved

    if token and project and not saved(db, "gemini"):
        jobs.append(("Gemini CLI", lambda: gemini_quota(project, token)))
    issues = []
    for name, job in jobs:
        state = "已连接"
        try:
            rows = list(
                quota_rows(job(), account=config().get("google_account_alias", ""))
            )
            if not rows:
                raise ValueError()
            with db:
                for row in rows:
                    snapshot(db, row)
        except Exception as exc:
            state = "待登录" if isinstance(exc, PermissionError) else "查询失败"
            # 只向用户报告来源，不披露账号、命令输出或认证错误正文。
            issues.append(
                name
                + " · "
                + state
                + "。"
                + (
                    "请在账号中心登录。"
                    if state == "待登录"
                    else "请检查权限和套餐支持。"
                )
                + "已保留旧快照"
            )
        with db:
            db.execute(
                "insert or replace into source_status values(?,?,?)",
                (name, int(time.time()), state),
            )
    return issues


def google_tokens(u):
    """SDK 的候选输出不含思考，CLI 最终输出已含思考。保留未拆分的 Token 差额标识。"""
    if "input_tokens" in u:
        inp = count(u["input_tokens"])
        cached = count(u.get("cache_read_tokens", u.get("cached_input_tokens", 0)))
        reason = count(u.get("thinking_tokens", u.get("reasoning_output_tokens", 0)))
        out = count(u.get("output_tokens", 0))
        total = u.get("total_tokens")
        if reason and total == inp + out + reason:
            out += reason
    else:

        def val(*keys):
            return next((count(u[k]) for k in keys if u.get(k) is not None), 0)

        inp = val(
            "promptTokenCount", "prompt_token_count", "input_token_count", "input"
        ) + val(
            "toolUsePromptTokenCount",
            "tool_use_prompt_token_count",
            "tool_token_count",
            "tool",
        )
        reason = val(
            "thoughtsTokenCount", "thoughts_token_count", "thoughts", "thinking"
        )
        out = (
            val(
                "candidatesTokenCount",
                "candidates_token_count",
                "output_token_count",
                "output",
            )
            + reason
        )
        cached = val("cachedContentTokenCount", "cached_content_token_count", "cached")
        total = val("totalTokenCount", "total_token_count", "total")
    if total and not (inp or out):
        raise ValueError("只有总量，无法拆分输入与输出")
    return dict(
        input_tokens=inp,
        cached_input_tokens=cached,
        output_tokens=out,
        reasoning_output_tokens=reason,
        total_tokens=total or inp + out,
    )


def gemini_messages(f, stats):
    """JSONL 重写同一消息时取最新带计量的版本。已消耗的回退轮次仍算费用，旧 JSON 仍可读。"""
    sid, project = f.stem, f.parent.parent.name
    seen = {}

    def collect(msg):
        nonlocal sid, project
        if not isinstance(msg, dict):
            return
        meta = msg.get("$set") or msg
        sid = meta.get("sessionId") or sid
        project = meta.get("projectHash") or project
        for child in meta.get("messages") or []:
            collect(child)
        if msg.get("type") != "gemini" or not msg.get("tokens"):
            return
        try:
            uid = msg["id"]
            seen[uid] = dict(
                id=uid,
                agent="Gemini CLI",
                provider="Google",
                timestamp=msg["timestamp"],
                model=msg.get("model") or "",
                usage=google_tokens(msg["tokens"]),
                quality="gemini-log",
            )
        except (KeyError, ValueError, TypeError):
            stats["issues"] += 1

    if f.suffix == ".json":
        collect(json.loads(f.read_bytes()))
    else:
        with f.open("rb") as stream:
            for line in stream:
                if not line.strip():
                    continue
                try:
                    collect(json.loads(line))
                except (ValueError, TypeError, AttributeError):
                    stats["issues"] += 1
    for msg in seen.values():
        yield dict(**msg, project=project, session_id=sid)


def antigravity_event(doc, *, uid="", sid="", project="", model="", at=None):
    """只处理最终 result 或带明确令牌字段的会话记录，避免 step_update 与 result 双计。"""
    if doc.get("event") and doc["event"] != "result":
        return None
    r = doc.get("result") or doc
    if r.get("command") or r.get("type") in ("step_update", "summary"):
        return None
    u = r.get("usage") or r.get("usage_metadata") or r.get("usageMetadata")
    if not u:
        return None
    name = r.get("model") or r.get("model_id") or model
    if isinstance(name, dict):
        name = name.get("id") or name.get("display_name")
    sid = r.get("conversation_id") or r.get("session_id") or sid
    ident = r.get("request_id") or r.get("turn_id") or r.get("id") or uid
    instant = r.get("timestamp") or doc.get("timestamp") or at
    if not (ident and instant):
        raise ValueError("导出记录缺少时间戳或 ID")
    return dict(
        id=f"{sid}:{ident}",
        timestamp=instant,
        agent="Antigravity",
        provider="Google",
        model=name or "",
        session_id=sid,
        project=r.get("project") or r.get("cwd") or project,
        latency_ms=(
            round(float(r["duration_seconds"]) * 1000)
            if r.get("duration_seconds") is not None
            else None
        ),
        cost_usd=r.get("cost_usd"),
        usage=google_tokens(u),
        quality="agy-result",
    )


def statusline(db, doc, now=None):
    """状态行报告会话累计量，只记单调增量。缓存只来自当前上下文，不用于推断累计缓存。"""
    from .quotas import snapshot

    now = int(now or time.time())
    sid = field(doc.get("conversation_id") or doc.get("session_id") or "", 300)
    model = doc.get("model") or {}
    name = model.get("id") or model.get("display_name") or "未知模型"
    win = doc.get("context_window") or {}
    inp, out = (
        count(win.get("total_" + k + "_tokens") or 0) for k in ("input", "output")
    )
    limits = list(quota_rows(doc, now, config().get("google_account_alias", "")))
    with db:
        db.execute("begin immediate")
        for item in limits:
            snapshot(db, item)
        if limits:
            db.execute(
                "insert or replace into source_status values(?,?,?)",
                ("Antigravity", now, "已连接"),
            )
        # 官方给出的是全会话累计估算、包含子任务。单独保存供核对，绝不叠加到本机费用。
        cost = doc.get("cost") or {}
        if sid and cost.get("total_usd") is not None:
            db.execute(
                """insert into ag_estimate values(?,?,?,?) on conflict(sid) do update set
            at=excluded.at,usd=excluded.usd,sub=excluded.sub where ag_estimate.at<=excluded.at""",
                (
                    sid,
                    now,
                    float(number(cost["total_usd"])),
                    (
                        float(number(cost["subagent_usd"]))
                        if cost.get("subagent_usd") is not None
                        else None
                    ),
                ),
            )
        if sid and inp + out:
            row = db.execute(
                "select inp,out from ag_totals where sid=?", (sid,)
            ).fetchone()
            a, b = row if row else (0, 0)
            if inp >= a and out >= b and inp + out > a + b:
                insert(
                    db,
                    [
                        dict(
                            id=f"status:{sid}:{inp}:{out}",
                            agent="Antigravity",
                            provider="Google",
                            session_id=sid,
                            timestamp=now,
                            project=(doc.get("workspace") or {}).get("project_dir")
                            or doc.get("cwd")
                            or "",
                            model=name,
                            input_tokens=inp - a,
                            output_tokens=out - b,
                            quality="agy-status",
                        )
                    ],
                )
                db.execute(
                    "insert or replace into ag_totals values(?,?,?)", (sid, inp, out)
                )
    return f"Agent Usage · {name} · {inp+out:,} Token" + (
        " · " + str(len(limits)) + " quota" if limits else ""
    )
