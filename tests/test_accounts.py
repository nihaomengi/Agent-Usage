"""驱动真实本机处理器，使用隔离的配置目录和虚构的在线响应。"""

import contextlib
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from usage import (
    accounts,
    cloud_accounts,
    local_agents,
    logins,
    protected,
    quotas,
    server,
    store,
)


class Accounts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "AGENT_USAGE_HOME": temp.name,
                    "CODEX_HOME": str(self.root / "fake-codex"),
                    "DSH_HOME": str(self.root / "dsh"),
                },
            )
        )
        self.enterContext(patch.object(Path, "home", return_value=self.root))
        self.db = self.enterContext(contextlib.closing(store.database()))
        self.enterContext(
            patch.object(
                local_agents,
                "installed",
                return_value={"codex", "workbuddy", "cc", "dsh", "gemini"},
            )
        )
        self.key = "fake-for-isolated-account-test"
        self.fields = {"token": self.key}
        self.result = {
            "balance_infos": [
                {
                    "currency": "CNY",
                    "total_balance": "93.04",
                    "topped_up_balance": "90",
                    "granted_balance": "3.04",
                }
            ]
        }

    def act(self, mode, k="deepseek"):
        return accounts.action(self.db, dict(id=k, action=mode, fields=self.fields))

    @unittest.skipUnless(os.name == "nt", "Windows 当前用户凭据")
    def test_save_rotate_refresh_and_revoke(self):
        with patch.object(quotas, "get", return_value=self.result) as get:
            self.assertTrue(self.act("save")["ok"])
            self.assertEqual(get.call_args.args[0], quotas.MANDATORY["deepseek"][1])
            self.assertEqual(
                get.call_args.args[1]["Authorization"], "Bearer " + self.key
            )
            self.assertIn("error", self.act("once"))
        saved = self.db.execute("select sealed from protected_data").fetchone()[0]
        self.assertNotIn(self.key.encode(), saved)
        with self.assertRaises(OSError):
            protected.transform("account/moonshot", saved, False)
        self.fields["token"] = "rejected-replacement"
        with patch.object(quotas, "get", side_effect=ValueError(self.key)):
            self.assertNotIn(self.key, str(self.act("save")["error"]))
        with patch.object(quotas, "get", return_value=self.result) as get:
            self.assertEqual(quotas.refresh(self.db, "deepseek"), [])
            self.assertEqual(
                get.call_args.args[1]["Authorization"], "Bearer " + self.key
            )
        balances = quotas.balances(self.db)
        self.assertEqual(len(balances["items"]), 1)
        self.assertEqual(balances["items"][0]["remaining"], 93.04)
        self.assertNotIn(self.key, json.dumps(balances))
        quotas.snapshot(
            self.db,
            dict(name="保留", kind="balance", unit="CNY", at=time.time(), remaining=1),
        )
        self.act("forget")
        self.assertEqual(
            [i["name"] for i in quotas.balances(self.db)["items"]], ["保留"]
        )
        self.assertFalse(accounts.saved(self.db, "deepseek"))

    def test_panel_account_operations_and_read_only_projection(self):
        from usage import mcp

        request = dict(id="deepseek", action="once", fields=self.fields)
        with patch.object(quotas, "get", return_value=self.result) as get:
            for change in (dict(id="gateway-other"), dict(url="https://example.org"),
                           dict(action="login"), dict(action="forget"), dict(fields={"token": " "})):
                with self.assertRaises(ValueError):
                    accounts.panel_action(self.db, {**request, **change})
            get.assert_not_called()
            self.assertTrue(accounts.panel_action(self.db, request)["ok"])
            get.assert_called_once()
        self.assertFalse(accounts.saved(self.db, "deepseek"))
        normal, _ = mcp.call(self.db, "agent_usage_quota", {})
        self.assertNotIn("accounts", normal)
        response = mcp.handle(self.db, "tools/call", {
            "name": "agent_usage_quota", "arguments": {},
            "_meta": {"io.github.nihaomengi/usage-panel": 1},
        })
        self.assertTrue(response["structuredContent"]["accounts"])
        doc, rendered = mcp.call(self.db, "agent_usage_quota", {"provider": "deepseek"}, panel=True)
        self.assertTrue(any(p["id"] == "deepseek" for p in doc["accounts"]))
        self.assertEqual(len(doc["items"]), 1)
        item = doc["items"][0]
        self.assertEqual((item["recharged"], item["granted"], item["remaining"]), (90, 3.04, 93.04))
        self.assertNotIn(self.key, rendered)
        self.assertNotIn("variable", rendered)
        with self.assertRaises(ValueError):
            mcp.call(self.db, "agent_usage_quota", {"action": "save"}, panel=True)

    def test_no_save_empty_response_and_forbidden_inputs(self):
        with patch.object(quotas, "get", return_value=self.result):
            self.assertTrue(self.act("once")["ok"])
        self.assertFalse(accounts.saved(self.db, "deepseek"))
        with patch.object(quotas, "get", return_value={"balance_infos": []}):
            self.assertIn("error", self.act("save"))
        self.assertFalse(accounts.saved(self.db, "deepseek"))
        self.assertEqual(quotas.balances(self.db)["items"][0]["remaining"], 93.04)
        with self.assertRaises(ValueError):
            self.act("save", "custom")
        for fields in (
            {"token": "a\nb"},
            {"token": self.key, "url": "https://invalid.invalid/"},
            {},
        ):
            self.fields = fields
            self.assertIn("error", self.act("once"))
        with self.assertRaises(ValueError):
            quotas.snapshot(
                self.db,
                dict(
                    name="account:deepseek:x",
                    kind="balance",
                    at=time.time(),
                    unit="CNY",
                    remaining=1,
                ),
            )

    @unittest.skipUnless(os.name == "nt", "Windows 当前用户凭据")
    def test_configured_gateway_stays_pinned(self):
        # 兼容接入配置，但不要求 key_env。变更站点后不可复用旧密钥。
        conf = {
            "name": "示例网关",
            "url": "https://billing.example.test/wallet",
            "remaining": "data.value",
            "unit": "CNY",
        }
        path = self.root / "config.json"
        path.write_text(json.dumps(dict(providers=[conf])), encoding="utf8")
        key = accounts.gateway_id(conf)
        with patch.object(quotas, "get", return_value={"data": {"value": 17}}) as get:
            self.assertTrue(self.act("save", key)["ok"])
            self.assertEqual(get.call_args.args[0], conf["url"])
            self.assertEqual(quotas.balances(self.db)["items"][0]["remaining"], 17)
            conf["url"] = "https://changed.example.test/wallet"
            path.write_text(json.dumps(dict(providers=[conf])), encoding="utf8")
            with self.assertRaises(ValueError):
                self.act("query", key)
            self.assertFalse(accounts.saved(self.db, accounts.gateway_id(conf)))
            self.assertEqual(get.call_count, 1)
            self.assertEqual(accounts.profiles(self.db)[-1]["kind"], "orphan")
            self.assertTrue(self.act("forget", key)["ok"])

    def test_sdk_requests(self):
        with patch.object(quotas, "request_json") as send:
            for k, host in cloud_accounts.HOSTS.items():
                cloud_accounts.fetch(k, "unit-access", self.key)
                args, kwargs = send.call_args
                self.assertEqual(args[0].split("/")[2], host)
                body = args[2] if len(args) > 2 else kwargs.get("data")
                self.assertNotIn(self.key, str((args, kwargs)))
                if k == "aliyun":
                    self.assertIn(b"Action=QueryAccountBalance", body)
                    self.assertIn(b"Signature=", body)
                else:
                    self.assertTrue(args[1]["Authorization"])
                if k == "tokenhub":
                    self.assertEqual(json.loads(body), {"ProductType": "personal"})
                    self.assertEqual(args[1]["X-TC-Version"], "2026-03-22")
        with self.assertRaises(ValueError):
            cloud_accounts.fetch("tokenhub", "test", self.key, "other")

    def test_org_cost_and_google(self):
        pages = [
            dict(
                data=[dict(results=[dict(amount="123.4", currency="USD")])],
                has_more=True,
                next_page="a",
            ),
            dict(data=[], has_more=False),
        ]
        with patch.object(quotas, "get", side_effect=pages) as get:
            self.assertTrue(self.act("once", "anthropic")["ok"])
            self.assertIn("page=a", get.call_args.args[0])
            self.assertEqual(get.call_args.args[1]["x-api-key"], self.key)
        self.assertEqual(quotas.balances(self.db)["items"][0]["used"], 1.234)
        self.fields = {"mode": "gcloud", "project": "unit-project"}
        with patch.object(logins, "google_access", return_value=self.key), patch(
            "usage.google_usage.gemini_quota",
            return_value={
                "buckets": [{"modelId": "example", "remainingFraction": 0.5}]
            },
        ) as fetch:
            self.assertTrue(self.act("once", "gemini")["ok"])
            fetch.assert_called_once_with("unit-project", self.key)
        self.assertEqual(
            next(
                q
                for q in quotas.balances(self.db)["items"]
                if q.get("owner") == "gemini"
            )["remaining"],
            50,
        )

    def test_browser_login_uses_fixed_args(self):
        jobs = logins.Logins()
        done = threading.Event()
        with patch.object(
            logins, "executable", return_value=self.root / "agy.exe"
        ), patch.object(logins, "run", side_effect=lambda *args: done.set()) as cmd:
            jobs.start("antigravity")
            self.assertTrue(done.wait(3))
            cmd.assert_called_once_with("antigravity", ["login"], 300)
            with self.assertRaises(ValueError):
                jobs.start("openai")

    @unittest.skipUnless(os.name == "nt", "Windows 接入备份")
    def test_mcp_install_and_byte_identical_restore(self):
        snippets = server.plugin_config()
        for k, old in [
            ("codex", b'# keep\r\n[mcp_servers.other]\r\ncommand = "existing"\r\n'),
            ("workbuddy", b'{"mcpServers":{"other":{}},"other":12}'),
            ("dsh", b"- id: other\n  disabled: false\n"),
            ("gemini", None),
        ]:
            path = local_agents.locations()[k]
            path.parent.mkdir(parents=True, exist_ok=True)
            if old is not None:
                path.write_bytes(old)
            self.assertTrue(
                local_agents.change(self.db, k, "install", [], snippets)["ok"]
            )
            modified = path.read_bytes()
            self.assertIn(b"agent-usage", modified)
            self.assertIsNone(local_agents.merge(k, modified, snippets))
            if old:
                self.assertIn(b"other", modified)
            path.write_bytes(modified + b"\n")
            self.assertIn(
                "error", local_agents.change(self.db, k, "undo", [], snippets)
            )
            path.write_bytes(modified)
            self.assertTrue(local_agents.change(self.db, k, "undo", [], snippets)["ok"])
            self.assertEqual(local_agents.read_file(path), old)

    def test_conflicts_and_discovery(self):
        snippets = server.plugin_config()
        for raw in [
            b'{"mcpServers":{"agent-usage":{"command":"other"}}}',
            b'{"a":1,"a":2}',
            b"{ /* comment */ }",
        ]:
            with self.assertRaises(ValueError):
                local_agents.merge("workbuddy", raw, snippets)
        found = {
            r["id"]: r
            for r in local_agents.describe(
                self.db,
                [
                    dict(source="cherry", files=0, exists=True),
                    dict(source="qwen", files=1),
                ],
                snippets,
            )
        }
        self.assertNotIn("cherry", found)
        self.assertFalse(found["qwen"]["installed"])
        self.assertTrue(found["qwen"]["data"])
        self.assertTrue(found["workbuddy"]["installed"])
        self.assertTrue(
            local_agents.cc_url(snippets).startswith(
                "ccswitch://v1/import?resource=mcp&apps=codex&config="
            )
        )

    def test_http_guard_and_error_redaction(self):
        svc = server.Service(0)
        self.addCleanup(svc.server_close)
        threading.Thread(target=svc.serve_forever, daemon=True).start()
        self.addCleanup(svc.shutdown)
        headers = {
            "Content-Type": "application/json",
            "X-Agent-Usage": "dashboard",
            "Origin": svc.origin,
            "X-Usage-Session": svc.nonce,
        }

        def post(extra, **payload):
            with urlopen(
                Request(
                    svc.origin + "/api/account", json.dumps(payload).encode(), extra
                ),
                timeout=5,
            ) as resp:
                return json.load(resp)

        for omit in ("Origin", "X-Usage-Session", "X-Agent-Usage"):
            with self.assertRaises(HTTPError) as error:
                post(
                    {k: v for k, v in headers.items() if k != omit},
                    id="deepseek",
                    action="once",
                    fields=self.fields,
                )
            self.assertEqual(error.exception.code, 403)
        with patch.object(quotas, "get", side_effect=ValueError(self.key)):
            with self.assertRaises(HTTPError) as error:
                post(headers, id="deepseek", action="once", fields=self.fields)
            self.assertNotIn(self.key.encode(), error.exception.read())
        with patch.object(quotas, "get", return_value=self.result):
            self.assertTrue(
                post(headers, id="deepseek", action="once", fields=self.fields)["ok"]
            )
