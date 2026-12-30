"""只查询显式配置的账户。凭据来自本机保险库或兼容的进程环境，远程请求不携带任何本地会话信息。"""

import datetime as dt
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from .store import config, number, field, timestamp, preferences, price
from .prices import Book, TIER

from . import cn_quota

MANDATORY = {
    **cn_quota.ENDPOINTS,
    "openrouter": (
        "OpenRouter",
        "https://openrouter.ai/api/v1/credits",
        "AGENT_USAGE_OPENROUTER_KEY",
    ),
    "deepseek": (
        "DeepSeek",
        "https://api.deepseek.com/user/balance",
        "AGENT_USAGE_DEEPSEEK_KEY",
    ),
    "anthropic": (
        "Claude 组织费用",
        "https://api.anthropic.com/v1/organizations/cost_report",
        "AGENT_USAGE_ANTHROPIC_ADMIN_KEY",
    ),
    "openai": (
        "OpenAI 组织费用",
        "https://api.openai.com/v1/organization/costs",
        "AGENT_USAGE_OPENAI_ADMIN_KEY",
    ),
}


def snapshot(db, q, *, owner=None):
    """以时间戳保护最新快照，过期窗口不能推断为已恢复全额。"""
    name = field(q["name"])
    if not name or q["kind"] not in ("window", "balance", "cost", "budget"):
        raise ValueError("额度类型无效")
    body = {
        "name": name,
        "kind": q["kind"],
        "unit": field(q["unit"], 20),
        "at": timestamp(q["at"]),
    }
    for key in ("used", "remaining", "limit"):
        if q.get(key) is not None:
            body[key] = float(
                number(q[key], 10**12, -(10**12) if key != "limit" else 0)
            )
    # 仅官方查询的 DeepSeek 余额保留充值、赠送分项。不要从自由文本或其他平台推断。
    if owner == "deepseek":
        for k in ("recharged", "granted"):
            if k in q:
                body[k] = float(number(q[k], 10**12, -(10**12)))
    for k in ("source", "account", "bucket", "window", "group", "amount_unit"):
        if q.get(k):
            body[k] = field(q[k])
    if q.get("models"):
        body["models"] = [field(m) for m in q["models"][:50]]
    if q.get("amount") is not None:
        body["amount"] = float(number(q["amount"]))
    for k in ("disabled", "shared"):
        if q.get(k) is True:
            body[k] = True
    if "used" not in body and "remaining" not in body and not body.get("disabled"):
        raise ValueError("额度缺少数量")
    if q.get("reset"):
        body["reset"] = timestamp(q["reset"])
    if q.get("note"):
        body["note"] = field(q["note"], 240)
    # owner 只由内部查询设置。导入和插件上报不能伪造绑定状态，也不能覆盖受管快照。
    key = "google:" + field(q["identity"], 40) if q.get("identity") else name
    if owner:
        body["owner"] = owner
        key = "account:" + owner + ":" + key
    elif key.startswith("account:"):
        raise ValueError("该名称只供账户中心使用")
    db.execute(
        """insert into snapshots values(?,?) on conflict(name) do update set payload=excluded.payload
      where json_extract(snapshots.payload,'$.at')<=json_extract(excluded.payload,'$.at')""",
        (
            key,
            json.dumps(body, ensure_ascii=False),
        ),
    )


def codex_limits(payload, at):
    if not isinstance(payload, dict):
        return
    for k in ("primary", "secondary"):
        win = payload.get(k)
        if not win or win.get("used_percent") is None:
            continue
        minutes = int(win.get("window_minutes") or 0)
        label = (
            (
                f"{minutes//1440} 天"
                if minutes % 1440 == 0
                else f"{minutes//60} 小时" if minutes % 60 == 0 else f"{minutes} 分钟"
            )
            if minutes
            else k
        )
        name = payload.get("limit_name") or payload.get("limit_id") or "codex"
        pct = float(number(win["used_percent"]))
        yield dict(
            name=f"Codex · {label}" + (f" · {name}" if name != "codex" else ""),
            kind="window",
            at=at,
            reset=win.get("resets_at"),
            unit="%",
            limit=100,
            used=pct,
            remaining=max(0, 100 - pct),
            note="本机日志快照 · " + str(payload.get("plan_type") or "Codex"),
        )


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(url, headers):
    return request_json(url, headers)


