"""本地元数据适配器。不保存用户提问、回答、工具参数或原始日志。"""

import io
import json
import os
from pathlib import Path
from .store import bridge_path, config, insert, timestamp
from .quotas import snapshot, codex_limits
from .adapters import extra_sources, extra_parse, extra_files, ag_index


def sources():
    cfg = config()
    roots = cfg.get("sources", {})
    home = Path.home()
    defaults = {
        "codex": os.environ.get("CODEX_HOME", home / ".codex"),
        "claude": home / ".claude/projects",
        "gemini": home / ".gemini/tmp",
        "openclaw": home / ".openclaw/agents",
    }
    for k, default in defaults.items():
        value = roots.get(k, default)
        if value:
            yield k, Path(value).expanduser()
    yield from extra_sources()


def files(kind, root):
    if kind == "codex":
        for folder in ("sessions", "archived_sessions"):
            for f in (root / folder).rglob("*.jsonl*"):
                if f.name.endswith((".jsonl", ".jsonl.zst")):
                    yield f
    elif kind == "gemini":
        yield from root.glob("*/chats/session-*.json")
        yield from root.glob("*/chats/**/*.jsonl")
    elif kind == "openclaw":
        yield from root.glob("*/sessions/*.jsonl")
    elif kind == "claude":
        yield from root.rglob("*.jsonl")
    else:
        yield from extra_files(kind, root)


def lines(f):
    with f.open("rb") as src:
        if f.suffix in (".zst", ".zstd"):
            import zstandard

            with zstandard.ZstdDecompressor().stream_reader(
                src, read_across_frames=True
            ) as reader:
                yield from io.BufferedReader(reader)
        else:
            yield from src


def last_limits(db, paths):
    # 已有只读账本时，只检查近期日志尾部的小段。额度信息不参与 Token 的加总。
    count = 0
    latest = {}
    for path in sorted(
        (f for f in paths if f.suffix == ".jsonl"),
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )[:12]:
        try:
            with path.open("rb") as src:
                src.seek(max(0, path.stat().st_size - 1_500_000))
                for b in reversed(src.readlines()):
                    if b"token_count" not in b[:200] or b"rate_limits" not in b:
                        continue
                    try:
                        obj = json.loads(b)
                        for row in codex_limits(
                            obj["payload"].get("rate_limits"), obj["timestamp"]
                        ):
                            if row["name"] not in latest or timestamp(
                                row["at"]
                            ) > timestamp(latest[row["name"]]["at"]):
                                latest[row["name"]] = row
                    except (ValueError, TypeError, KeyError):
                        count += 1
        except OSError:
            count += 1
    with db:
        for r in latest.values():
            snapshot(db, r)
    return count


def parse(kind, f, stats, limits):
    from . import cn_agents, cn_desktop

    if kind in cn_desktop.NAMES:
        yield from cn_desktop.parse(kind, f, stats, lines)
        return

    if kind in cn_agents.NAMES:
        yield from cn_agents.parse(kind, f, stats, limits, lines)
        return
    if kind not in ("gemini", "claude", "openclaw", "codex"):
        yield from extra_parse(kind, f, stats, limits)
        return
    if kind == "gemini":
        from .google_usage import gemini_messages

        yield from gemini_messages(f, stats)
        return
    sid, project, model = f.name.split(".jsonl")[0], "", ""
    prior = None
    seen = set()
    for b in lines(f):
        if kind == "codex" and not any(
            mark in b[:230]
            for mark in (b"token_count", b"turn_context", b"session_meta")
        ):
            continue
        try:
            obj = json.loads(b)
            if kind == "codex":
                p = obj.get("payload") or {}
                if obj["type"] == "session_meta":
                    sid = p.get("session_id") or p.get("id") or sid
                    project = p.get("cwd", "")
                elif obj["type"] == "turn_context":
                    project = p.get("cwd", project)
                    model = p.get("model", model)
                elif p.get("type") == "token_count":
                    for lim in codex_limits(p.get("rate_limits"), obj["timestamp"]):
                        if lim["name"] not in limits or timestamp(
                            lim["at"]
                        ) > timestamp(limits[lim["name"]]["at"]):
                            limits[lim["name"]] = lim
                    info = p.get("info") or {}
                    u = info.get("last_token_usage")
                    total = (info.get("total_token_usage") or {}).get("total_tokens")
                    if (
                        not u
                        or not u.get("total_tokens")
                        or (total is not None and total == prior)
                    ):
                        continue
                    prior = total
                    yield dict(
                        id=f"{sid}:{obj['timestamp']}:{total}",
                        agent="Codex",
                        provider="OpenAI",
                        session_id=sid,
                        timestamp=obj["timestamp"],
                        model=model,
                        project=project,
                        usage=u,
                        quality="codex-jsonl",
                    )
            else:
                msg = obj.get("message") or {}
                u = msg.get("usage")
                if msg.get("role") != "assistant" or not u:
                    continue
                if kind == "claude":
                    # 一条回复可能拆成多段，使用请求与消息 ID 去重。
                    uid = (
                        str(obj.get("requestId", ""))
                        + ":"
                        + str(msg.get("id") or obj["uuid"])
                    )
                    if uid in seen:
                        continue
                    seen.add(uid)
                    yield dict(
                        id=uid,
                        agent="Claude Code",
                        provider="Anthropic",
                        project=obj.get("cwd", ""),
                        session_id=obj.get("sessionId", sid),
                        model=msg.get("model", ""),
                        timestamp=obj["timestamp"],
                        role="subagent" if obj.get("isSidechain") else "main",
                        usage=u,
                    )
                else:
                    yield dict(
                        id=str(obj["id"]),
                        agent="OpenClaw",
                        provider=msg.get("provider") or "API",
                        session_id=sid,
                        project=f.parent.parent.name,
                        model=msg.get("model", ""),
                        timestamp=obj["timestamp"],
                        input_tokens=u.get("input", 0),
                        cache_read_input_tokens=u.get("cacheRead", 0),
                        cache_creation_input_tokens=u.get("cacheWrite", 0),
                        output_tokens=u.get("output", 0),
                        total_tokens=u.get("totalTokens"),
                    )
        except (ValueError, KeyError, TypeError, AttributeError):
            stats["issues"] += 1


