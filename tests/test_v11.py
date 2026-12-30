"""v1.1 的边界测试使用隔离账本，Google 和报价站点均使用可复核的合成载荷。"""

import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from plugins.agent_usage_sdk import event
from usage import adapters, google_usage as google, mcp, prices, quotas
from usage.report import details, report
from usage.scan import scan
from usage.store import database, insert, save_settings, view

NOW = int(time.time())
MODEL = "gemini-2.5-pro"


class Usage11(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        env = patch.dict(
            os.environ,
            AGENT_USAGE_HOME=t.name,
            AGENT_USAGE_GEMINI_ACCESS_TOKEN="",
            AGENT_USAGE_OFFLINE="1",
        )
        env.start()
        self.addCleanup(env.stop)
        self.db = database()
        self.addCleanup(self.db.close)
        self.sources = {
            k: False
            for k in [*adapters.defaults(), "codex", "claude", "gemini", "openclaw"]
        }
        self.configure()
        view(self.db)

    def configure(self, **sources):
        self.sources.update({k: str(v) for k, v in sources.items()})
        (self.root / "config.json").write_text(
            json.dumps({"sources": self.sources}), encoding="utf-8"
        )

    def test_gemini_jsonl_and_old_json(self):
        path = self.root / "project" / "chats"
        path.mkdir(parents=True)
        self.configure(gemini=self.root)
        msg = dict(
            id="m",
            timestamp=NOW,
            type="gemini",
            model=MODEL,
            tokens=dict(input=100, cached=50, output=12, thoughts=2, tool=1, total=115),
        )
        line = path / "session-001.jsonl"
        line.write_text(
            "\n".join(
                map(
                    json.dumps,
                    [
                        {"$set": {"sessionId": "S", "projectHash": "P"}},
                        {**msg, "tokens": None},
                        msg,
                        msg,
                        {"$patch": {"m": {"toolCalls": []}}},
                    ],
                )
            )
            + "\n",
            encoding="utf-8",
        )
        (path / "session-000.json").write_text(
            json.dumps(
                dict(
                    sessionId="old",
                    messages=[{**msg, "id": "old", "model": "gemini-2.5-flash"}],
                )
            ),
            encoding="utf-8",
        )
        self.assertEqual(scan(self.db)[0]["added"], 2)
        self.assertEqual(scan(self.db)[0]["changed"], 0)
        # 会话命令汇总与原始日志重叠时取一种，不能重复计价。
        adapters.ingest(
            self.db,
            dict(
                session_id="S",
                timestamp=NOW,
                stats={
                    "models": {
                        MODEL: {
                            "tokens": {
                                "prompt": 101,
                                "cached": 50,
                                "candidates": 12,
                                "thoughts": 2,
                                "total": 115,
                            }
                        }
                    }
                },
            ),
        )
        summary = report(self.db, {})["summary"]
        self.assertEqual(
            (
                summary["tokens"],
                summary["requests"],
                summary["reason"],
                summary["cache"],
            ),
            (230, 2, 4, 100),
        )
        self.assertEqual(report(self.db, {"project": "P"})["summary"]["inp"], 101)

    def test_gemini_api_sdk(self):
        u = dict(
            prompt_token_count=90,
            cached_content_token_count=21,
            tool_use_prompt_token_count=10,
            candidates_token_count=3,
            thoughts_token_count=4,
            total_token_count=107,
        )
        body = dict(
            response_id="A",
            model_version=MODEL,
            usage_metadata=u,
            create_time=NOW,
            text="SECRET",
        )
        self.assertEqual(adapters.ingest(self.db, body)["inserted"], 1)
        row = event(body, agent="Agent", provider="Google", timestamp=NOW)
        self.assertNotIn("SECRET", str(row))
        insert(self.db, [row])
        total = report(self.db, {})["summary"]
        self.assertEqual(
            (total["tokens"], total["reason"], total["unknown"]), (214, 8, 0)
        )
        self.assertAlmostEqual(
            total["usd"], 2 * (79 * 1.25 + 21 * 0.125 + 7 * 10) / 1e6, places=8
        )
        with self.assertRaises(ValueError):
            adapters.ingest(
                self.db, {**body, "usage_metadata": {**u, "total_token_count": 106}}
            )

    def test_ag_result_status_and_estimate(self):
        sample = dict(
            conversation_id="Q",
            model={"id": MODEL},
            workspace={"project_dir": "work"},
            context_window={"total_input_tokens": 80, "total_output_tokens": 20},
            quota={"gemini-5h": {"remaining_fraction": 0.2, "reset_in_seconds": 30}},
            cost={"total_usd": 0.18, "subagent_usd": 0.03},
        )
        google.statusline(self.db, sample, NOW)
        google.statusline(self.db, sample, NOW + 1)
        sample["context_window"]["total_input_tokens"] = 100
        google.statusline(self.db, sample, NOW + 2)
        self.assertEqual(report(self.db, {})["summary"]["tokens"], 120)
        result = {
            "event": "result",
            "result": dict(
                conversation_id="Q",
                duration_seconds=2.8,
                usage=dict(
                    input_tokens=100,
                    output_tokens=20,
                    thinking_tokens=8,
                    cache_read_tokens=66,
                    total_tokens=120,
                ),
            ),
        }
        body = [
            {"event": "init", "conversation_id": "Q"},
            {"event": "step_update", "usage": {"input_tokens": 100}},
            result,
        ]
        meta = {"model": MODEL, "timestamp": NOW}
        self.assertEqual(adapters.ingest(self.db, body, meta)["inserted"], 1)
        self.assertEqual(adapters.ingest(self.db, body, meta)["duplicates"], 1)
        row = details(self.db, {})["items"][0]
        self.assertEqual(
            (row["quality"], row["cache"], row["latency"], row["reason"]),
            ("agy-result", 66, 2800, 8),
        )
        self.assertEqual(row["session_estimate"]["usd"], 0.18)
        self.assertAlmostEqual(
            report(self.db, {})["summary"]["usd"],
            (34 * 1.25 + 66 * 0.125 + 20 * 10) / 1e6,
            places=8,
        )
        self.assertEqual(quotas.balances(self.db)["items"][0]["reset"], NOW + 32)

    def test_shared_model_quota_and_expiry(self):
        groups = [
            {
                "name": "Gemini Models",
                "buckets": [
                    {
                        "id": "gemini-5h",
                        "window": "5h",
                        "remaining_fraction": 0.73,
                        "reset_time": NOW - 10,
                    },
                    {
                        "id": "gemini-weekly",
                        "window": "weekly",
                        "remaining_fraction": 0,
                        "reset_time": "1970-01-01T00:00:00Z",
                    },
                ],
            },
            {
                "name": "External",
                "buckets": [
                    {"id": "3p-weekly", "disabled": True, "remaining_fraction": -1}
                ],
            },
        ]
        body = {"command": {"name": "usage", "data": {"groups": groups}}}
        self.assertEqual(adapters.ingest(self.db, body)["snapshots"], 3)
        adapters.ingest(
            self.db,
            {
                "buckets": [
                    {
                        "modelId": MODEL,
                        "remainingAmount": "0",
                        "remainingFraction": 0,
                        "tokenType": "REQUESTS",
                        "resetTime": "2030-01-01T01:10:00+08:00",
                    }
                ]
            },
        )
        found = mcp.call(
            self.db, "agent_usage_quota", {"model": MODEL, "provider": "Antigravity"}
        )[0]["items"]
        self.assertEqual(len(found), 2)
        self.assertTrue(all(r["shared"] for r in found))
        r = next(x for x in found if x["window"] == "5 小时")
        self.assertEqual(
            (r["remaining"], r["expired"], r["seconds_left"]), (73, True, 0)
        )
        self.assertNotIn("reset", next(x for x in found if x["window"] == "7 天"))
        snap = mcp.call(
            self.db, "agent_usage_quota", {"model": MODEL, "provider": "Gemini CLI"}
        )[0]["items"][0]
        self.assertEqual(
            (snap["amount"], snap["remaining"], snap["reset"]),
            (
                0,
                0,
                int(dt.datetime.fromisoformat("2029-12-31T17:10:00+00:00").timestamp()),
            ),
        )
        self.assertTrue(
            mcp.call(self.db, "agent_usage_quota", {"model": "claude-test"})[0][
                "items"
            ][0]["disabled"]
        )
        with patch.object(google, "agy_path", return_value="agy"), patch.object(
            google, "agy_quota", side_effect=PermissionError("PRIVATE")
        ):
            errors = google.refresh(self.db)
            self.assertNotIn("PRIVATE", str(errors))
            self.assertEqual(
                quotas.balances(self.db)["providers"][0]["state"], "待登录"
            )
        self.assertEqual(len(quotas.balances(self.db)["items"]), 4)
        with self.assertRaises(ValueError):
            list(
                google.quota_rows(
                    {"buckets": [{"modelId": "M", "remainingFraction": 120}]}
                )
            )

    def test_native_otel_and_parent_exclusion(self):
        span = dict(
            spanId="s",
            traceId="t",
            startTimeUnixNano=str(NOW * 10**9),
            endTimeUnixNano=str(NOW * 10**9 + 13000000),
            attributes=[
                {"key": "gen_ai.request.model", "value": {"stringValue": MODEL}},
                {"key": "gen_ai.usage.input_tokens", "value": {"intValue": "30"}},
                {"key": "gen_ai.usage.output_tokens", "value": {"intValue": "4"}},
            ],
        )
        parent = {
            **span,
            "spanId": "outer",
            "attributes": [
                *span["attributes"],
                {
                    "key": "gen_ai.operation.name",
                    "value": {"stringValue": "invoke_agent"},
                },
            ],
        }
        body = {"resourceSpans": [{"scopeSpans": [{"spans": [span, parent]}]}]}
        self.assertEqual(adapters.ingest(self.db, body)["inserted"], 1)
        self.assertEqual(details(self.db, {})["items"][0]["latency"], 13)

    def test_other_agent_files(self):
        self.configure(
            pi=self.root / "pi",
            opencode=self.root / "opencode",
            inbox=self.root / "inbox",
            cline=self.root / "cline",
        )
        for kind in ("pi", "opencode", "inbox", "cline"):
            (self.root / kind).mkdir()
        with sqlite3.connect(self.root / "opencode/opencode.db") as db:
            db.executescript(
                "create table message(id,session_id,time_created,data); create table session(id,directory);"
            )
            db.execute(
                "insert into message values(?,?,?,?)",
                (
                    "1",
                    "s",
                    NOW * 1000,
                    json.dumps(
                        dict(
                            role="assistant",
                            tokens={
                                "input": 7,
                                "output": 3,
                                "cache": {"read": 2},
                                "reasoning": 1,
                            },
                            modelID=MODEL,
                        )
                    ),
                ),
            )
        db.close()
        (self.root / "pi/test.jsonl").write_text(
            json.dumps(
                dict(
                    type="message",
                    timestamp=NOW,
                    id="p",
                    message={
                        "role": "assistant",
                        "usage": {"input": 4, "cacheRead": 2, "output": 4},
                    },
                )
            ),
            encoding="utf-8",
        )
        (self.root / "cline/task").mkdir()
        (self.root / "cline/task/ui_messages.json").write_text(
            json.dumps(
                [
                    {
                        "say": "api_req_started",
                        "ts": NOW * 1000,
                        "text": json.dumps(dict(tokensIn=3, tokensOut=4, cost=0.02)),
                    }
                ]
            ),
            encoding="utf-8",
        )
        (self.root / "inbox/cursor.csv").write_text(
            "Date,Model,Input (w/o Cache Write),Input (w/ Cache Write),Cache Read,Output Tokens,Cost\n"
            + dt.datetime.now().isoformat()
            + ",A,2,3,1,4,$0.04\n",
            encoding="utf-8",
        )
        self.assertEqual(sum(r["added"] for r in scan(self.db)), 4)
        self.assertEqual(sum(r["added"] for r in scan(self.db)), 0)
        total = report(self.db, {})["summary"]
        self.assertEqual((total["tokens"], total["reported"]), (40, 60000000))

    def test_daily_snapshot_recovery_and_price_tiers(self):
        base = int(dt.datetime.now().replace(hour=12, minute=0).timestamp()) - 86400
        calls = []

        def fetch(url):
            calls.append(url)
            if url == prices.SOURCES["LiteLLM"]:
                return {
                    "gemini/"
                    + (MODEL if i == 0 else "t" + str(i)): dict(
                        mode="chat",
                        input_cost_per_token=0.000001 if len(calls) <= 3 else 0.000003,
                        output_cost_per_token=0.000004,
                        input_cost_per_token_above_200k_tokens=0.000002,
                        output_cost_per_token_above_200k_tokens=0.000005,
                    )
                    for i in range(25)
                }
            raise OSError("private error")

        prices.update(self.db, download=fetch, now=base)
        prices.update(self.db, download=fetch, now=base + 60)
        self.assertEqual(len(calls), 3)
        prices.update(self.db, download=fetch, now=base + 86400)
        days = [str(dt.date.fromtimestamp(base + t)) for t in (0, 86400)]
        book = prices.Book(self.db)
        self.assertEqual([book.resolve(MODEL, "Google", d)[0][0] for d in days], [1, 3])
        old = prices.update(self.db, True, lambda u: {}, now=base + 86402)[0]
        self.assertTrue(old["error"])
        self.assertEqual(old["success"], base + 86400)
        self.assertEqual(
            prices.Book(self.db).search({"q": "gemini/" + MODEL})["total"], 1
        )
        for i in (200000, 200001):
            insert(
                self.db,
                [
                    dict(
                        id=str(i),
                        agent="Gemini CLI",
                        provider="Google",
                        model=MODEL,
                        timestamp=base,
                        input_tokens=i,
                    )
                ],
            )
        self.assertAlmostEqual(report(self.db, {})["summary"]["usd"], 0.600002)
        self.assertEqual(
            sorted(r["price_tier"] for r in details(self.db, {})["items"]), [0, 200000]
        )
        save_settings(self.db, {"prices": {"gemini/" + MODEL: [4, 0, 0, 10]}})
        self.assertAlmostEqual(report(self.db, {})["summary"]["usd"], 1.600004)

    def test_openrouter_precedence_zero_and_currency_conversion(self):
        row = prices.parse(
            "OpenRouter",
            {
                "data": [
                    {
                        "id": "google/test",
                        "pricing": {
                            "prompt": "0.0000002",
                            "completion": "0",
                            "input_cache_read": "0.0000001",
                        },
                    }
                ]
            },
        )
        self.assertEqual(row["openrouter/google/test"][0], [0.2, 0.1, None, 0])
        row = prices.parse(
            "models.dev",
            {
                "google": {
                    "models": {
                        "x": {
                            "cost": {
                                "input": 2,
                                "output": 4,
                                "context_over_200k": {"input": 3, "output": 9},
                            }
                        }
                    }
                }
            },
        )
        self.assertEqual(row["gemini/x"][1]["200000"][3], 9)
        self.assertEqual(prices.input_band(272000), 256000)
        self.assertEqual(prices.input_band(272001), 272000)
