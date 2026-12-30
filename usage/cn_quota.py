"""国内平台的余额和套餐快照。不同产品的密钥、计量单位和有效期彼此独立。"""

import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import time
from .store import number, timestamp, field

# 只向绑定的官方主机发送该产品专用变量。禁止将套餐令牌拿去尝试其他域名。
ENDPOINTS = {
    "moonshot": (
        "月之暗面 · Kimi API",
        "https://api.moonshot.cn/v1/users/me/balance",
        "AGENT_USAGE_MOONSHOT_KEY",
    ),
    "kimi_code": (
        "Kimi Code",
        "https://api.kimi.com/coding/v1/usages",
        "AGENT_USAGE_KIMI_CODE_KEY",
    ),
    "glm": (
        "智谱 GLM Coding Plan",
        "https://open.bigmodel.cn/api/monitor/usage/quota/limit",
        "AGENT_USAGE_GLM_KEY",
    ),
    "minimax": (
        "MiniMax Coding Plan",
        "https://api.minimaxi.com/v1/api/openplatform/coding_plan/remains",
        "AGENT_USAGE_MINIMAX_KEY",
    ),
    "mimo": (
        "小米 MiMo Token Plan",
        "https://token-plan-cn.xiaomimimo.com/v1/platform/token_plan",
        "AGENT_USAGE_MIMO_KEY",
    ),
    "tokenhub": ("腾讯云 TokenHub", "", "AGENT_USAGE_TCCLI"),
    "aliyun": ("阿里云 · 百炼账户", "", "AGENT_USAGE_ALIYUN_CLI"),
    "volcengine": ("火山引擎 · 方舟账户", "", "AGENT_USAGE_VOLC_CLI"),
    "tencent": ("腾讯云 · 混元账户", "", "AGENT_USAGE_TENCENT_CLI"),
    "baidu": ("百度智能云 · 千帆账户", "", "AGENT_USAGE_BAIDU_AK"),
}
TIPS = {
    "deepseek": "DeepSeek 开放平台 · API 余额、充值与赠送余额",
    "moonshot": "国内开放平台人民币余额，区分现金与代金券",
    "kimi_code": "会员套餐 · 仅使用支持额度查询的 Kimi Code 凭据",
    "glm": "编程套餐与工具调用窗口 · 使用中国站专用密钥",
    "minimax": "国内套餐 · 按模型读取可用次数与到期时间",
    "mimo": "个人套餐 · 使用 tp- 开头的专用 Key 查询本周期积分",
    "tokenhub": "个人版 · 设置已配置腾讯云 CLI 的绝对路径，不读取本地密钥文件",
    "aliyun": "阿里云可用额度、现金与信控额度 · 独立于百炼 Token Plan",
    "volcengine": "火山引擎可用余额、现金与欠费 · 独立于方舟订阅",
    "tencent": "腾讯云国内站账户余额 · 与 TokenHub 套餐积分分开",
    "baidu": "百度智能云现金余额 · 使用有财务查询权限的独立 AK 与 SK",
}


# CLI 类型仅从专用环境变量读取可执行文件，网页不能指定可执行路径或传入额外参数。
CLI_COMMANDS = {
    "aliyun": ("aliyun", "bssopenapi", "QueryAccountBalance"),
    "volcengine": ("ve", "billing", "QueryBalanceAcct", "--output", "json"),
    "tencent": ("tccli", "billing", "DescribeAccountBalance", "--output", "json"),
    "tokenhub": ("tccli", "tokenhub", "DescribeTokenPlanPersonalPackage"),
}


def reset(value):
    if value is None or value == "":
        return None
    if isinstance(value, dict):
        value = value.get("seconds")
    if str(value).isdigit():
        value = int(value)
    if not value:
        return None
    return timestamp(value)