def scan(db):
    results = []
    for kind, root in sources():
        # 多发行版按同一客户端汇总，自定义路径与自动扫描可能重叠。
        roots = root if isinstance(root, tuple) else (root,)
        roots = [folder for folder in roots if folder.is_dir()]
        paths = list(dict.fromkeys(f for folder in roots for f in files(kind, folder)))
        stats = dict(
            source=kind,
            files=len(paths),
            changed=0,
            added=0,
            issues=0,
            exists=bool(roots),
        )
        results.append(stats)
        if kind in ("antigravity", "agy"):
            try:
                stats["index"] = ag_index(root)
            except Exception:
                stats["issues"] += 1
        if kind == "codex" and bridge_path():
            stats.update(bridge=True, issues=last_limits(db, paths))
            continue
        for f in paths:
            try:
                st = f.stat()
                size, modified = st.st_size, st.st_mtime_ns
                # SQLite WAL 中的新消息未必会更新主文件。将两者的变化都纳入增量判断。
                if f.name in ("database.db", "local.db", "cherrystudio.sqlite"):
                    with f.open("rb") as src:
                        if src.read(16) != b"SQLite format 3\0":
                            stats["note"] = "数据库加密或格式不兼容，请使用用量导出"
                            continue
                    wal = f.with_name(f.name + "-wal")
                    if wal.exists():
                        tail = wal.stat()
                        size += tail.st_size
                        modified = max(modified, tail.st_mtime_ns)
                old = db.execute(
                    "select size,modified,issues from scanned where path=?", (str(f),)
                ).fetchone()
                if kind != "opencode" and old and (size, modified) == tuple(old[:2]):
                    stats["issues"] += old[2]
                    continue
                stats["changed"] += 1
                before = stats["issues"]
                limits = {}
                added = 0
                with db:
                    for row in parse(kind, f, stats, limits):
                        try:
                            added += insert(db, [row])
                        except (ValueError, KeyError, TypeError, AttributeError):
                            stats["issues"] += 1
                    for v in limits.values():
                        snapshot(db, v)
                    db.execute(
                        "insert or replace into scanned values(?,?,?,?)",
                        (str(f), size, modified, stats["issues"] - before),
                    )
                stats["added"] += added
            except Exception:
                # 文件可能正在追加、移动或压缩失败。发生错误时保留旧游标，下一次重试。
                stats["issues"] += 1
        if kind in ("trae", "qoder", "cherry", "iflow"):
            from .cn_desktop import NAMES

            stats["records"], stats["unmetered"] = db.execute(
                "select count(*),coalesce(sum(status='unmetered'),0) from calls where agent=?",
                (NAMES[kind],),
            ).fetchone()
            if paths and not stats["records"] and not stats.get("note"):
                stats["note"] = (
                    "有文件，未找到有效计量"
                    if not stats["issues"]
                    else "文件暂不可读或格式不同"
                )
    return results