def request_json(url, headers, data=None):
    # 拒绝重定向，避免密钥随跳转发送给其他域。自定义端点只能在本机配置文件内声明。
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.fragment:
        raise ValueError("端点需使用 HTTPS")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            **headers,
            "Accept": "application/json",
            "User-Agent": "Agent-Usage/1",
        },
    )
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=10) as r:
        blob = r.read(2_000_001)
        if len(blob) > 2_000_000:
            raise ValueError("响应体过大")
        return json.loads(blob, parse_float=Decimal)


def dig(obj, key):
    for part in key.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def query(kind, name, key, custom=None, fetch=get):
    if kind in cn_quota.ENDPOINTS:
        return cn_quota.query(kind, key, fetch)
    instant = dt.datetime.now(dt.timezone.utc)
    now = int(instant.timestamp())
    params = dict(at=now, name=name, kind="balance", unit="USD", note="供应商查询")
    headers = {"Authorization": "Bearer " + key}
    url = custom["url"] if custom else MANDATORY[kind][1]
    if kind in ("openai", "anthropic"):
        first = instant.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        args = {"start_time": int(first.timestamp()), "end_time": now, "limit": 31}
        if kind == "anthropic":
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
            args = {
                "starting_at": first.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "ending_at": instant.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "limit": 31,
            }
        amount = Decimal(0)
        for i in range(100):
            data = fetch(url + "?" + urllib.parse.urlencode(args), headers)
            for bucket in data["data"]:
                for result in bucket["results"]:
                    v = result["amount"]
                    # Claude 报告的十进制金额以美分计，OpenAI 的 value 以美元计。
                    if kind == "anthropic":
                        if result["currency"].lower() != "usd":
                            raise ValueError("货币格式未知")
                        amount += Decimal(str(v)) / 100
                        continue
                    if v["currency"].lower() != "usd":
                        raise ValueError("货币格式未知")
                    amount += Decimal(str(v["value"]))
            if not data.get("has_more") and not data.get("next_page"):
                break
            if not data.get("next_page") or data["next_page"] == args.get("page"):
                raise ValueError("费用分页不完整")
            args["page"] = data["next_page"]
        else:
            raise ValueError("费用页数过多")
        return [
            {
                **params,
                "kind": "cost",
                "used": amount,
                "note": "本月累计 · UTC · 组织费用",
            }
        ]
    if custom:
        header = custom.get("header", "Authorization")
        if header.lower() not in ("authorization", "x-api-key", "api-key"):
            raise ValueError("不支持的密钥头")
        headers = {header: custom.get("prefix", "Bearer ") + key}
    data = fetch(url, headers)
    if kind == "openrouter":
        bought = Decimal(str(data["data"]["total_credits"]))
        spent = Decimal(str(data["data"]["total_usage"]))
        return [{**params, "limit": bought, "used": spent, "remaining": bought - spent}]
    if kind == "deepseek":
        return [
            {
                **params,
                "name": name + " · " + a["currency"],
                "source": "DeepSeek",
                "unit": a["currency"],
                "remaining": a["total_balance"],
                "recharged": a["topped_up_balance"],
                "granted": a["granted_balance"],
                "note": "充值 "
                + str(a["topped_up_balance"])
                + " · 赠送 "
                + str(a["granted_balance"]),
            }
            for a in data["balance_infos"]
        ]
    params.update(
        unit=custom["unit"], kind=custom.get("kind", "balance"), note="自定义查询"
    )
    for k in ("used", "remaining", "limit", "reset"):
        if custom.get(k):
            params[k] = dig(data, custom[k])
    return [params]


def connections():
    entries = [(k, v[0], v[2], None) for k, v in MANDATORY.items()]
    for extra in config().get("providers", []):
        entries.append(
            ("custom", field(extra["name"]), field(extra.get("key_env", "")), extra)
        )
    for k, name, var, conf in entries:
        if (not conf or var) and not re.fullmatch(r"AGENT_USAGE_[A-Z][A-Z0-9_]*", var):
            raise ValueError("环境变量名需以 AGENT_USAGE_ 开头")
        yield k, name, var, conf