def run_cli(kind, path):
    """委托云厂商 CLI 签名。失败时丢弃 stdout/stderr，不从本地登录文件提取凭据。"""
    exe = Path(path).expanduser()
    name, *args = CLI_COMMANDS[kind]
    if (
        not exe.is_absolute()
        or exe.name.lower() not in (name, name + ".exe")
        or not exe.is_file()
    ):
        raise ValueError("官方 CLI 路径无效")
    if kind == "tokenhub":
        product = os.getenv("AGENT_USAGE_TOKENHUB_PRODUCT", "personal")
        if product not in ("personal", "personal-hunyuan"):
            raise ValueError("套餐类型不支持")
        args.extend(
            [
                "--ProductType",
                product,
                "--region",
                os.getenv("AGENT_USAGE_TOKENHUB_REGION", "ap-guangzhou"),
                "--output",
                "json",
            ]
        )
    p = subprocess.run(
        [str(exe), *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if p.returncode or len(p.stdout) > 1000000:
        raise ValueError("云账户查询失败")
    return json.loads(p.stdout)


def tccli(path):
    return run_cli("tokenhub", path)


def cash(value):
    # 阿里云金额字符串可能包含千分位；负数表示欠费，不能截断到零。
    raw = str(value).strip()
    if "," in raw:
        import re

        if not re.fullmatch(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw):
            raise ValueError("金额格式不正确")
        raw = raw.replace(",", "")
    return number(raw, 10**13, -(10**13))


def cloud_balance(kind, body, at):
    source = ENDPOINTS[kind][0]
    currency = "CNY"
    if kind == "aliyun":
        if str(body.get("Success", "true")).lower() != "true":
            raise ValueError("云账户查询失败")
        data = body.get("Data", body)
        currency = field(data["Currency"], 8).upper()
        if currency not in ("CNY", "USD", "JPY", "HKD", "EUR", "SGD"):
            raise ValueError("币种不支持")
        amount = cash(data["AvailableAmount"])
        parts = [
            ("现金", "AvailableCashAmount"),
            ("信控", "CreditAmount"),
            ("冻结", "FreezeAmount"),
        ]
    elif kind == "volcengine":
        if (body.get("ResponseMetadata") or {}).get("Error"):
            raise ValueError("云账户查询失败")
        data = body.get("Result", body)
        currency = field(data.get("Currency") or "CNY", 8).upper()
        if currency not in ("CNY", "USD"):
            raise ValueError("币种不支持")
        amount = cash(data["AvailableBalance"])
        parts = [
            ("现金", "CashBalance"),
            ("欠费", "ArrearsBalance"),
            ("冻结", "FreezeAmount"),
            ("信控", "CreditLimit"),
        ]
    elif kind == "tencent":
        data = body.get("Response", body)
        if data.get("Error"):
            raise ValueError("云账户查询失败")
        # 国内站返回单位为分。RealBalance 是高精度口径，Balance 是同一余额，不能相加。
        amount = cash(first(data, "RealBalance", "Balance")) / 100
        parts = []
    elif kind == "baidu":
        amount = cash(body["cashBalance"])
        parts = []
    else:
        raise ValueError("不支持的账户")
    details = [
        f"{title} {cash(data[k])} {currency}"
        for title, k in parts
        if data.get(k) not in (None, "")
    ]
    return dict(
        name=source,
        source=source,
        at=at,
        unit=currency,
        kind="balance",
        remaining=amount,
        note=" · ".join(["云账户共享余额", *details]),
    )


def baidu_balance(access_id, secret):
    """仅使用百度官方 SDK 签名固定的只读财务请求。SK 不进入请求头、URL 或账本。"""
    if not access_id or not secret:
        raise ValueError("缺少百度云凭据")
    from baidubce.auth import bce_v1_signer
    from baidubce.auth.bce_credentials import BceCredentials
    from baidubce import utils
    from .quotas import request_json

    # SDK 调试级别可记录鉴权细节。限制到警告及以上，避免宿主启用 DEBUG 后泄出。
    import logging

    logging.getLogger(bce_v1_signer.__name__).setLevel(logging.WARNING)
    host = b"billing.baidubce.com"
    path = b"/v1/finance/cash/balance"
    now = int(time.time())
    headers = {
        b"Host": host,
        b"Content-Type": b"application/json; charset=utf-8",
        b"Content-Length": b"0",
        b"x-bce-date": utils.get_canonical_time(now),
    }
    headers[b"Authorization"] = bce_v1_signer.sign(
        BceCredentials(access_id, secret), b"POST", path, headers, {}, timestamp=now
    )
    return request_json(
        "https://" + (host + path).decode("ascii"),
        {k.decode("ascii"): v.decode("ascii") for k, v in headers.items()},
        data=b"",
    )


def query(kind, key, fetch):
    if kind == "tokenhub":
        data = tccli(key)
    elif kind == "baidu":
        data = baidu_balance(key, os.getenv("AGENT_USAGE_BAIDU_SK"))
    elif kind in CLI_COMMANDS:
        data = run_cli(kind, key)
    else:
        # 智谱官方用量插件使用裸 Authorization。其他适配器遵循各自的 Bearer 协议。
        headers = {"Authorization": key if kind == "glm" else "Bearer " + key}
        data = fetch(ENDPOINTS[kind][1], headers)
    return list(parse(kind, data))


def first(obj, *keys):
    return next((obj[k] for k in keys if obj.get(k) is not None), None)


def parse(kind, body, at=None):
    """导入与在线查询使用同一路径。无数据或异常响应不会生成一个虚假的满额窗口。"""
    at = int(time.time()) if at is None else timestamp(at)
    source = ENDPOINTS[kind][0]
    data = body.get("data") if isinstance(body.get("data"), dict) else body

    def bucket(
        label,
        unit,
        limit=None,
        used=None,
        remaining=None,
        end=None,
        models=None,
        note="",
        shared=False,
        **extra,
    ):
        label = field(str(label), 115)
        item = dict(
            name=source + " · " + label,
            kind="window",
            source=source,
            window=label,
            unit=unit,
            at=at,
            models=models or [],
            note=note,
            reset=reset(end),
            shared=shared,
            **extra,
        )
        if limit is not None:
            limit = number(limit)
            item["limit"] = limit
        if used is not None:
            item["used"] = number(used)
        if remaining is not None:
            item["remaining"] = number(remaining)
        if limit is not None:
            if remaining is None and used is not None:
                item["remaining"] = max(0, limit - item["used"])
            if used is None and remaining is not None:
                if item["remaining"] > limit:
                    raise ValueError("余量大于总量")
                item["used"] = limit - item["remaining"]
        if "remaining" not in item and "used" not in item:
            raise ValueError("额度缺少计量")
        return item

    if kind in ("aliyun", "volcengine", "tencent", "baidu"):
        yield cloud_balance(kind, body, at)
    elif kind == "moonshot":
        note = []
        for k, title in [("cash_balance", "现金"), ("voucher_balance", "代金券")]:
            if data.get(k) is not None:
                note.append(f"{title} {number(data[k],10**12,-10**12)} 元")
        yield dict(
            name=source,
            kind="balance",
            source=source,
            unit="CNY",
            at=at,
            remaining=number(data["available_balance"], 10**12, -(10**12)),
            note=" · ".join(note),
        )
    elif kind == "mimo":
        q = data["quota"]
        # 小米文档规定无偏移量字符串为 UTC，不能按当前 Windows 本地时区解释。
        end = dt.datetime.fromisoformat(data["period"]["end_at"])
        if end.tzinfo is None:
            end = end.replace(tzinfo=dt.timezone.utc)
        yield bucket(
            "当前周期",
            "积分",
            q["total_credits"],
            q.get("used_credits"),
            q["remaining_credits"],
            end.timestamp(),
            shared=True,
            note="套餐 " + str(data.get("plan_code") or "个人版") + " · 周期结束时刻",
        )
    elif kind == "tokenhub":
        r = data.get("Response", data)
        note = " · ".join(
            [
                str(r.get("PackageStatus") or ""),
                f"当前周期结束 {r['PeriodEndDate']}" if r.get("PeriodEndDate") else "",
                *[
                    f"{v} {r[k]}"
                    for k, v in (
                        ("InputToken", "输入"),
                        ("CacheToken", "缓存"),
                        ("OutputToken", "输出"),
                    )
                    if k in r
                ],
            ]
        ).strip(" ·")
        # 总量是整个套餐的额度，不能把下一周期日期作为整份套餐重置时刻。
        yield bucket(
            str(r.get("ProductType", "personal")) + " · 套餐总量",
            "积分",
            r["TotalCredits"],
            r["TotalUsed"],
            end=r.get("ExpireTime"),
            shared=True,
            note="总量按套餐到期 · " + note,
            disabled=r.get("PackageStatus", "active") != "active",
        )
    elif kind == "glm":
        for item in data["limits"]:
            typ = item.get("type")
            if typ not in ("TOKENS_LIMIT", "TIME_LIMIT"):
                continue
            unit = str(item.get("unit", ""))
            span = {"3": "小时", "4": "天", "5": "月", "6": "周"}.get(unit)
            label = ("编程" if typ == "TOKENS_LIMIT" else "工具调用") + " · "
            label += (
                str(item.get("number") or (5 if unit == "3" else 1)) + " " + span
                if span
                else str(item.get("window") or typ)
            )
            end = item.get("nextResetTime")
            if item.get("percentage") is not None:
                rec = bucket(
                    label,
                    "%",
                    100,
                    number(item["percentage"], 100),
                    end=end,
                    shared=True,
                )
                if (
                    typ == "TIME_LIMIT"
                    and item.get("usage") is not None
                    and item.get("currentValue") is not None
                ):
                    rec.update(
                        amount=max(
                            0, number(item["usage"]) - number(item["currentValue"])
                        ),
                        amount_unit="次",
                    )
                yield rec
            elif item.get("currentValue") is not None:
                yield bucket(
                    label,
                    "次" if typ == "TIME_LIMIT" else "额度单位",
                    item.get("usage"),
                    item["currentValue"],
                    end=end,
                    shared=True,
                )
    elif kind == "minimax":
        if (body.get("base_resp") or {}).get("status_code") not in (None, 0, "0"):
            raise ValueError("接口状态异常")
        for item in data["model_remains"]:
            mid = str(item.get("model_name") or item.get("model") or "共享模型")
            # coding_plan/remains 旧版的 usage_count 实为剩余次数；优先显式 remaining。
            for prefix, window in (
                ("current_interval", "当前窗口"),
                ("current_weekly", "每周"),
                ("weekly", "每周"),
            ):
                total = item.get(prefix + "_total_count")
                left = first(
                    item,
                    prefix + "_remaining_count",
                    prefix + "_remains_count",
                    prefix + "_usage_count",
                )
                if left is None:
                    continue
                end = first(
                    item,
                    prefix + "_end_time",
                    "end_time" if prefix == "current_interval" else "weekly_end_time",
                )
                yield bucket(
                    mid + " · " + window,
                    "次",
                    total,
                    remaining=left,
                    end=end,
                    models=[mid],
                    note="以套餐接口返回的剩余次数为准",
                )
    elif kind == "kimi_code":
        seen = set()
        for i, entry in enumerate(
            [{"detail": data.get("usage") or {}}, *(data.get("limits") or [])]
        ):
            detail = entry.get("detail") or entry
            if first(detail, "remaining", "used") is None:
                continue
            win = entry.get("window") or {}
            dur = win.get("duration")
            unit = str(win.get("timeUnit") or win.get("time_unit") or "").split("_")[-1]
            label = "主周期" if i == 0 else f"窗口 {i}"
            if dur and unit:
                label = (
                    str(dur)
                    + " "
                    + {"HOUR": "小时", "DAY": "天", "MINUTE": "分钟", "WEEK": "周"}.get(
                        unit, unit
                    )
                )
                if unit == "MINUTE" and int(dur) % 60 == 0:
                    label = str(int(dur) // 60) + " 小时"
            seen.add(label)
            yield bucket(
                label,
                "额度单位",
                detail.get("limit"),
                detail.get("used"),
                detail.get("remaining"),
                first(detail, "resetTime", "reset_time", "resetsAt", "resetAt"),
                shared=True,
            )
        # 同时存在比例和精确计数时保留计数，避免重复展示同一额度池。
        usage = data.get("usages") or {}
        for camel, snake, label in (
            ("limit5h", "limit_5h", "5 小时"),
            ("limit7d", "limit_7d", "7 天"),
            ("limitMonthTotal", "limit_month_total", "月度总量"),
            ("limitMonthCode", "limit_month_code", "月度编程"),
        ):
            val = usage.get(camel) or usage.get(snake)
            if not val or label in seen or (label == "7 天" and "主周期" in seen):
                continue
            ratio = first(val, "usedRatio", "used_ratio")
            if ratio is not None:
                yield bucket(
                    label,
                    "%",
                    100,
                    number(ratio, 1) * 100,
                    end=first(val, "resetTime", "reset_time"),
                    shared=True,
                )
