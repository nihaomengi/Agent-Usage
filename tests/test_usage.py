"""临时目录内的合成测试，不访问操作者的账户和日志。"""

import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

from plugins.agent_usage_sdk import event, send
from usage import mcp, quotas
from usage.store import database, insert, normalize, view, save_settings, preferences
from usage.report import report, details
from usage.scan import scan
from usage.server import Service, bundle


def sample(**kwargs):
    return {
        **dict(
            id="e1",
            agent="test",
            provider="Gateway",
            session_id="abc",
            timestamp="2026-03-14T12:20:00",
            model="TestModel",
            project="/first/project",
            usage={
                "input_tokens": 100,
                "cached_input_tokens": 60,
                "cache_write_input_tokens": 10,
                "output_tokens": 20,
                "reasoning_output_tokens": 7,
            },
        ),
        **kwargs,
    }


def query(**kw):
    return {"from": "2026-03-14", "to": "2026-03-14", **kw}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        env = patch.dict(os.environ, {"AGENT_USAGE_HOME": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        self.sources = {
            k: str(self.root / k) for k in ("codex", "claude", "gemini", "openclaw")
        }
        from usage.adapters import defaults

        self.sources.update({k: False for k in defaults()})
        self.configure()
        self.db = database()
        self.addCleanup(self.db.close)

    def configure(self, **kw):
        (self.root / "config.json").write_text(
            json.dumps({"sources": self.sources, **kw}), "utf-8"
        )

    def add(self, *rows):
        with self.db:
            return insert(self.db, rows)


class Ledger(Fixture):
    def test_totals_matrix_and_money(self):
        save_settings(self.db, {"prices": {"TestModel": [10, 1, 2, 25]}})
        self.assertEqual(
            self.add(
                sample(),
                sample(),
                sample(id="e2", model="unpriced"),
                sample(
                    id="e3",
                    model="real",
                    cost_usd=0.0125,
                    project="/second/project",
                    latency_ms=32,
                ),
                sample(id="e4", timestamp="2026-03-15T00:00:00"),
            ),
            4,
        )
        view(self.db)
        d = report(self.db, query(column="project"))
        s = d["summary"]
        self.assertEqual(s["tokens"], 360)
        self.assertEqual(
            (s["sessions"], s["modelCount"], len(d["groups"]["project"])), (1, 3, 2)
        )
        self.assertEqual(s["unknown"], 120)
        self.assertEqual(s["estimated"], 880000)
        self.assertAlmostEqual(s["usd"], 0.01338)
        self.assertEqual(s["ms"], 32)
        self.assertEqual(sum(t[2] for t in d["matrix"]), 13380000)
        for rows in [*d["groups"].values(), d["trend"]]:
            self.assertEqual(sum(t["tokens"] for t in rows), 360)
            self.assertEqual(
                sum(t["estimated"] + t["reported"] for t in rows), 13380000
            )
        sid = d["groups"]["session"][0]["key"]
        self.assertEqual(
            len(
                details(
                    self.db, query(session=sid, project="/first/project", hour="12")
                )["items"]
            ),
            2,
        )
        self.assertEqual(report(self.db, query(hour="11"))["summary"]["tokens"], 0)

    def test_duplicate_ids_and_validation_rollback(self):
        self.add(sample())
        with self.assertRaises(ValueError):
            self.add(sample(id="other"), sample(model="conflict"))
        self.assertEqual(self.db.execute("select count(*) from calls").fetchone()[0], 1)
        for event_data in (
            {"input_tokens": 2, "cached_input_tokens": 3},
            {"output_tokens": -3},
            {"input_tokens": 2.5},
            {"input_tokens": 4, "total_tokens": 3},
        ):
            with self.assertRaises(ValueError):
                normalize(sample(usage=event_data))
        self.assertEqual(self.add(sample(agent="other")), 1)
        with self.assertRaises(ValueError):
            save_settings(self.db, {"prices": {"invalid": [1, 1, 1, -1]}})
        self.assertEqual(preferences(self.db)["prices"], {})

    def test_explicit_zero_and_speed(self):
        self.add(
            sample(model="gpt-6.3-astra", mode="fast"),
            sample(id="e2", model="unknown", cost_usd=0),
        )
        view(self.db)
        s = report(self.db, query())["summary"]
        self.assertEqual(s["unknown"], 0)
        self.assertEqual(
            s["estimated"], (30 * 8000 + 60 * 400 + 10 * 10000 + 20 * 40000) * 2
        )
        self.assertEqual(s["priced"], 1)

    def test_sdk_whitelist_and_platform_units(self):
        payload = event(
            {
                "id": "r",
                "model": "gpt",
                "choices": ["secret"],
                "usage": {
                    "prompt_tokens": 120,
                    "prompt_tokens_details": {"cached_tokens": 40, "stray": "secret"},
                    "completion_tokens": 10,
                    "completion_tokens_details": {"reasoning_tokens": 2},
                    "total_tokens": 130,
                },
            },
            agent="studio",
            provider="API",
        )
        self.assertNotIn("secret", json.dumps(payload))
        self.assertEqual(normalize(payload)[11:16], (120, 40, 0, 10, 2))
        self.assertEqual(
            normalize(
                sample(
                    usage=dict(
                        input_tokens=20,
                        cache_read_input_tokens=60,
                        cache_creation_input_tokens=3,
                        output_tokens=7,
                    )
                )
            )[11:16],
            (83, 60, 3, 7, 0),
        )
        self.assertEqual(
            normalize(
                sample(
                    usage=dict(
                        promptTokenCount=40,
                        cachedContentTokenCount=12,
                        candidatesTokenCount=7,
                        thoughtsTokenCount=3,
                        totalTokenCount=50,
                    )
                )
            )[11:16],
            (40, 12, 0, 10, 3),
        )

    def test_read_only_bridge_and_proxy(self):
        f = self.root / "mock.sqlite"
        con = sqlite3.connect(f)
        con.executescript("""
        create table usage_events(id,usage_at,local_date,local_hour,project_path,session_id,model,agent_type,
          service_mode,input_tokens,cached_input_tokens,cache_write_input_tokens,output_tokens,reasoning_output_tokens,confidence,provenance);
        insert into usage_events values('e',1773504000,'2026-03-14','2026-03-14T12','project','abc','M','main','standard',40,20,0,6,0,'exact','session_jsonl');
        create table providers(id,app_type,name);
        create table proxy_request_logs(request_id,app_type,provider_id,provider_type,created_at,session_id,model,request_model,input_token_semantics,input_tokens,cache_read_tokens,cache_creation_tokens,output_tokens,total_cost_usd,latency_ms,status_code,data_source);
        insert into proxy_request_logs values('a','codex','p','gateway',1773489600,'abc','M','M',1,25,20,3,2,'0.02',540,200,'proxy');
        insert into proxy_request_logs values('b','codex','p','gateway',1773489600,'abc','M','M',1,25,20,3,2,'0.02',540,200,'codex_session');
        """)
        con.close()
        self.configure(
            codex_ledger=str(f), cc_proxy={"path": str(f), "apps": ["codex"]}
        )
        self.add(sample(quality="codex-jsonl"))
        view(self.db)
        s = report(self.db, {"from": "2026-03-13", "to": "2026-03-15"})["summary"]
        self.assertEqual((s["requests"], s["tokens"]), (2, 73))
        with self.assertRaises(sqlite3.OperationalError):
            self.db.execute("delete from cu.usage_events")


class Sources(Fixture):
    def test_files_and_archives(self):
        import zstandard

        def put(relative, content):
            f = self.root / relative
            f.parent.mkdir(parents=True, exist_ok=True)
            raw = ("\n".join(json.dumps(x) for x in content) + "\n").encode()
            f.write_bytes(
                zstandard.ZstdCompressor().compress(raw)
                if relative.endswith("zst")
                else raw
            )

        at = "2026-03-14T09:00:00"
        codex = [
            dict(type="session_meta", payload={"id": "s"}),
            dict(type="turn_context", payload={"model": "M"}),
            dict(
                type="event_msg",
                timestamp=at,
                payload={
                    "type": "token_count",
                    "rate_limits": {
                        "primary": {"window_minutes": 300, "used_percent": 25}
                    },
                    "info": {
                        "total_token_usage": {"total_tokens": 120},
                        "last_token_usage": sample()["usage"] | {"total_tokens": 120},
                    },
                },
            ),
        ]
        put("codex/sessions/demo.jsonl.zst", codex + [codex[-1]])
        claude = dict(
            timestamp=at,
            requestId="rq",
            message=dict(
                role="assistant",
                id="msg",
                model="Claude",
                usage={
                    "input_tokens": 3,
                    "output_tokens": 6,
                    "cache_read_input_tokens": 10,
                },
            ),
        )
        put("claude/p/demo.jsonl", [claude, claude])
        put(
            "gemini/code/chats/session-a.json",
            [
                {
                    "sessionId": "b",
                    "messages": [
                        dict(
                            id="msg",
                            timestamp=at,
                            model="Gemini",
                            type="gemini",
                            tokens=dict(input=20, output=3, thoughts=1, total=24),
                        )
                    ],
                }
            ],
        )
        put(
            "openclaw/test/sessions/c.jsonl",
            [
                dict(
                    timestamp=at,
                    id="r",
                    message=dict(
                        role="assistant",
                        model="oc",
                        usage=dict(input=5, output=3, cacheRead=2, totalTokens=10),
                    ),
                )
            ],
        )
        self.assertEqual([r["added"] for r in scan(self.db)], [1] * 4)
        self.assertEqual([r["changed"] for r in scan(self.db)], [0] * 4)
        view(self.db)
        self.assertEqual(report(self.db, query())["summary"]["tokens"], 173)
        self.assertEqual(quotas.balances(self.db)["items"][0]["remaining"], 75)

    def test_billing_snapshots_and_pagination(self):
        def fake(url, headers):
            if "openrouter" in url:
                return {"data": {"total_credits": 20, "total_usage": 3.5}}
            if "deepseek" in url:
                return {
                    "balance_infos": [
                        {
                            "currency": "CNY",
                            "total_balance": "45",
                            "topped_up_balance": "42",
                            "granted_balance": "3",
                        }
                    ]
                }
            if "openai" in url:
                return {
                    "data": [
                        {"results": [{"amount": {"currency": "usd", "value": "0.015"}}]}
                    ],
                    "next_page": None if "page=" in url else "m2",
                }
            return {"accounts": [{"balance": 17}]}

        for kind in ("openrouter", "deepseek", "openai"):
            q = quotas.query(kind, kind, "synthetic", fetch=fake)[0]
            quotas.snapshot(self.db, q)
        custom = quotas.query(
            "custom",
            "custom",
            "synthetic",
            {
                "url": "https://example.invalid",
                "unit": "credits",
                "remaining": "accounts.0.balance",
            },
            fake,
        )[0]
        quotas.snapshot(self.db, custom)
        quotas.snapshot(self.db, {**custom, "at": 1, "remaining": 99})
        rows = {q["name"].split(" · ")[0]: q for q in quotas.balances(self.db)["items"]}
        self.assertEqual(rows["openrouter"]["remaining"], 16.5)
        self.assertEqual(rows["deepseek"]["remaining"], 45)
        self.assertEqual(rows["openai"]["used"], 0.03)
        self.assertEqual(rows["custom"]["remaining"], 17)

    def test_mcp_query_privacy_and_resources(self):
        self.add(sample())
        view(self.db)
        self.assertEqual(len(mcp.tools()), 7)
        trend, _ = mcp.call(self.db, "agent_usage_trend", query())
        self.assertEqual(len(trend["trend"]), 24)
        self.assertEqual(trend["trend"][12]["tokens"], 120)
        data, text = mcp.call(self.db, "agent_usage_table", query(dimension="project"))
        self.assertNotIn("/first/", text + json.dumps(data))
        data, _ = mcp.call(self.db, "agent_usage_table", query(dimension="session"))
        session = data["rows"][0]["label"]
        response, _ = mcp.call(self.db, "agent_usage_session", query(session=session))
        self.assertEqual(len(response["items"]), 1)
        res = mcp.handle(self.db, "resources/read", {"uri": mcp.WIDGET})
        self.assertIn("ui/initialize", res["contents"][0]["text"])
        generated = Path(bundle())
        self.assertIn(
            "agent-usage",
            json.loads((generated / "agent-usage/.mcp.json").read_text("utf-8"))[
                "mcpServers"
            ],
        )
        self.assertTrue(
            mcp.handle(
                self.db,
                "tools/call",
                {"name": "agent_usage_table", "arguments": {"dimension": "sql"}},
            )["isError"]
        )

    def test_local_service(self):
        srv = Service(0)
        self.addCleanup(srv.server_close)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        self.addCleanup(srv.shutdown)

        def get(headers):
            return build_opener(ProxyHandler({})).open(
                Request(
                    srv.origin + "/api/report?from=2026-03-14&to=2026-03-14",
                    headers=headers,
                )
            )

        for h in (
            {},
            {"X-Agent-Usage": "dashboard", "Origin": "https://example.invalid"},
            {"Host": "example.invalid", "X-Agent-Usage": "dashboard"},
        ):
            with self.assertRaises(HTTPError) as err:
                get(h)
            self.assertEqual(err.exception.code, 403)
        with self.assertRaises(HTTPError) as err:
            send(sample(), token="wrong", port=srv.server_port)
        self.assertEqual(err.exception.code, 401)
        self.assertEqual(
            send([sample(), sample()], token=srv.key, port=srv.server_port),
            {"inserted": 1, "duplicates": 1},
        )
        with get({"X-Agent-Usage": "dashboard"}) as r:
            self.assertEqual(json.load(r)["summary"]["tokens"], 120)
        send(
            {
                "name": "quota",
                "unit": "%",
                "at": int(dt.datetime.now().timestamp()),
                "kind": "window",
                "remaining": 60,
            },
            token=srv.key,
            port=srv.server_port,
            quota=True,
        )
        self.assertEqual(quotas.balances(self.db)["items"][0]["remaining"], 60)
