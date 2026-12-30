"""公开单价目录。只访问固定的公开地址，不向价目网站发送本机模型、会话或密钥。"""

import datetime as dt
import json
import math
import re
import time
import zlib
from bisect import bisect_right
from decimal import Decimal
from functools import lru_cache

from .store import catalog, preferences, CATALOG

SOURCES = {
    "LiteLLM": "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json",
    "models.dev": "https://models.dev/api.json",
    "OpenRouter": "https://openrouter.ai/api/v1/models",
}
KEYS = (
    "input_cost_per_token",
    "cache_read_input_token_cost",
    "cache_creation_input_token_cost",
    "output_cost_per_token",
)
# 长上下文以单次输入为准。在 SQL 聚合前先分档，不对总输入套用高价。
THRESHOLDS = (512000, 272000, 256000, 200000, 128000, 100000, 32000)
TIER = "case " + " ".join(f"when inp>{k} then {k}" for k in THRESHOLDS) + " else 0 end"


def input_band(inp):
    return next((k for k in THRESHOLDS if inp > k), 0)


SAFE_ID = re.compile(r"^[\w.,:+/@~() -]{1,155}$")
HISTORY = """create table if not exists price_versions(source text,day text,items blob,
primary key(source,day));
create table if not exists price_status(source text primary key,attempt integer,success integer,
count integer,error text);
create table if not exists price_lock(id integer primary key,until_at integer);
"""


