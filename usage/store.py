"""统一用量口径。只写独立账本，第三方数据按来源和请求 ID 幂等处理。"""

import datetime as dt
import json
import os
import re
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = json.loads((ROOT / "usage/catalog.json").read_text("utf-8"))
COLUMNS = "uid,agent,provider,stamp,day,hr,project,sid,model,role,mode,inp,cache,writing,out,reason,reported,latency,status,quality"
SCHEMA = """
create table if not exists calls(
 uid text, agent text, provider text, stamp integer, day text, hr text,
 project text, sid text, model text, role text, mode text, inp integer, cache integer,
 writing integer, out integer, reason integer, reported integer, latency integer, status text, quality text,
 primary key(agent,provider,uid));
create index if not exists byday on calls(day);
create table if not exists wb_points(uid text,agent text,provider text,microcredits integer,
 primary key(agent,provider,uid));
create table if not exists cny_fees(uid text,agent text,provider text,nano_cny integer,fx real,
 primary key(agent,provider,uid));
create table if not exists scanned(path text primary key, size integer, modified integer, issues integer);
create table if not exists preferences(k text primary key, v text);
create table if not exists snapshots(name text primary key, payload text);
create table if not exists ag_totals(sid text primary key,inp integer,out integer);
create table if not exists ag_estimate(sid text primary key,at integer,usd real,sub real);
create index if not exists by_session on calls(agent,sid,quality);
create table if not exists protected_data(k text primary key, sealed blob not null);
create table if not exists source_status(k text primary key,at integer,status text);
"""
BUILTIN = {"fx": 6.8, "budget": 0, "prices": {}}


def home():
    # 发布版默认把账本放在程序旁，源码运行时与 Git 工作树分开。
    import sys

    base = (
        Path(sys.executable).parent / "data"
        if getattr(sys, "frozen", False)
        else Path.home() / ".agent-usage"
    )
    return Path(os.getenv("AGENT_USAGE_HOME", base)).resolve()


def config():
    path = home() / "config.json"
    return json.loads(path.read_text("utf-8-sig")) if path.exists() else {}


