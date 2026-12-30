"""从同一批账本数据生成可对账的统计表和播放帧。"""

import datetime as dt
import re
from collections import defaultdict
from .store import preferences, price, field
from .prices import Book, TIER, input_band

DIMS = ("agent", "provider", "project", "model", "session", "role", "mode")
FIELDS = (
    "inp",
    "cache",
    "writing",
    "out",
    "reason",
    "requests",
    "failures",
    "latency",
    "timed",
    "reported",
    "estimated",
    "unknown",
    "cost_in",
    "cost_read",
    "cost_write",
    "cost_out",
    "priced",
    "credits",
    "credit_records",
    "qoder_credits",
    "qoder_credit_records",
    "trae_credits",
    "trae_credit_records",
    "unmetered",
)
CLASSES = ("cost_in", "cost_read", "cost_write", "cost_out")
SESSION = "agent||char(31)||provider||char(31)||sid"


def window(q):
    today = dt.date.today()
    end = dt.date.fromisoformat(q.get("to") or str(today))
    start = (
        dt.date.fromisoformat(q["from"])
        if q.get("from")
        else end - dt.timedelta(days=6)
    )
    if end < start:
        raise ValueError("结束日期不能早于开始日期")
    return start, end


def where(q):
    start, end = window(q)
    parts, values = ["day between ? and ?"], [str(start), str(end)]
    if "from_time" in q or "to_time" in q:
        # 按本机墙上时间比较两个边界日，结束分钟的第 59 秒也计入。跨日的中间日期完整保留。
        first, last = q.get("from_time"), q.get("to_time")
        if not all(
            isinstance(v, str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", v)
            for v in (first, last)
        ):
            raise ValueError("起止时间需成对填写，格式为 HH:MM")
        if start == end and first > last:
            raise ValueError("结束时间不能早于开始时间")
        parts.extend([
            "(day > ? or strftime('%H:%M', stamp, 'unixepoch', 'localtime') >= ?)",
            "(day < ? or strftime('%H:%M', stamp, 'unixepoch', 'localtime') <= ?)",
        ])
        values.extend([str(start), first, str(end), last])
    if q.get("hour"):
        if q["hour"] not in {f"{i:02d}" for i in range(24)}:
            raise ValueError("小时应为 00 至 23")
        parts.append("hr=?")
        values.append(q["hour"])
    # 对话可包含多个子任务。只使用面板从当前统计范围解析出的账本键，以参数传递，避免跨来源串账。
    members = q.get("_panel_sessions")
    if members:
        parts.append(SESSION + " in (" + ",".join("?" for _ in members) + ")")
        values.extend(members)
    for k in DIMS:
        if q.get(k):
            column = SESSION if k == "session" else k
            parts.append(column + "=?")
            values.append(q[k] if k == "session" else field(q[k], 1024))
    return " and ".join(parts), values


def empty():
    return {
        **dict.fromkeys(FIELDS, 0),
        "seen": set(),
        "models": set(),
        "first": 2**40,
        "last": 0,
    }


def fold(a, r):
    for key in FIELDS:
        a[key] += r[key]
    if r["sid"]:
        a["seen"].add(r["session"])
    a["models"].add(r["model"])
    a["first"] = min(a["first"], r["first"])
    a["last"] = max(a["last"], r["last"])


def finish(a, key=""):
    for prefix in ("", "qoder_", "trae_"):
        name = prefix + "credits"
        a[name] = a[name] / 1e6 if a[prefix + "credit_records"] else None
    a["key"] = key
    a["sessions"] = len(a.pop("seen"))
    a["modelCount"] = len(a.pop("models"))
    if not a["last"]:
        a["first"] = 0
    a["tokens"] = a["inp"] + a["out"]
    a["usd"] = (a["estimated"] + a["reported"]) / 1e9
    a["hit"] = a["cache"] / a["inp"] if a["inp"] else None
    a["ms"] = a["latency"] / a["timed"] if a["timed"] else None
    return a


class PanelGroups:
    """同一 MCP 连接只保留一个时段的分组行，计算费用和筛选项目仍走现有逻辑。"""

    limit = 4096

    def __init__(self, db):
        self.db = db
        self.clear()

    def clear(self):
        self.key = self.rows = None

    def version(self):
        # data_version 感知其他连接提交的变更，total_changes 补充同一连接内的修改。
        # Codex 及 CC Switch 可能是独立挂载的数据库，不能只检查 main。
        return (self.db.total_changes, *(
            (name, path, self.db.execute(f'PRAGMA "{name}".data_version').fetchone()[0])
            for _, name, path in self.db.execute("PRAGMA database_list")
            if name in ("main", "cu", "cc")
        ))

    def read(self, sql, args):
        # SQL 与绑定参数包含日期、分钟、来源等过滤条件。强制刷新会先清除此缓存。
        key = (sql, tuple(args), self.version())
        if self.key == key and not self.db.in_transaction:
            yield from self.rows
            return
        self.clear()
        rows = []
        for row in self.db.execute(sql, args):
            if rows is not None:
                if len(rows) < self.limit:
                    rows.append(row)
                else:
                    # 超过上限仍完整流式汇总，不能用截断的结果作为下一次查询的输入。
                    rows = None
            yield row
        if rows is not None and not self.db.in_transaction and self.version() == key[-1]:
            self.key, self.rows = key, rows


def report(db, q, *, project_key=None, groups_cache=None, conversations=False):
    start, end = window(q)
    # 项目栏始终按所选来源和日期汇总。先记入项目栏，再按项目和模型过滤详情，避免重复扫库。
    filters = {k: v for k, v in q.items() if k != "model"} if project_key else q
    cond, args = where(filters)
    projects = defaultdict(empty) if project_key else None
    cfg = preferences(db)
    rates = Book(db)
    hourly = start == end
    period = (
        "hr" if hourly else "substr(day,1,7)" if (end - start).days > 365 else "day"
    )
    # 将显式费用和需估价的事件拆组，按服务模式计价后才能合并。SQLite 只返回必要列。
    sql = f"""select {period} bucket,day,{TIER} high,agent,provider,project,model,role,mode,sid,
    min(stamp) first,max(stamp) last,count(*) requests,sum(status in ('error','failed')) failures,
    coalesce(sum(latency),0) latency,count(latency) timed,sum(inp) inp,sum(cache) cache,
    sum(writing) writing,sum(out) out,sum(reason) reason,sum(reported) reported,
    coalesce(sum(microcredits) filter(where agent='WorkBuddy'),0) credits,count(microcredits) filter(where agent='WorkBuddy') credit_records,
    coalesce(sum(microcredits) filter(where agent='Qoder'),0) qoder_credits,count(microcredits) filter(where agent='Qoder') qoder_credit_records,
    coalesce(sum(microcredits) filter(where agent='TRAE'),0) trae_credits,count(microcredits) filter(where agent='TRAE') trae_credit_records,
    sum(status='unmetered') unmetered
    from events left join wb_points using(agent,provider,uid) where {cond} group by bucket,day,high,agent,provider,project,model,role,mode,sid,reported is null"""
    full = empty()
    tables = {k: defaultdict(empty) for k in DIMS}
    # 按模型保留去重后的报价来源，界面可以直接解释别名及第三方参考价。
    quote_sources = defaultdict(set)
    buckets = defaultdict(empty)
    frame = q.get("dimension", "model")
    if frame not in DIMS:
        raise ValueError("未知统计维度")
    slices = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    column = q.get("column")
    if column and (column not in DIMS or column == frame):
        raise ValueError("行和列需选择不同维度")
    matrix = defaultdict(lambda: [0, 0, 0, 0])
    source = groups_cache.read(sql, args) if groups_cache is not None else db.execute(sql, args)
    for row in source:
        r = dict(row)
        known = r["reported"] is not None
        actual, est, components, missing = price(r, rates)
        r.update(
            reported=actual,
            estimated=est,
            unknown=missing,
            priced=r["requests"] if known else 0,
        )
        r.update(zip(CLASSES, components))
        r["session"] = "\x1f".join([r["agent"], r["provider"], r["sid"]])
        if projects is not None:
            project = projects[r["project"]]
            if "id" not in project:
                project["id"] = project_key(r["project"])
            fold(project, r)
            # 在项目/模型筛选前按项目和会话联合分组。侧栏与项目同口径，跨目录的会话不会算错。
            if conversations:
                sessions = project.setdefault("conversations", {})
                if r["session"] not in sessions:
                    item = dict(label=project_key(r["session"]) if r["sid"] else "",
                                agent=r["agent"], tokens=0, records=0, last=0, usd=0,
                                unpriced_tokens=0, unmetered_records=0, models=set(),
                                subagent=r["role"] == "subagent")
                    if r["agent"] == "DeepSeek Harness" and r["sid"]:
                        item["sessionRef"] = project_key(r["sid"])
                    sessions[r["session"]] = item
                item = sessions[r["session"]]
                item["tokens"] += r["inp"] + r["out"]
                item["records"] += r["requests"]
                item["unpriced_tokens"] += missing
                item["unmetered_records"] += r["unmetered"]
                item["usd"] += actual + est
                item["last"] = max(item["last"], r["last"])
                item["models"].add(r["model"])
            if q.get("project_id") and project["id"] != q["project_id"]:
                continue
            if q.get("model") and r["model"] != q["model"]:
                continue
        if known:
            quote_sources[r["model"]].add(("数据源上报", r["model"]))
        elif r["inp"] or r["out"]:
            ident = (r["model"], r["provider"], r["day"], r["high"])
            _, title, _, _ = rates.resolve(*ident)
            quote_sources[r["model"]].add((title, rates.matched.get(ident, r["model"])))
        fold(full, r)
        fold(buckets[r["bucket"]], r)
        for dim, table in tables.items():
            dest = table[r[dim]]
            fold(dest, r)
            if dim == "session":
                dest.update(
                    agent=r["agent"],
                    provider=r["provider"],
                    project=r["project"],
                    sid=r["sid"],
                )
        v = slices[r["bucket"]][r[frame]]
        # 帧内先保留整数金额，前端按需选择成本、Token 或记录数。
        v[0] += actual + est
        v[1] += r["inp"] + r["out"]
        v[2] += r["requests"]
        v[3] += missing
        if column:
            cell = matrix[(r[frame], r[column])]
            for i, d in enumerate(
                (actual + est, r["inp"] + r["out"], r["requests"], missing)
            ):
                cell[i] += d
    if hourly:
        ticks = [f"{h:02d}" for h in range(24)]
    elif period == "day":
        ticks = [
            str(start + dt.timedelta(days=i)) for i in range((end - start).days + 1)
        ]
    else:
        ticks = sorted(buckets)
    trend = [
        {**finish(buckets[t], t), "parts": [[k, *v] for k, v in slices[t].items()]}
        for t in ticks
    ]
    groups = {
        dim: sorted(
            [finish(v, k) for k, v in table.items()],
            key=lambda a: (a["usd"], a["tokens"]),
            reverse=True,
        )
        for dim, table in tables.items()
    }
    result = {
        "summary": finish(full),
        "quotes": {k: sorted(v) for k, v in quote_sources.items()},
        "groups": groups,
        "trend": trend,
        "dimension": frame,
        "matrix": [[a, b, *v] for (a, b), v in matrix.items()],
        "grain": "hour" if hourly else "day" if period == "day" else "month",
        "from": str(start),
        "to": str(end),
        "fx": cfg["fx"],
    }
    if projects is not None:
        # 搜索需要模型名称；只给面板传目录末段和短引用，不把路径带入界面。
        result["projects"] = [
            dict(
                id=row["id"], name=key.replace("\\", "/").rstrip("/").split("/")[-1][:128],
                models=sorted(row["models"]), tokens=row["inp"] + row["out"],
                usd=(row["estimated"] + row["reported"]) / 1e9, last=row["last"],
                **(dict(unpriced_tokens=row["unknown"], conversations=[
                    dict(item, usd=item["usd"] / 1e9, models=sorted(item["models"]))
                    for item in row["conversations"].values()
                ]) if conversations else {}),
            )
            for key, row in projects.items()
        ]
    return result


def details(db, q):
    cond, args = where(q)
    limit = min(max(int(q.get("limit", 50)), 1), 200)
    offset = max(0, int(q.get("offset", 0)))
    rates = Book(db)
    rows = []
    for event in db.execute(
        f"""select events.*,
        case when agent='WorkBuddy' then microcredits/1000000.0 end credits,
        case when agent='Qoder' then microcredits/1000000.0 end qoder_credits,
        case when agent='TRAE' then microcredits/1000000.0 end trae_credits,
        (status='unmetered') unmetered
        from events left join wb_points using(agent,provider,uid) where {cond} order by stamp desc,uid desc limit ? offset ?""",
        [*args, limit + 1, offset],
    ):
        entry = dict(event)
        if entry["agent"] == "Cherry Studio":
            fee = db.execute(
                "select nano_cny,fx from cny_fees where uid=? and agent=? and provider=?",
                (entry["uid"], entry["agent"], entry["provider"]),
            ).fetchone()
            if fee:
                entry.update(reported_cny=fee[0] / 1e9, original_fx=fee[1])
        if entry["agent"] == "Antigravity" and entry["sid"]:
            ref = db.execute(
                "select at,usd,sub from ag_estimate where sid=?", (entry["sid"],)
            ).fetchone()
            if ref:
                entry["session_estimate"] = dict(ref)
        actual, est, parts, unknown = price(entry, rates)
        rate, src, day, tier = rates.resolve(
            entry["model"], entry["provider"], entry["day"], input_band(entry["inp"])
        )
        entry.update(
            price_model=rates.matched.get(
                (
                    entry["model"],
                    entry["provider"],
                    entry["day"],
                    input_band(entry["inp"]),
                ),
                entry["model"],
            ),
            price_source=src if entry["reported"] is None else "数据源上报",
            price_day=day,
            price_tier=tier,
            unit_price=rate,
        )
        entry.update(
            usd=(actual + est) / 1e9, unknown=unknown, components=parts, estimated=est
        )
        rows.append(entry)
    return {"items": rows[:limit], "more": len(rows) > limit, "offset": offset}
