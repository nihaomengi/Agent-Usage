"""桌面采集与云账户回归，全部使用隔离目录、伪造计量样本和本地替身。"""

import json
import os
import sqlite3
import subprocess
import tempfile
import zipfile
import zlib
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from usage import adapters, cn_quota, mcp, quotas
from usage.prices import Book
from usage.report import report, details
from usage.scan import scan
from usage.store import database, view, save_settings, insert

AT = 1798614097
SPAN = {"from": "2026-12-28", "to": "2027-01-01"}


class DesktopTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.p = Path(folder.name)
        env = patch.dict(os.environ, AGENT_USAGE_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.db = database()
        self.addCleanup(self.db.close)
        self.enabled = {
            k: False
            for k in [*adapters.defaults(), "codex", "gemini", "claude", "openclaw"]
        }
        view(self.db)

    def enable(self, kind):
        path = self.p / kind
        path.mkdir(exist_ok=True)
        self.enabled[kind] = str(path)
        (self.p / "config.json").write_text(
            json.dumps({"sources": self.enabled}), "utf8"
        )
        return path

    def put(self, f, *rows):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf8")

    def totals(self, **q):
        return report(self.db, {**SPAN, **q})["summary"]

    def test_trae_rollout_shadow_event_legacy_spans_and_encrypted_file(self):
        p = self.enable("trae")
        f = p / "rollout-one.jsonl"
        u = {
            "input_tokens": 100,
            "output_tokens": 12,
            "reasoning_output_tokens": 6,
            "cached_input_tokens": 50,
            "total_tokens": 112,
        }
        row = {
            "type": "token_usage_record",
            "timestamp": AT,
            "payload": {
                "thread_id": "s",
                "response_id": "r",
                "usage": u,
                "model_identity": {"model": "m", "modelProviderId": "v"},
            },
        }
        self.put(
            f,
            {"type": "session_meta", "payload": {"session_id": "s", "cwd": "project"}},
            row,
            row,
            {
                "type": "event_msg",
                "timestamp": AT,
                "payload": {"type": "token_count", "info": {"last_token_usage": u}},
            },
            {
                **row,
                "payload": {
                    **row["payload"],
                    "thread_id": "copied",
                    "response_id": "foreign",
                },
            },
        )

        def span(k):
            return {
                "startTime": AT * 10**6,
                "spanID": k,
                "tags": [
                    {"key": "span.category", "value": k},
                    {"key": "usage.input_tokens", "value": 11},
                    {"key": "usage.cache_read_tokens", "value": 4},
                    {"key": "usage.output_tokens", "value": 2},
                ],
            }

        self.put(
            p / "x/traces.jsonl",
            span("model.stream.eino"),
            span("model.real_call"),
            span("model.call"),
            span("model.generate"),
        )
        # 同时发现 CLI 和锁定 IDE 时也要继续读取其他来源。
        (p / "ModularData/ai-agent").mkdir(parents=True)
        (p / "ModularData/ai-agent/database.db").write_bytes(b"not-readable")
        stats = scan(self.db)[0]
        self.assertEqual(stats["issues"], 0)
        self.assertIn("加密", stats["note"])
        result = self.totals()
        self.assertEqual(
            (result["tokens"], result["cache"], result["requests"]), (146, 58, 3)
        )
        self.assertEqual(scan(self.db)[0]["added"], 0)

    def test_trae_sqlite_and_wal_incremental_scan(self):
        p = self.enable("trae") / "database.db"
        c = sqlite3.connect(p)
        self.addCleanup(c.close)
        c.executescript(
            """pragma journal_mode=wal;
        create table chat_session(session_id,project_id);
        insert into chat_session values('s','project-id');
        create table project(project_id,absolute_path);
        insert into project values('project-id','/work');
        create table chat_turn(turn_id,session_id,turn_status,context,created_at,deleted_at,rewritten_user_message);"""
        )

        def add(i):
            payload = {
                "token_usage": {
                    "prompt_tokens": 120,
                    "completion_tokens": 20,
                    "total_tokens": 140,
                    "cache_read_input_tokens": 100,
                    "cache_creation_input_tokens": 10,
                    "reasoning_tokens": 3,
                },
                "persist_user_message_context": {
                    "model_info": {"config_name": "glm-5.3-flash"}
                },
            }
            c.execute(
                "insert into chat_turn values(?,'s','completed',?,?,0,'DO_NOT_COPY')",
                (i, json.dumps(payload), AT),
            )
            c.commit()

        add(1)
        self.assertEqual(scan(self.db)[0]["added"], 1)
        add(2)
        self.assertEqual(scan(self.db)[0]["added"], 1)
        t = self.totals(project="/work")
        self.assertEqual((t["tokens"], t["writing"], t["reason"]), (280, 20, 6))
        self.assertNotIn("DO_NOT_COPY", "".join(self.db.iterdump()))

    def test_qoder_only_credits_and_stream_merge(self):
        p = self.enable("qoder")

        def assistant(m, u):
            return {
                "type": "assistant",
                "sessionId": "q",
                "message": {
                    "id": m,
                    "model": "qfmodel",
                    "usage": u,
                    "content": "PRIVATE_TEXT",
                },
                "timestamp": AT,
            }

        self.put(
            p / "project/a.jsonl",
            assistant(
                "a", {"input_tokens": 0, "output_tokens": 0, "credits": 0.980421}
            ),
            assistant(
                "b",
                {"input_tokens": 4, "cache_read_input_tokens": 7, "output_tokens": 2},
            ),
            assistant(
                "b",
                {
                    "input_tokens": 4,
                    "cache_read_input_tokens": 7,
                    "output_tokens": 4,
                    "credits": 0.1,
                },
            ),
        )
        self.put(
            p / "project/subagents/agent-1.jsonl",
            assistant("c", {"input_tokens": 8, "output_tokens": 7, "credits": 0}),
        )
        self.assertEqual(scan(self.db)[0]["issues"], 0)
        self.assertEqual(scan(self.db)[0]["added"], 0)
        t = self.totals()
        self.assertEqual(
            (
                t["qoder_credits"],
                t["unmetered"],
                t["requests"],
                t["tokens"],
                t["credits"],
            ),
            (1.080421, 1, 3, 30, None),
        )
        self.assertEqual(self.totals(role="subagent")["qoder_credits"], 0)
        self.assertNotIn("PRIVATE_TEXT", "".join(self.db.iterdump()))
        resp, text = mcp.call(self.db, "agent_usage_table", SPAN)
        self.assertIn("Qoder 1.080421", text)
        self.assertEqual(resp["summary"]["unmetered_records"], 1)
        self.assertEqual(
            sum(x["qoder_credits"] for x in details(self.db, SPAN)["items"]), 1.080421
        )

    def test_qoder_ide_multiple_calls_same_user_turn(self):
        p = self.enable("qoder") / "local.db"
        c = sqlite3.connect(p)
        c.executescript(
            """create table chat_session(session_id,project_name,preferred_model_info);
        insert into chat_session values('s','repo','{"model_key":"qwen3"}');
        create table chat_message(id,session_id,request_id,role,token_info,gmt_create);"""
        )
        for i in range(3):
            c.execute(
                "insert into chat_message values(?,'s','same',?,?,?)",
                (
                    i + 1,
                    "user" if i == 0 else "assistant",
                    '{"prompt_tokens":25,"cached_tokens":14,"completion_tokens":5}',
                    AT * 1000,
                ),
            )
        c.commit()
        c.close()
        self.assertEqual(scan(self.db)[0]["added"], 2)
        t = self.totals(model="qwen3", project="repo")
        self.assertEqual((t["tokens"], t["cache"]), (60, 28))

    def test_cherry_ledger_and_agent_no_double_counting(self):
        p = self.enable("cherry")
        c = sqlite3.connect(p / "cherrystudio.sqlite")
        c.executescript(
            """create table ai_usage_record(id,request_id,record_kind,message_kind,message_id,model_id,provider_id,input_tokens,cache_read_tokens,cache_write_tokens,output_tokens,reasoning_tokens,created_at,cost,cost_currency,cost_source,api_key_label);
        create table message(id,topic_id,content);
        insert into message values('m','topic','PRIVATE_TEXT');"""
        )
        for i, (kind, surface, currency) in enumerate(
            [
                ("invocation", "chat", "USD"),
                ("invocation", "agent-session", "USD"),
                ("legacy-aggregate", "chat", "USD"),
                ("invocation", "chat", "CNY"),
            ]
        ):
            c.execute(
                """insert into ai_usage_record values(?,?,?,?,'m','m1','k',80,50,12,16,8,?,2,?,'provider','PRIVATE_KEY_LABEL')""",
                (str(i), f"req-{i}", kind, surface, AT * 1000, currency),
            )
        c.commit()
        c.close()
        self.put(
            p / "Agents/.claude/projects/agent/a.jsonl",
            {
                "type": "assistant",
                "requestId": "unique",
                "timestamp": AT,
                "sessionId": "b",
                "message": {
                    "id": "r",
                    "model": "m2",
                    "usage": {
                        "input_tokens": 4,
                        "cache_creation_input_tokens": 3,
                        "output_tokens": 1,
                    },
                },
            },
        )
        self.assertEqual(scan(self.db)[0]["added"], 3)
        t = self.totals()
        self.assertEqual(
            (t["sessions"], t["tokens"], t["reason"], t["writing"], t["reported"]),
            (2, 200, 16, 27, 2_294_117_647),
        )
        fees = [
            entry
            for entry in details(self.db, SPAN)["items"]
            if "reported_cny" in entry
        ]
        self.assertEqual((fees[0]["reported_cny"], fees[0]["original_fx"]), (2, 6.8))
        save_settings(self.db, {"fx": 7.1})
        self.db.execute("delete from scanned")
        self.assertEqual(scan(self.db)[0]["issues"], 0)
        self.assertNotIn("PRIVATE_", "".join(self.db.iterdump()))

    def test_cherry_v1_backup_local_only(self):
        p = self.enable("cherry")
        data = {
            "localStorage": {"token": "PRIVATE_SETTING"},
            "indexedDB": {
                "topics": [
                    {
                        "id": "topic",
                        "messages": [
                            {
                                "id": "old",
                                "role": "assistant",
                                "createdAt": AT,
                                "model": {"id": "m", "provider": "p"},
                                "usage": {"prompt_tokens": 96, "completion_tokens": 4},
                                "content": "PRIVATE_TEXT",
                            }
                        ],
                    }
                ]
            },
        }
        with zipfile.ZipFile(p / "backup.zip", "w") as z:
            z.writestr("data.json", json.dumps(data))
            z.writestr("../never-extract.txt", "PRIVATE_FILE")
        self.assertEqual(scan(self.db)[0]["added"], 1)
        self.assertEqual(self.totals()["tokens"], 100)
        self.assertFalse((self.p / "never-extract.txt").exists())
        self.assertNotIn("PRIVATE_", "".join(self.db.iterdump()))

    def test_iflow_metadata_and_empty_usage(self):
        p = self.enable("iflow")
        self.put(
            p / "sessions/session-7.jsonl",
            {
                "type": "assistant",
                "uuid": "a",
                "timestamp": AT,
                "model": "kimi-k2",
                "message": {"usage": {"input_tokens": 7, "output_tokens": 5}},
            },
            {
                "type": "assistant",
                "uuid": "b",
                "timestamp": AT,
                "usageMetadata": {
                    "promptTokenCount": 70,
                    "candidatesTokenCount": 21,
                    "thoughtsTokenCount": 9,
                    "totalTokenCount": 100,
                },
            },
            {
                "type": "assistant",
                "uuid": "c",
                "timestamp": AT,
                "usage": {"input_tokens": 0},
            },
        )
        self.assertEqual(scan(self.db)[0]["added"], 2)
        self.assertEqual(self.totals()["tokens"], 112)

    def test_export_trae_and_qoder_csv_points_never_sum(self):
        trae = self.enable("trae")
        qoder = self.enable("qoder")
        (trae / "usage.csv").write_text(
            "会话ID,请求ID,时间,模型,积分,输入Token,输出Token\ns,r,1798614097,hy4,1.24,100,20\n",
            "utf-8-sig",
        )
        self.put(
            trae / "more.json",
            [
                {
                    "session_id": "s2",
                    "usage_time": AT,
                    "model_name": "m",
                    "dollar_float": 0.001,
                    "extra_info": {
                        "input_token": 13,
                        "cache_read_token": 4,
                        "output_token": 3,
                    },
                }
            ],
        )
        (qoder / "usage.csv").write_text(
            "session_id,request_id,usage_time,credits\nq,r,1798614097,1.55\n", "utf8"
        )
        self.assertEqual(sum(s["issues"] for s in scan(self.db)), 0)
        t = self.totals()
        self.assertEqual(
            (t["tokens"], t["trae_credits"], t["qoder_credits"], t["unmetered"]),
            (140, 1.24, 1.55, 1),
        )
        insert(
            self.db,
            [
                dict(
                    agent="TRAE",
                    provider="TRAE",
                    quality="trae",
                    session_id="s",
                    id="native",
                    timestamp=AT,
                    input_tokens=100,
                    output_tokens=20,
                )
            ],
        )
        self.assertEqual(self.totals()["tokens"], 140)

    def test_hunyuan_price_source_override_and_unrelated_free_name(self):
        model = "hy4.1-flash-free"
        k = "openrouter/tencent/hy4.1-flash"
        items = {k: [[0.1, 0.02, None, 0.5], {}], "tencent/hy4": [[9, 8, 7, 6], {}]}
        self.db.execute(
            "insert into price_versions values('OpenRouter','2026-12-30',?)",
            (zlib.compress(json.dumps(items).encode()),),
        )
        insert(
            self.db,
            [
                dict(
                    agent="WorkBuddy",
                    provider="腾讯",
                    id="w",
                    timestamp=AT,
                    input_tokens=1000,
                    cached_input_tokens=400,
                    output_tokens=10,
                    model=model,
                    wb_credit=0,
                )
            ],
        )
        t = self.totals()
        self.assertEqual((t["credits"], t["unknown"], t["estimated"]), (0, 0, 73000))
        self.assertEqual(details(self.db, SPAN)["items"][0]["price_model"], k)
        self.assertIsNone(Book(self.db).resolve("hy4.2-flash-free", "腾讯")[0])
        self.assertIsNone(Book(self.db).resolve(model, "other")[0])
        save_settings(self.db, {"prices": {model: [1, 1, 1, 1]}})
        self.assertEqual(self.totals()["estimated"], 1010000)
        self.assertEqual(self.totals()["credits"], 0)

    def test_select_file_import_is_atomic_and_idempotent(self):
        from usage.cn_desktop import import_text

        data = {
            "client": "qoder",
            "format": "csv",
            "text": "会话ID,时间,积分\ns,1798614097,0.79\n",
        }
        self.assertEqual(import_text(self.db, data)["inserted"], 1)
        self.assertEqual(import_text(self.db, data)["duplicates"], 1)
        bad = {**data, "text": data["text"] + "s2,1798614097,0.8\ns3,invalid,0.99\n"}
        with self.assertRaises(ValueError):
            import_text(self.db, bad)
        self.assertEqual(self.totals()["qoder_credits"], 0.79)
        payload = {
            "client": "cherry",
            "format": "json",
            "text": json.dumps(
                {
                    "id": "a",
                    "messages": [
                        {
                            "role": "assistant",
                            "id": "z",
                            "createdAt": AT,
                            "usage": {"prompt_tokens": 8, "completion_tokens": 2},
                        }
                    ],
                }
            ),
        }
        self.assertEqual(import_text(self.db, payload)["inserted"], 1)
        self.assertEqual(self.totals()["tokens"], 10)

    def test_cherry_session_uses_one_meter_when_transcript_arrives(self):
        p = self.enable("cherry")
        c = sqlite3.connect(p / "cherrystudio.sqlite")
        c.executescript(
            """create table ai_usage_record(id,created_at,message_id,message_kind,input_tokens,output_tokens);
        insert into ai_usage_record values('req',1798614097,'m','agent-session',100,20);
        create table agent_session_message(id,session_id);
        insert into agent_session_message values('m','s');"""
        )
        c.close()
        scan(self.db)
        self.assertEqual(self.totals()["tokens"], 120)
        self.put(
            p / "Agents/.claude/projects/agent/s.jsonl",
            {
                "type": "assistant",
                "sessionId": "s",
                "timestamp": AT,
                "message": {
                    "id": "r",
                    "model": "m",
                    "usage": {"input_tokens": 100, "output_tokens": 20},
                },
            },
        )
        scan(self.db)
        self.assertEqual((self.totals()["tokens"], self.totals()["requests"]), (120, 1))

    def test_cloud_billing_units_deductions_and_invalid_responses(self):
        cases = [
            (
                "aliyun",
                {
                    "Data": {
                        "AvailableAmount": "-1,231.22",
                        "Currency": "CNY",
                        "AvailableCashAmount": "2",
                    }
                },
                -1231.22,
            ),
            (
                "volcengine",
                {
                    "Result": {
                        "AvailableBalance": "13.04",
                        "CashBalance": "21",
                        "ArrearsBalance": "4.00",
                    }
                },
                13.04,
            ),
            ("tencent", {"Response": {"Balance": 10, "RealBalance": "54.5"}}, 0.545),
            ("baidu", {"cashBalance": 0}, 0),
        ]
        for kind, data, value in cases:
            adapters.ingest(
                self.db, {"quota_provider": kind, "payload": data, "at": AT}
            )
            name = cn_quota.ENDPOINTS[kind][0]
            item = next(
                q for q in quotas.balances(self.db)["items"] if q["source"] == name
            )
            self.assertEqual((item["remaining"], item["unit"]), (value, "CNY"))
            with self.assertRaises(ValueError):
                quotas.refresh(self.db, kind, "NOT_A_CLI")
        for invalid in (
            {"Success": False},
            {"Data": {"AvailableAmount": "1,2", "Currency": "CNY"}},
        ):
            with self.assertRaises(ValueError):
                list(cn_quota.parse("aliyun", invalid))

    def test_sdk_only_points_and_whitelist(self):
        from plugins.agent_usage_sdk import event

        r = event(
            {"id": "q", "usage": {"credits": 0.7, "prompt": "private"}},
            agent="Qoder",
            provider="Qoder",
            timestamp=AT,
        )
        self.assertNotIn("private", str(r))
        self.assertEqual(adapters.ingest(self.db, [r])["inserted"], 1)
        self.assertEqual(self.totals()["qoder_credits"], 0.7)

    def test_cli_argv_and_baidu_signed_request(self):
        for kind in ("aliyun", "volcengine", "tencent"):
            cli, *args = cn_quota.CLI_COMMANDS[kind]
            p = self.p / (cli + ".exe")
            p.touch()
            with patch(
                "usage.cn_quota.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0, b"{}"),
            ) as run:
                cn_quota.run_cli(kind, p)
                self.assertEqual(run.call_args.args[0], [str(p), *args])
                self.assertFalse(run.call_args.kwargs.get("shell"))
                with self.assertRaises(ValueError):
                    cn_quota.run_cli(kind, "cmd.exe")
        with patch("usage.quotas.request_json", return_value={"cashBalance": 2}) as req:
            self.assertEqual(
                cn_quota.baidu_balance("sample-key", "test-local-account-secret")[
                    "cashBalance"
                ],
                2,
            )
            self.assertEqual(
                req.call_args.args[0],
                "https://billing.baidubce.com/v1/finance/cash/balance",
            )
            self.assertEqual(req.call_args.kwargs["data"], b"")
            self.assertNotIn("test-local-account-secret", str(req.call_args))
