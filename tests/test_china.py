"""国内客户端和平台合成验收。临时账本不使用个人密钥，不调用模型。"""

import json
import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import zstandard
from usage import adapters, cn_quota, quotas, mcp
from usage.scan import scan
from usage.store import database, view, insert
from usage.report import report, details
from usage.prices import choices
from plugins.agent_usage_sdk import event

AT = 1798614097
RANGE = {"from": "2026-12-28", "to": "2027-01-01"}


class ChinaUsage(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name)
        env = patch.dict(os.environ, AGENT_USAGE_HOME=temp.name)
        env.start()
        self.addCleanup(env.stop)
        self.db = database()
        self.addCleanup(self.db.close)
        self.sources = {
            k: False
            for k in [*adapters.defaults(), "codex", "gemini", "claude", "openclaw"]
        }
        self.configure()
        view(self.db)

    def configure(self, **sources):
        self.sources.update({k: str(v) for k, v in sources.items()})
        (self.p / "config.json").write_text(
            json.dumps({"sources": self.sources}), encoding="utf8"
        )

    def write(self, name, rows):
        p = self.p / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("wb") as f:
            for row in rows:
                raw = json.dumps(row).encode() + b"\n"
                f.write(
                    zstandard.ZstdCompressor().compress(raw)
                    if p.suffix == ".zstd"
                    else raw
                )
        return p

    def test_harness_seeded_history_and_compressed_frames(self):
        self.configure(dsh=self.p / "dsh")
        d = {
            "type": "assistant/message",
            "time": AT * 1000,
            "data": {
                "message": {
                    "id": "old",
                    "source": {
                        "provider": "deepseek-account",
                        "model": "deepseek-flash",
                    },
                },
                "usage": {
                    "inputTokens": 5,
                    "outputTokens": 3,
                    "cacheWriteTokens": 2,
                    "cacheReadTokens": 10,
                    "totalTokens": 20,
                },
            },
        }
        new = {
            **d,
            "time": (AT + 2) * 1000,
            "data": {
                **d["data"],
                "message": {
                    "id": "new",
                    "source": {"model": "other", "provider": "OpenAI"},
                },
            },
        }
        self.write(
            "dsh/main/session.v4.jsonl.zstd",
            [{"type": "session", "id": "primary", "createdAt": (AT - 1) * 1000}, d],
        )
        self.write(
            "dsh/sub/session.v4.jsonl.zstd",
            [
                {
                    "type": "session",
                    "id": "child",
                    "parentSession": "primary",
                    "isSeeded": True,
                    "createdAt": (AT + 1) * 1000,
                },
                d,
                {"type": "assistant/attempt", "data": d["data"]},
                new,
            ],
        )
        self.assertEqual(scan(self.db)[0]["added"], 2)
        self.assertEqual(scan(self.db)[0]["added"], 0)
        total = report(self.db, RANGE)["summary"]
        self.assertEqual(
            (total["tokens"], total["cache"], total["writing"], total["sessions"]),
            (40, 20, 4, 2),
        )
        self.assertEqual(
            report(self.db, {**RANGE, "role": "subagent"})["summary"]["tokens"], 20
        )

    def test_workbuddy_points_and_latest_quota(self):
        self.configure(workbuddy=self.p / "projects")

        def data(ident, t, credits, pct):
            return dict(
                type="function_call",
                timestamp=t,
                sessionId="demo",
                message={
                    "usage": {
                        "input_tokens": 25,
                        "cache_read_input_tokens": 15,
                        "output_tokens": 6,
                    }
                },
                providerData={
                    "messageId": ident,
                    "model": "hy4",
                    "rawUsage": {
                        "credit": credits,
                        "prompt_tokens": 25,
                        "completion_tokens": 6,
                        "prompt_tokens_details": {"cached_tokens": 15},
                        "completion_tokens_details": {"reasoning_tokens": 3},
                        "total_tokens": 31,
                        "quota": {
                            "model": "hy4",
                            "percent": pct,
                            "reset_at": str(AT + 86400),
                            "shared_models": ["hy3"],
                        },
                    },
                },
            )

        row = data("2", AT + 10, 0.35, 74)
        self.write("projects/p/main.jsonl", [row, row, data("1", AT, 0, 22)])
        self.assertEqual(scan(self.db)[0]["added"], 2)
        result = report(self.db, RANGE)["summary"]
        self.assertEqual(
            (
                result["tokens"],
                result["credits"],
                result["credit_records"],
                result["reported"],
                result["reason"],
            ),
            (62, 0.35, 2, 0, 6),
        )
        self.assertEqual(details(self.db, RANGE)["items"][0]["credits"], 0.35)
        self.assertEqual(
            mcp.call(self.db, "agent_usage_summary", RANGE)[0]["summary"][
                "workbuddy_credits"
            ],
            0.35,
        )
        item = mcp.call(self.db, "agent_usage_quota", {"model": "hy3"})[0]["items"][0]
        self.assertEqual(
            (item["remaining"], item["reset"], item["shared"]), (26, AT + 86400, True)
        )

    def test_qwen_kimi_and_codebuddy(self):
        self.configure(
            qwen=self.p / "qwen",
            kimi=self.p / "kimi",
            kimi_code=self.p / "kimicode",
            codebuddy=self.p / "cb",
        )
        self.write(
            "qwen/a/chats/x.jsonl",
            [
                dict(
                    type="assistant",
                    uuid="q",
                    sessionId="a",
                    model="qwen3.5-plus",
                    timestamp=AT,
                    usageMetadata={
                        "promptTokenCount": 20,
                        "candidatesTokenCount": 6,
                        "thoughtsTokenCount": 2,
                        "cachedContentTokenCount": 7,
                    },
                )
            ],
        )
        self.write(
            "kimi/p/session/wire.jsonl",
            [
                {
                    "timestamp": AT,
                    "message": {
                        "type": "StatusUpdate",
                        "payload": {
                            "token_usage": {
                                "input_other": 5,
                                "input_cache_read": 2,
                                "output": 3,
                            }
                        },
                    },
                }
            ],
        )
        row = {
            "type": "usage.record",
            "model": "kimi-k2.5",
            "usageScope": "turn",
            "time": AT * 1000,
            "usage": {"inputOther": 2, "inputCacheCreation": 1, "output": 2},
        }
        self.write(
            "kimicode/p/session/agents/agent/wire.jsonl",
            [row, {**row, "usageScope": "session"}],
        )
        self.write(
            "cb/p/session.jsonl",
            [
                {
                    "type": "assistant",
                    "uuid": "cb",
                    "timestamp": AT,
                    "message": {
                        "model": "hy4",
                        "role": "assistant",
                        "usage": {"input_tokens": 2, "output_tokens": 1},
                    },
                }
            ],
        )
        self.assertEqual(sum(r["added"] for r in scan(self.db)), 4)
        self.assertEqual(report(self.db, RANGE)["summary"]["tokens"], 46)

    def test_deepseek_cache_fields_and_aliases(self):
        u = {
            "prompt_tokens": 100,
            "completion_tokens": 18,
            "prompt_cache_hit_tokens": 80,
            "prompt_cache_miss_tokens": 20,
            "completion_tokens_details": {"reasoning_tokens": 6},
        }
        insert(
            self.db,
            [
                event(
                    {"model": "deepseek-flash", "usage": u},
                    agent="API",
                    provider="DeepSeek",
                    timestamp=AT,
                )
            ],
        )
        x = report(self.db, RANGE)["summary"]
        self.assertEqual((x["tokens"], x["cache"], x["reason"]), (118, 80, 6))
        self.assertIn("alibaba-cn/qwen3.5-plus", list(choices("qwen3.5-plus", "百炼")))
        self.assertIn("tencent/hy4", list(choices("hy4", "腾讯")))

    def test_kimi_quota_and_moonshot_debt(self):
        data = {
            "usage": {
                "limit": "100",
                "remaining": "17",
                "resetTime": "2030-01-01T08:00:00+08:00",
            },
            "limits": [
                {
                    "window": {"duration": 300, "timeUnit": "TIME_UNIT_MINUTE"},
                    "detail": {"limit": 100, "remaining": 0},
                }
            ],
            "usages": {
                "limit5h": {"usedRatio": 0},
                "limitMonthTotal": {"used_ratio": 0.81},
            },
        }
        rows = list(cn_quota.parse("kimi_code", data))
        self.assertEqual([r["remaining"] for r in rows], [17, 0, 19])
        self.assertEqual(rows[0]["reset"], 1893456000)
        q = quotas.query(
            "moonshot",
            "Kimi",
            "sample",
            fetch=lambda *_: {
                "data": {
                    "available_balance": "-0.3",
                    "cash_balance": "-0.5",
                    "voucher_balance": ".2",
                }
            },
        )[0]
        self.assertEqual((q["unit"], float(q["remaining"])), ("CNY", -0.3))

    def test_glm_independent_windows_and_minimax(self):
        headers = []

        def remote(url, h):
            headers.append(h)
            return {
                "data": {
                    "limits": [
                        {
                            "type": "TOKENS_LIMIT",
                            "unit": 3,
                            "number": 5,
                            "percentage": 10,
                            "nextResetTime": AT * 1000,
                        },
                        {
                            "type": "TOKENS_LIMIT",
                            "unit": 6,
                            "number": 1,
                            "percentage": 20,
                        },
                        {
                            "type": "TIME_LIMIT",
                            "unit": 5,
                            "usage": 100,
                            "percentage": 22,
                            "currentValue": 22,
                        },
                    ]
                }
            }

        rows = quotas.query("glm", "GLM", "demo", fetch=remote)
        self.assertEqual(headers, [{"Authorization": "demo"}])
        self.assertEqual(
            (
                len({r["name"] for r in rows}),
                rows[0]["remaining"],
                rows[0]["reset"],
                rows[2]["amount"],
            ),
            (3, 90, AT, 78),
        )
        rows = list(
            cn_quota.parse(
                "minimax",
                {
                    "model_remains": [
                        {
                            "model_name": "M",
                            "current_interval_total_count": 100,
                            "current_interval_usage_count": 11,
                            "end_time": AT * 1000,
                        }
                    ]
                },
            )
        )
        self.assertEqual(
            (rows[0]["remaining"], rows[0]["used"], rows[0]["reset"]), (11, 89, AT)
        )

    def test_mimo_and_tokenhub_snapshot(self):
        body = {
            "period": {"end_at": "2030-01-01 00:00:00"},
            "quota": {
                "total_credits": 100,
                "used_credits": 20,
                "remaining_credits": 80,
            },
        }
        adapters.ingest(self.db, {"quota_provider": "mimo", "payload": body, "at": AT})
        adapters.ingest(
            self.db,
            {
                "quota_provider": "tokenhub",
                "payload": {
                    "Response": {
                        "ProductType": "personal",
                        "TotalCredits": "50000000",
                        "TotalUsed": "8362150",
                        "PeriodEndDate": "2027-01-01T00:00:00Z",
                        "ExpireTime": "2030-01-01T00:00:00Z",
                    }
                },
                "at": AT,
            },
        )
        rows = quotas.balances(self.db)["items"]
        self.assertEqual({r["reset"] for r in rows}, {1893456000})
        self.assertEqual({r["remaining"] for r in rows}, {80, 41637850})

    def test_sensitive_single_provider_and_stale_snapshot(self):
        with patch.object(
            quotas,
            "query",
            return_value=[
                dict(name="智谱", unit="%", remaining=44, kind="window", at=AT)
            ],
        ) as q:
            self.assertFalse(quotas.refresh(self.db, "glm", "PRIVATE_TEST"))
            self.assertEqual(q.call_count, 1)
        with patch.object(quotas, "query", side_effect=ValueError("PRIVATE_TEST")):
            err = quotas.refresh(self.db, "glm", "PRIVATE_TEST")
            self.assertNotIn("PRIVATE_TEST", str(err))
            self.assertEqual(quotas.balances(self.db)["items"][0]["remaining"], 44)
        self.assertNotIn("PRIVATE_TEST", "\n".join(self.db.iterdump()))
        for provider in ("custom", "openai", "tokenhub", ""):
            with self.assertRaises(ValueError):
                quotas.refresh(self.db, provider, "PRIVATE_TEST")