def fetch(url):
    # 本地统计每次启动都读取价目表，仅在线更新时才需要 HTTP 和线程池。
    import urllib.request

    req = urllib.request.Request(
        url, headers={"User-Agent": "Agent-Usage/1.1", "Accept": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        if not response.url.startswith("https://"):
            raise ValueError("未使用 HTTPS")
        blob = response.read(32_000_001)
        if len(blob) > 32_000_000:
            raise ValueError("价目表超出大小限制")
        return json.loads(blob)


def amount(value, factor):
    if value is None:
        return None
    result = float(Decimal(str(value)) * factor)
    if not math.isfinite(result) or not 0 <= result <= 1_000_000:
        raise ValueError("异常价格")
    return result


def parse(source, doc):
    """完整行才替换基础价，缺失的缓存价格保留未知，真实零价仍为 0。"""
    result = {}

    def put(name, raw, keys, factor, extra=None):
        if (
            not isinstance(name, str)
            or not SAFE_ID.fullmatch(name)
            or not isinstance(raw, dict)
        ):
            return
        try:
            base = [amount(raw.get(k), factor) for k in keys]
            if base[0] is None or base[3] is None:
                return
            tiers = {}
            for size, rates in (extra or {}).items():
                if (
                    rates
                    and rates.get(keys[0]) is not None
                    and rates.get(keys[3]) is not None
                ):
                    tiers[str(size)] = [
                        amount(rates.get(k, raw.get(k)), factor) for k in keys
                    ]
            result[name.lower()] = [base, tiers]
        except (ValueError, ArithmeticError, TypeError):
            return

    if source == "LiteLLM":
        for model, row in doc.items():
            if not isinstance(row, dict) or row.get("mode") not in (
                "chat",
                "completion",
                "responses",
            ):
                continue
            high = {}
            for size in THRESHOLDS:
                suffix = f"_above_{size//1000}k_tokens"
                if KEYS[0] + suffix in row:
                    high[size] = {k: row[k + suffix] for k in KEYS if k + suffix in row}
            put(model, row, KEYS, 1_000_000, high)
    elif source == "models.dev":
        names = {"google": "gemini", "anthropic": "anthropic", "openai": "openai"}
        for vendor, group in doc.items():
            for mid, model in group.get("models", {}).items():
                raw = model.get("cost") or {}
                key = names.get(vendor, vendor) + "/" + mid
                put(
                    key,
                    raw,
                    ("input", "cache_read", "cache_write", "output"),
                    1,
                    {200000: raw.get("context_over_200k")},
                )
    elif source == "OpenRouter":
        for model in doc["data"]:
            if model.get("id"):
                put(
                    "openrouter/" + model["id"],
                    model.get("pricing"),
                    ("prompt", "input_cache_read", "input_cache_write", "completion"),
                    1_000_000,
                )
    return result


def status(db):
    rows = {r["source"]: dict(r) for r in db.execute("select * from price_status")}
    return [
        {
            **dict(source=k, attempt=0, success=0, count=0, error=""),
            **rows.get(k, {}),
            "url": v,
        }
        for k, v in SOURCES.items()
    ]


def update(db, force=False, download=fetch, now=None):
    """按本地自然日更新。应用、定时任务并发时只允许一个下载者，失败时每小时可重试。"""
    from concurrent.futures import ThreadPoolExecutor

    now = int(now or time.time())
    today = str(dt.date.fromtimestamp(now))
    with db:
        if not db.execute(
            """insert into price_lock values(1,?) on conflict(id)
                 do update set until_at=excluded.until_at where until_at<?""",
            (now + 600, now),
        ).rowcount:
            return status(db)
    try:
        tasks = []
        for item in status(db):
            fresh = (
                item["success"] and str(dt.date.fromtimestamp(item["success"])) == today
            )
            if force or (not fresh and now - item["attempt"] >= 3600):
                tasks.append(item)
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(download, item["url"]) for item in tasks]
            for task, future in zip(tasks, futures):
                src = task["source"]
                try:
                    data = parse(src, future.result())
                    # 拒绝错误页、异常空表和显著截断的源，单个网站故障不影响其他价格。
                    if len(data) < max(20, task["count"] // 2):
                        raise ValueError("目录不完整")
                    encoded = zlib.compress(
                        json.dumps(
                            data, sort_keys=True, separators=(",", ":")
                        ).encode(),
                        6,
                    )
                    with db:
                        prev = db.execute(
                            "select items from price_versions where source=? order by day desc limit 1",
                            (src,),
                        ).fetchone()
                        if not prev or prev[0] != encoded:
                            db.execute(
                                "insert or replace into price_versions values(?,?,?)",
                                (src, today, encoded),
                            )
                        db.execute(
                            "insert or replace into price_status values(?,?,?,?,?)",
                            (src, now, now, len(data), ""),
                        )
                except Exception as e:
                    with db:
                        db.execute(
                            "insert or replace into price_status values(?,?,?,?,?)",
                            (
                                src,
                                now,
                                task["success"],
                                task["count"],
                                "更新失败，保留上次可用价格 · " + type(e).__name__,
                            ),
                        )
    finally:
        with db:
            db.execute("delete from price_lock where id=1 and until_at=?", (now + 600,))
    return status(db)


@lru_cache(maxsize=10)
def unpack(blob):
    return json.loads(zlib.decompress(blob))


# 同一个模型在不同国内网关的价格可能不同，优先精确平台。只有明确的模型系列才能兜底。
CN_VENDORS = {
    "腾讯": ("tencent", "tencent-tokenhub"),
    "腾讯云": ("tencent-tokenhub", "tencent"),
    "混元": ("tencent", "tencent-tokenhub"),
    "tokenhub": ("tencent-tokenhub",),
    "百炼": ("alibaba-cn", "dashscope"),
    "阿里云": ("alibaba-cn", "dashscope"),
    "通义千问": ("alibaba-cn", "dashscope"),
    "dashscope": ("alibaba-cn",),
    "智谱": ("zhipuai", "bigmodel"),
    "zhipu": ("zhipuai", "bigmodel"),
    "月之暗面": ("moonshotai-cn", "moonshot"),
    "kimi": ("moonshotai-cn", "moonshot"),
    "火山引擎": ("volcengine",),
    "豆包": ("volcengine",),
    "火山方舟": ("volcengine",),
    "深度求索": ("deepseek",),
    "deepseek-account": ("deepseek",),
    "硅基流动": ("siliconflow-cn",),
    "阶跃星辰": ("stepfun",),
    "小米": ("xiaomi",),
    "百度": ("baidu", "qianfan"),
    "千帆": ("qianfan",),
    "稀宇科技": ("minimax-cn",),
}
CN_SERIES = {
    "qwen": ("alibaba-cn", "dashscope"),
    "glm-": ("zhipuai", "bigmodel"),
    "kimi-": ("moonshotai-cn", "moonshot"),
    "moonshot-": ("moonshotai-cn", "moonshot"),
    "hunyuan-": ("tencent", "tencent-tokenhub"),
    "hy3": ("tencent",),
    "hy4": ("tencent", "tencent-tokenhub"),
    "doubao-": ("volcengine",),
    "mimo-": ("xiaomi",),
    "deepseek-": ("deepseek",),
    "minimax-": ("minimax-cn", "minimax"),
    "step-": ("stepfun", "stepfun-ai"),
    "ernie-": ("baidu", "qianfan"),
}
SEARCH_CN = {
    **{k: v[0] + "/" for k, v in CN_VENDORS.items() if not k.isascii()},
    "千问": "qwen",
    "通义": "qwen",
    "通义千问": "qwen",
    "智谱": "glm-",
    "豆包": "doubao-",
    "混元": "tencent/hy",
    "月之暗面": "kimi-",
    "深度求索": "deepseek",
    "小米": "mimo-",
    "文心": "ernie-",
    "阶跃": "step-",
}


def choices(model, provider):
    """优先匹配供应商和模型组合。仅为已知系列移除快照日期和推理档位后缀。"""
    name = model.lower().removeprefix("models/")
    vendor = provider.lower().strip()
    aliases = [name]
    # WorkBuddy 免费档保留原始积分。只有腾讯混元确切同名的基础型号可用作等价 API 报价。
    if vendor in ("腾讯", "workbuddy", "tencent") and re.fullmatch(
        r"hy\d+(?:\.\d+)?(?:-(?:flash|preview|pro))?-free", name
    ):
        aliases.append(name.removesuffix("-free"))
    if "gemini-" in name:
        aliases.append(re.sub(r"-(?:low|medium|high|max|minimal|thinking)$", "", name))
    aliases.append(re.sub(r"-\d{4}-\d{2}-\d{2}$", "", name))
    for m in dict.fromkeys(aliases):
        if vendor == "openrouter":
            yield "openrouter/" + m
            if "/" not in m:
                prefix = (
                    "google"
                    if m.startswith("gemini")
                    else "anthropic" if m.startswith("claude") else "openai"
                )
                yield f"openrouter/{prefix}/{m}"
        if m.startswith("gemini-") and vendor not in (
            "vertex",
            "vertex_ai",
            "vertex ai",
        ):
            yield "gemini/" + m
        if m.startswith("google/gemini-"):
            yield "gemini/" + m[7:]
        if vendor == "openai" and m.startswith(("gpt-", "o1-", "o3-", "o4-")):
            yield m
        if vendor:
            yield vendor + "/" + m
        for code in CN_VENDORS.get(vendor, ()):
            yield code + "/" + m
        yield m
        for prefix, codes in CN_SERIES.items():
            if m.startswith(prefix):
                for code in codes:
                    yield code + "/" + m
                break
        if m.startswith(("gpt-", "o1-", "o3-", "o4-")):
            yield "openai/" + m
        if m.startswith("claude"):
            yield "anthropic/" + m
        if "/" in m:
            yield "openrouter/" + m
        elif re.fullmatch(r"hy\d+(?:\.\d+)?(?:-(?:flash|preview|pro))?", m):
            # 原厂目录缺少新型号时使用公开路由的同型号报价，禁止跨版本或用 TEE 版代替。
            yield "openrouter/tencent/" + m


class Book:
    """有历史版本时按日匹配。首次联网更新之前，旧账本内已定价模型保留原始口径。"""

    def __init__(self, db):
        self.db = db
        self.builtin = catalog()
        self.fallback = {m["model"]: m for m in CATALOG["catalog"]}
        self.overrides = preferences(db)["prices"]
        self.days = {k: [] for k in SOURCES}
        for source, day in db.execute(
            "select source,day from price_versions order by day"
        ):
            self.days[source].append(day)
        self.start = min((days[0] for days in self.days.values() if days), default="")
        self.cache = {}
        self.resolved = {}
        self.matched = {}

    def version(self, source, day):
        days = self.days[source]
        if not days:
            return "", {}
        date = days[max(0, bisect_right(days, day) - 1)] if day else days[-1]
        key = source, date
        if key not in self.cache:
            blob = self.db.execute(
                "select items from price_versions where source=? and day=?", key
            ).fetchone()[0]
            if len(self.cache) > 12:
                self.cache.clear()
            self.cache[key] = unpack(blob)
        return date, self.cache[key]

    def resolve(self, model, provider="", day="", high=0):
        key = (model, provider, day, high)
        if key not in self.resolved:
            self.resolved[key] = self.lookup(*key)
        return self.resolved[key]

    def lookup(self, model, provider, day, high):
        for name in (
            provider + "/" + model,
            model,
            re.sub(r"-\d{4}-\d{2}-\d{2}$", "", model),
            *choices(model, provider),
        ):
            if name in self.overrides:
                self.matched[model, provider, day, high] = name
                return self.overrides[name], "手动", "", False
        if day and day < self.start:
            for name in choices(model, provider):
                if name in self.builtin and "as_of" not in self.fallback[name]:
                    return self.builtin[name], "内置", CATALOG["as_of"], False
        for n in choices(model, provider):
            sources = (
                ("OpenRouter", "LiteLLM", "models.dev")
                if n.startswith("openrouter/")
                else SOURCES
            )
            for src in sources:
                date, items = self.version(src, day)
                if n in items:
                    self.matched[model, provider, day, high] = n
                    base, tiers = items[n]
                    threshold = next(
                        (k for k in THRESHOLDS if high >= k and str(k) in tiers), 0
                    )
                    row = list(tiers[str(threshold)] if threshold else base)
                    default = self.builtin.get(n)
                    if default:
                        row = [
                            v if v is not None else default[i]
                            for i, v in enumerate(row)
                        ]
                    return row, src, date, threshold
        for n in choices(model, provider):
            if n in self.builtin:
                ref = self.fallback[n]
                tier = ref.get("above_200k_usd_per_million") if high >= 200000 else None
                return (
                    tier or self.builtin[n],
                    "内置",
                    ref.get("as_of", CATALOG["as_of"]),
                    200000 if tier else 0,
                )
        return None, "未定价", "", False

    def search(self, q):
        term = q.get("q", "").strip().lower()
        term = SEARCH_CN.get(term, term)
        if re.fullmatch(r"hy\d+(?:\.\d+)?(?:-(?:flash|preview|pro))?-free", term):
            term = term.removesuffix("-free")
        matches = {}
        for src in ("OpenRouter", "LiteLLM", "models.dev"):
            date, items = self.version(src, "")
            for k, (row, tiers) in items.items():
                if term in k and k not in matches:
                    matches[k] = dict(
                        model=k, price=row, tiers=tiers, source=src, day=date
                    )
        for k, v in self.builtin.items():
            if term in k.lower() and k not in matches:
                ref = self.fallback[k]
                tiers = (
                    {"200000": ref["above_200k_usd_per_million"]}
                    if "above_200k_usd_per_million" in ref
                    else {}
                )
                matches[k] = dict(
                    model=k,
                    price=v,
                    source="内置",
                    tiers=tiers,
                    day=ref.get("as_of", CATALOG["as_of"]),
                )
        for k, v in self.overrides.items():
            if term in k.lower():
                matches[k] = dict(model=k, price=v, source="手动")
        # 中文搜索优先展示国内官方目录。子串匹配的路由报价仍可翻页查看。
        priority = tuple(code + "/" for group in CN_SERIES.values() for code in group)
        keys = sorted(
            matches,
            key=lambda k: (
                not k.startswith(term or "gemini/gemini-"),
                bool(term) and not k.startswith(priority),
                k,
            ),
        )
        offset = max(0, int(q.get("offset", 0)))
        return {
            "total": len(keys),
            "items": [matches[k] for k in keys[offset : offset + 50]],
            "offset": offset,
        }