def database():
    home().mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(home() / "ledger.sqlite", timeout=15, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("pragma journal_mode=WAL")
    from .prices import HISTORY

    db.executescript(SCHEMA + HISTORY)
    return db


def preferences(db):
    return {
        **BUILTIN,
        **{k: json.loads(v) for k, v in db.execute("select k,v from preferences")},
    }


def number(v, high=10**12, minimum=0):
    try:
        n = Decimal(str(v))
        if n.is_finite() and minimum <= n <= high:
            return n
    except (InvalidOperation, ArithmeticError):
        pass
    raise ValueError("数值无效或超出范围")


def count(v):
    n = number(v)
    if n != int(n):
        raise ValueError("Token 需要非负整数")
    return int(n)


def field(v, size=160):
    if not isinstance(v, str) or len(v) > size or any(ord(c) < 32 for c in v):
        raise ValueError("标签格式不正确")
    return v.strip()


def save_settings(db, values):
    result = {}
    for k, v in values.items():
        if k in ("fx", "budget"):
            result[k] = float(
                number(
                    v, 10**9 if k == "budget" else 10000, 0 if k == "budget" else 0.0001
                )
            )
        elif k == "prices":
            if not isinstance(v, dict) or len(v) > 500:
                raise ValueError("单价表无效")
            result[k] = {}
            for model, prices in v.items():
                if not field(model) or not isinstance(prices, list) or len(prices) != 4:
                    raise ValueError("请填写每百万 Token 的四项美元单价")
                result[k][model.strip()] = [float(number(p, 1000000)) for p in prices]
        else:
            raise ValueError("不支持的设置")
    with db:
        db.executemany(
            "insert or replace into preferences values(?,?)",
            [(k, json.dumps(v)) for k, v in result.items()],
        )
    return preferences(db)


def timestamp(v):
    if isinstance(v, (float, int)):
        return int(number(v / 1000 if v >= 10**12 else v, 4102444800, 1))
    t = dt.datetime.fromisoformat(field(v).replace("Z", "+00:00"))
    return timestamp(t.timestamp())


def normalize(r):
    """缓存属于输入，推理属于输出。兼容三类响应及扁平事件，金额单位为纳美元。"""
    if not isinstance(r, dict):
        raise ValueError("单条事件必须为 JSON 对象")
    agent, provider = field(r.get("agent", "")), field(r.get("provider", "API"))
    uid = field(r.get("id", r.get("responseId", "")), 512)
    if not agent or not uid or not provider:
        raise ValueError("须有 agent、provider 和唯一 id")
    at = timestamp(r.get("timestamp", r.get("created", r.get("created_at"))))
    when = dt.datetime.fromtimestamp(at)
    u = r.get("usage") or r.get("usageMetadata") or r.get("usage_metadata") or r
    if not isinstance(u, dict):
        raise ValueError("usage 无效")
    if any(
        k in u
        for k in (
            "promptTokenCount",
            "prompt_token_count",
            "input_token_count",
            "thinking_tokens",
            "cache_read_tokens",
        )
    ):
        from .google_usage import google_tokens

        u = google_tokens(u)
    ci = u.get("input_tokens_details") or u.get("prompt_tokens_details") or {}
    co = u.get("output_tokens_details") or u.get("completion_tokens_details") or {}
    read = count(
        u.get(
            "cached_input_tokens",
            u.get(
                "cache_read_input_tokens",
                ci.get(
                    "cached_tokens",
                    u.get(
                        "prompt_cache_hit_tokens", u.get("cachedContentTokenCount", 0)
                    ),
                ),
            ),
        )
    )
    write = count(
        u.get("cache_write_input_tokens", u.get("cache_creation_input_tokens", 0))
    )
    inp = count(
        u.get("input_tokens", u.get("prompt_tokens", u.get("promptTokenCount", 0)))
    )
    if "cache_read_input_tokens" in u or "cache_creation_input_tokens" in u:
        inp += read + write
    reason = count(
        u.get(
            "reasoning_output_tokens",
            co.get("reasoning_tokens", u.get("thoughtsTokenCount", 0)),
        )
    )
    out = count(
        u.get(
            "output_tokens",
            u.get("completion_tokens", u.get("candidatesTokenCount", 0)),
        )
    )
    if "promptTokenCount" in u:
        inp += count(u.get("toolUsePromptTokenCount", 0))
        out += reason
    total = u.get("total_tokens", u.get("totalTokenCount"))
    if (
        inp < read + write
        or out < reason
        or (total is not None and count(total) != inp + out)
    ):
        raise ValueError("总量或输入、输出的子项不一致")
    status = field(r.get("status", "ok"), 32)
    # 部分客户端仅记录积分。保留会话与请求并显式标识 Token 缺失，避免把未知计为免费。
    if (
        not inp + out
        and status == "ok"
        and agent in ("Qoder", "TRAE")
        and r.get("agent_credit") is not None
    ):
        status = "unmetered"
    if (
        not inp + out
        and status not in ("error", "failed")
        and not (
            status == "unmetered"
            and agent in ("Qoder", "TRAE")
            and r.get("agent_credit") is not None
        )
        and r.get("cost_usd") is None
    ):
        raise ValueError("缺少有效的 Token 用量")
    usd = r.get("cost_usd")
    fee = None if usd is None else int((number(usd, 10**6) * 10**9).to_integral_value())
    latency = None if r.get("latency_ms") is None else count(r["latency_ms"])
    return (
        uid,
        agent,
        provider,
        at,
        when.strftime("%Y-%m-%d"),
        when.strftime("%H"),
        field(r.get("project", ""), 1024) or "未归属",
        field(r.get("session_id", ""), 512),
        field(r.get("model", r.get("modelVersion", ""))) or "未知模型",
        field(r.get("role", "main")),
        field(r.get("mode", "standard")),
        inp,
        read,
        write,
        out,
        reason,
        fee,
        latency,
        status,
        field(r.get("quality", "reported")),
    )


def insert(db, rows):
    # 批次要么全部通过校验，要么整批回滚。同一请求的不同用量需显式修正，不能静默覆盖。
    added = 0
    for r in rows:
        cny = None
        if r.get("cost_cny") is not None and r.get("agent") == "Cherry Studio":
            if r.get("cost_usd") is not None:
                raise ValueError("一笔请求不可同时登记两种货币")
            # 固定首次入账时的本机汇率。重新扫描或之后修改汇率不会改变当时上报的美元折算值。
            cny = int((number(r["cost_cny"], 10**6) * 10**9).to_integral_value())
            prior = db.execute(
                "select nano_cny,fx from cny_fees where uid=? and agent=? and provider=?",
                (r["id"], r["agent"], r["provider"]),
            ).fetchone()
            if prior and prior[0] != cny:
                raise ValueError("原始金额不匹配")
            fx = prior[1] if prior else preferences(db)["fx"]
            r = {**r, "cost_usd": Decimal(cny) / 10**9 / Decimal(str(fx))}
        event = normalize(r)
        # 沿用已有积分表的复合键。各平台独立累计百万分之一积分，跨平台和现金不可相加。
        points = (
            r.get("wb_credit")
            if event[1] == "WorkBuddy"
            else (r.get("agent_credit") if event[1] in ("Qoder", "TRAE") else None)
        )
        credit = (
            None
            if points is None
            else int((number(points, 10**7) * 1_000_000).to_integral_value())
        )
        cur = db.execute(
            "insert or ignore into calls values(" + ",".join(["?"] * 20) + ")", event
        )
        if cur.rowcount:
            if cny is not None:
                db.execute(
                    "insert into cny_fees values(?,?,?,?,?)", (*event[:3], cny, fx)
                )
            if credit is not None:
                db.execute(
                    "insert into wb_points values(?,?,?,?)", (*event[:3], credit)
                )
            added += 1
        else:
            old = db.execute(
                "select * from calls where uid=? and agent=? and provider=?", event[:3]
            ).fetchone()
            if tuple(old) != event:
                raise ValueError("相同请求 ID 已存在且内容不同")
            if credit is not None:
                old_credit = db.execute(
                    "select microcredits from wb_points where uid=? and agent=? and provider=?",
                    event[:3],
                ).fetchone()
                if old_credit is None:
                    db.execute(
                        "insert into wb_points values(?,?,?,?)", (*event[:3], credit)
                    )
                elif old_credit[0] != credit:
                    raise ValueError("相同请求的积分不一致")
    return added


def bridge_path():
    name = config().get("codex_ledger")
    return Path(name).expanduser().resolve() if name else None


def view(db):
    """保留 Codex Usage 的原始去重口径。只读挂载期间不重复计算原始 JSONL。"""
    proxy = config().get("cc_proxy")
    # 同一会话混用了两种采集方式时取覆盖量较多的一种，数量相等时用有明细的来源。
    # 缺少会话 ID 时不能把不相关的请求归到同一个会话。
    db.execute("""create temp view local_calls as
        with totals as (select agent,sid,
            sum(case when quality in ('agy-status','gemini-command') then inp+out else 0 end) sampled,
            sum(case when quality in ('agy-result','gemini-log') then inp+out else 0 end) detailed
            from calls where sid!='' and quality in ('agy-status','agy-result','gemini-command','gemini-log')
            group by agent,sid)
        select a.* from calls a left join totals t on a.agent=t.agent and a.sid=t.sid
        where t.sid is null or a.quality not in ('agy-status','agy-result','gemini-command','gemini-log')
           or (a.quality in ('agy-status','gemini-command') and t.sampled>t.detailed)
           or (a.quality in ('agy-result','gemini-log') and t.detailed>=t.sampled)""")
    # 同一会话既有客户端逐次调用又有导出汇总时优先原生数据；没有会话号时仅依赖事件 ID。
    db.execute("""create temp view native_calls as select a.* from local_calls a
        where (a.quality!='cherry-agent' or not exists (
        select 1 from calls x where x.agent=a.agent and x.sid=a.sid and x.quality='cherry-transcript'))
        and (a.quality not in ('trae-export','qoder-export','cherry-legacy') or a.sid='' or not exists (
        select 1 from calls x where x.agent=a.agent and x.sid=a.sid and x.quality in ('trae','qoder','cherry','cherry-transcript','cherry-agent')
        ))""")
    db.execute("create temp view incoming as select * from native_calls")
    if proxy:
        # 使用本地明确列出的客户端，排除 CC Switch 从 JSONL 回填的所有会话。
        # 旧版 Codex 等输入只含缓存读，新格式可能还含写入，最终统一到输入含缓存的口径。
        db.execute(
            "attach database ? as cc",
            (Path(proxy["path"]).expanduser().resolve().as_uri() + "?mode=ro",),
        )
        db.execute("create temp table allowed(app primary key)")
        db.executemany(
            "insert or ignore into allowed values(?)",
            [(field(k),) for k in proxy["apps"]],
        )
        db.commit()
        db.execute("drop view temp.incoming")
        db.execute(
            """create temp view incoming as select * from native_calls
          union all select l.request_id,'CC · '||l.app_type,coalesce(nullif(p.name,''),l.provider_type,'API'),
          l.created_at,date(l.created_at,'unixepoch','localtime'),strftime('%H',l.created_at,'unixepoch','localtime'),
          '未归属',coalesce(l.session_id,''),coalesce(nullif(l.model,''),l.request_model,'未知模型'),'main','standard',
          case when l.app_type in ('codex','gemini','grokbuild') and l.input_token_semantics=1
                  and l.input_tokens>=l.cache_read_tokens+l.cache_creation_tokens then l.input_tokens
               when l.app_type in ('codex','gemini','grokbuild') and l.input_token_semantics=0
                  and l.input_tokens>=l.cache_read_tokens then l.input_tokens+l.cache_creation_tokens
               else l.input_tokens+l.cache_read_tokens+l.cache_creation_tokens end,
          l.cache_read_tokens,l.cache_creation_tokens,l.output_tokens,0,
          case when cast(l.total_cost_usd as real)>0 then cast(round(cast(l.total_cost_usd as real)*1e9) as integer) end,
          l.latency_ms,case when l.status_code>=400 then 'error' else 'ok' end,'cc-proxy'
          from cc.proxy_request_logs l join allowed a on a.app=l.app_type
          left join cc.providers p on p.app_type=l.app_type and p.id=l.provider_id where l.data_source='proxy'"""
        )
    path = bridge_path()
    if path is None:
        db.execute("create temp view events as select * from incoming")
        return
    if not path.is_file():
        raise ValueError("找不到配置的 Codex 账本，请检查数据源路径")
    db.execute("attach database ? as cu", (path.as_uri() + "?mode=ro",))
    db.execute(
        """create temp view events as select * from incoming where quality!='codex-jsonl'
    union all select id,'Codex','OpenAI',usage_at,local_date,substr(local_hour,12,2),
    coalesce(nullif(project_path,''),'未归属'),coalesce(session_id,''),coalesce(nullif(model,''),'未知模型'),
    coalesce(nullif(agent_type,''),'main'),service_mode,input_tokens,cached_input_tokens,cache_write_input_tokens,
    output_tokens,reasoning_output_tokens,null,null,'ok',confidence from cu.usage_events
    where provenance='session_jsonl' and usage_at<>0"""
    )


def catalog():
    fields = ("input", "cached_input", "cache_write_input", "output")
    return {
        m["model"]: [m.get(f + "_usd_per_million") for f in fields]
        for m in CATALOG["catalog"]
    }


MULTIPLIERS = {
    (m["model"], mode): m.get(mode + "_multiplier")
    for m in CATALOG["catalog"]
    for mode in ("fast", "ultrafast")
}


def price(row, rates):
    """按分组计算四类费用，保留十亿分之一美元。上报费用优先，未定价与免费分开。"""
    if row["reported"] is not None:
        return row["reported"], 0, [0] * 4, 0
    key, mode = row["model"], row["mode"]
    if hasattr(rates, "resolve"):
        from .prices import input_band

        rate, _, _, _ = rates.resolve(
            key,
            row["provider"],
            row["day"],
            row["high"] if "high" in row.keys() else input_band(row["inp"]),
        )
    else:
        if key not in rates:
            key = re.sub(r"-\d{4}-\d{2}-\d{2}$", "", key)
        rate = rates.get(key)
    key = (
        re.sub(r"-\d{4}-\d{2}-\d{2}$", "", key)
        if (key, mode) not in MULTIPLIERS
        else key
    )
    mult = MULTIPLIERS.get((key, mode)) if mode in ("fast", "ultrafast") else 1
    counts = (
        row["inp"] - row["cache"] - row["writing"],
        row["cache"],
        row["writing"],
        row["out"],
    )
    costs, missing = [], 0
    for i, n in enumerate(counts):
        value = rate[i] if rate else None
        if value is None or (mult is None and Decimal(str(value)) != 0):
            missing += n
            costs.append(0)
        else:
            costs.append(int(Decimal(str(value)) * 1000 * n * Decimal(str(mult or 1))))
    return 0, sum(costs), costs, missing