def refresh(db, only=None, temporary=None):
    from .google_usage import refresh as refresh_google

    # 单次密钥仅用于指定的国内平台，不允许自定义目的地或本地命令。
    if only is not None and only not in cn_quota.TIPS:
        raise ValueError("不支持此查询来源")
    if temporary is not None:
        if (
            not only
            or not MANDATORY[only][1]
            or not isinstance(temporary, str)
            or not temporary.strip()
            or len(temporary) > 8192
            or any(c.isspace() for c in temporary)
        ):
            raise ValueError("请检查本次查询的密钥格式")
    from . import accounts

    errors = [] if only else refresh_google(db)
    if not only and accounts.saved(db, "gemini"):
        errors.extend(accounts.refresh_saved(db, "gemini"))
    for k, name, var, conf in connections():
        if only and k != only:
            continue
        account_id = accounts.gateway_id(conf) if conf else k
        if temporary is None and accounts.saved(db, account_id):
            errors.extend(accounts.refresh_saved(db, account_id))
            continue
        key = temporary if temporary is not None else os.getenv(var)
        if not key or (k == "baidu" and not os.getenv("AGENT_USAGE_BAIDU_SK")):
            if only:
                errors.append(name + " · 未配置查询凭据")
            continue
        state = "已连接"
        try:
            records = query(k, name, key, conf)
            if not records:
                raise ValueError("空数据")
            with db:
                for rec in records:
                    snapshot(db, rec)
        except Exception as e:
            state = "查询失败"
            # 外部响应和 URL 可能携带敏感字段，界面仅显示分类后的错误。
            code = (
                "HTTP " + str(e.code)
                if isinstance(e, urllib.error.HTTPError)
                else "网络或返回格式异常"
            )
            errors.append(name + " · " + code + "，保留上次数据")
        if k in cn_quota.TIPS:
            with db:
                db.execute(
                    "insert or replace into source_status values(?,?,?)",
                    (k, int(time.time()), state),
                )
    return errors


def balances(db):
    from .google_usage import providers as google_providers
    from . import accounts

    result = [
        json.loads(row[0])
        for row in db.execute("select payload from snapshots order by name")
    ]
    now = int(time.time())
    for r in result:
        if r.get("reset"):
            r["seconds_left"] = max(0, r["reset"] - now)
            r["expired"] = r["reset"] <= now
    settings = preferences(db)
    if settings["budget"]:
        # 本地预算固定按当地自然月，不跟随图表的临时筛选范围。
        today = dt.date.today()
        rules = Book(db)
        used = missing = 0
        for r in db.execute(
            f"""select model,mode,provider,day,{TIER} high,sum(inp) inp,sum(out) out,sum(cache) cache,
            sum(writing) writing,sum(reported) reported from events where day between ? and ?
            group by model,mode,provider,day,high,reported is null""",
            (str(today.replace(day=1)), str(today)),
        ):
            actual, est, _, unknown = price(r, rules)
            used += actual + est
            missing += unknown
        used /= 1e9
        result.insert(
            0,
            dict(
                name="本月本地预算",
                kind="budget",
                unit="USD",
                used=used,
                limit=settings["budget"],
                remaining=settings["budget"] - used,
                at=int(time.time()),
                note="已计价部分 · 含估算" + (" · 含未定价记录" if missing else ""),
            ),
        )
    states = {r["k"]: r["status"] for r in db.execute("select * from source_status")}
    return {
        "items": result,
        "accounts": accounts.profiles(db),
        "canSave": os.name == "nt",
        "providers": google_providers(db)
        + [
            {
                "name": n,
                "variable": var,
                "connected": accounts.saved(
                    db, accounts.gateway_id(conf) if conf else k
                )
                or bool(os.getenv(var))
                and (k != "baidu" or bool(os.getenv("AGENT_USAGE_BAIDU_SK"))),
                **(
                    {
                        "id": k,
                        "hint": cn_quota.TIPS[k],
                        "host": urllib.parse.urlsplit(MANDATORY[k][1]).hostname,
                        "state": states.get(k, ""),
                        "command": " ".join(cn_quota.CLI_COMMANDS.get(k, ())),
                        "extra": "AGENT_USAGE_BAIDU_SK" if k == "baidu" else "",
                    }
                    if k in cn_quota.TIPS
                    else {}
                ),
            }
            for k, n, var, conf in connections()
        ],
    }
