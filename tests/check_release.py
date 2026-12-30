"""对打包目录进行端到端检查。全部数据写入独立临时目录，不使用真实业务日志。"""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import zstandard


def check(exe, root):
    env = {
        **os.environ,
        "AGENT_USAGE_HOME": str(root),
        "PYTHONUTF8": "1",
        "AGENT_USAGE_OFFLINE": "1",
    }
    config = {
        "sources": {
            "codex": str(root),
            "claude": False,
            "gemini": False,
            "openclaw": False,
            "antigravity": False,
            "agy": False,
            "opencode": False,
            "pi": False,
            "cline": False,
            "roo": False,
            "kilo": False,
            "inbox": False,
            "dsh": False,
            "qwen": False,
            "workbuddy": False,
            "codebuddy": False,
            "kimi": False,
            "kimi_code": False,
            "qoder": str(root / "test-qoder"),
            "trae": False,
            "cherry": False,
            "iflow": False,
        }
    }
    (root / "config.json").write_text(json.dumps(config), "utf-8")
    f = root / "sessions/a.jsonl.zst"
    f.parent.mkdir()
    data = [
        {"type": "session_meta", "payload": {"id": "demo", "cwd": "demo"}},
        {"type": "turn_context", "payload": {"model": "gpt-6.3-astra"}},
        {
            "type": "event_msg",
            "timestamp": "2026-03-14T12:00:00",
            "payload": {
                "type": "token_count",
                "info": {
                    "last_token_usage": {
                        "input_tokens": 50,
                        "output_tokens": 4,
                        "total_tokens": 54,
                    }
                },
                "rate_limits": {"primary": {"used_percent": 7, "window_minutes": 300}},
            },
        },
    ]
    f.write_bytes(
        zstandard.ZstdCompressor().compress("\n".join(map(json.dumps, data)).encode())
    )

    def cmd(*args, msgs=""):
        return subprocess.run(
            [str(exe), *args],
            input=msgs,
            encoding="utf-8",
            capture_output=True,
            check=True,
            env=env,
            timeout=45,
        ).stdout

    # 只提供积分的第一方 Qoder 调用不能让发布包在扫描时遗漏会话。
    sample = root / "test-qoder"
    sample.mkdir()
    (sample / "usage.jsonl").write_text(
        json.dumps(
            {
                "type": "assistant",
                "sessionId": "fixture-13",
                "message": {
                    "id": "qd1",
                    "model": "qfmodel",
                    "usage": {"input_tokens": 0, "output_tokens": 0, "credits": 0.4521},
                },
                "timestamp": "2026-03-15T12:00:00",
            }
        ),
        "utf-8",
    )
    checks = json.loads(cmd("scan"))
    assert checks[0]["added"] == 1
    assert next(s for s in checks if s["source"] == "qoder")["unmetered"] == 1
    assert (
        json.loads(cmd("report", "--from", "2026-03-15", "--to", "2026-03-15"))[
            "summary"
        ]["qoder_credits"]
        == 0.4521
    )
    cmd("bundle")
    plug = json.loads((root / "clients/agent-usage/.mcp.json").read_text("utf-8"))[
        "mcpServers"
    ]["agent-usage"]
    assert Path(plug["command"]).resolve() == exe and plug["args"] == ["mcp"]
    dsh = (root / "clients/deepseek-harness-mcp.yml").read_text("utf-8")
    assert "@deepseek-ai/dsh-mcp-client" in dsh and "serverName: agent-usage" in dsh
    for client in (
        "workbuddy-mcp",
        "qwen-settings",
        "kimi-mcp",
        "codebuddy-mcp",
        "qoder-mcp",
        "trae-mcp",
        "cherry-studio-mcp",
        "iflow-settings",
    ):
        assert (
            json.loads((root / "clients" / (client + ".json")).read_text("utf-8"))[
                "mcpServers"
            ]["agent-usage"]
            == plug
        )
    # 离线验收也要覆盖构建解释器依赖的 TLS 资源；联网验收单独运行 prices --force。
    import ssl

    denied = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
    if denied.exists():
        assert (
            exe.parent / "_internal" / denied.name
        ).read_bytes() == denied.read_bytes()
    for name in ("gemini-settings.json", "antigravity-mcp_config.json"):
        conf = json.loads((root / "clients" / name).read_text("utf-8"))
        assert conf["mcpServers"]["agent-usage"] == plug
    status = json.loads(
        (root / "clients/antigravity-settings.json").read_text("utf-8")
    )["statusLine"]
    assert status["stack_with_default"] and "agy-status" in status["command"]
    # 临时端口只用于本轮 HTTP 和 Node 插件验收，退出时只关闭本测试创建的子进程。
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    child = subprocess.Popen(
        [str(exe), "serve", "--no-browser", "--port", str(port)],
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def get(path):
            r = urllib.request.Request(
                f"http://127.0.0.1:{port}/" + path,
                headers={"X-Agent-Usage": "dashboard"},
            )
            with client.open(r, timeout=6) as resp:
                return resp.read()

        for _ in range(50):
            try:
                if json.loads(get("health"))["app"] == "agent-usage":
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("服务未就绪")
        assert (
            b"Agent Usage" in get("")
            and b"function" in get("app.js")
            and b"--canvas" in get("app.css")
        )
        env["AGENT_USAGE_TOKEN"] = (root / "ingest.token").read_text()
        node = """import {event,send} from './agent-usage.mjs';
        const obj=event({id:'n1',model:'N',choices:['secret'],usage:{prompt_tokens:20,completion_tokens:6}},
            {agent:'Node',provider:'Example',session_id:'s',timestamp:'2026-03-14T13:00:00',cost_usd:0.25});
        const qoder=event({usage:{credits:0.01528}},{agent:'Qoder',provider:'Qoder'});
        if(qoder.agent_credit!==0.01528) throw Error('missing Qoder credit');
        if(JSON.stringify(obj).includes('secret')) throw Error('leak');
        console.log(JSON.stringify(await send([obj,obj],{port:Number(process.argv[1])})));"""
        out = subprocess.run(
            ["node", "--input-type=module", "-e", node, str(port)],
            cwd=exe.parent,
            env=env,
            capture_output=True,
            check=True,
            timeout=15,
            encoding="utf-8",
        ).stdout
        assert json.loads(out) == {"inserted": 1, "duplicates": 1}
        api = json.loads(
            get("api/report?from=2026-03-14&to=2026-03-14&dimension=agent&column=model")
        )
        assert (
            api["summary"]["tokens"] == 80
            and len(api["matrix"]) == 2
            and api["summary"]["reported"] == 250000000
        )
        assert json.loads(get("api/quotas"))["items"][0]["remaining"] == 93
        # 以模拟快照验证国内平台的 HTTP 导入、余额查询和单平台选择。严禁依赖操作者的凭据。
        info = json.loads(get("api/quotas"))
        assert {item.get("id") for item in info["providers"]} >= {
            "mimo",
            "tokenhub",
            "deepseek",
            "moonshot",
            "kimi_code",
            "glm",
            "minimax",
            "baidu",
            "aliyun",
            "volcengine",
            "tencent",
        }
        native_import = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/desktop-import",
            data=json.dumps(
                {
                    "client": "trae",
                    "format": "csv",
                    "text": "session_id,request_id,time,credits,input_tokens,output_tokens\ns1,r1,2026-03-16T12:00:00,7.123,40,10\n",
                }
            ).encode(),
            headers={"X-Agent-Usage": "dashboard", "Content-Type": "application/json"},
        )
        with client.open(native_import, timeout=6) as resp:
            assert json.load(resp)["inserted"] == 1
        imported = json.loads(
            get("api/report?from=2026-03-16&to=2026-03-16&agent=TRAE")
        )["summary"]
        assert imported["trae_credits"] == 7.123 and imported["tokens"] == 50
        record = {
            "quota_provider": "mimo",
            "at": 1781231000,
            "payload": {
                "quota": {"total_credits": 1000, "remaining_credits": 721},
                "period": {"end_at": "2030-01-01 00:00:00"},
            },
        }
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/import",
            data=json.dumps(record).encode(),
            headers={"X-Agent-Usage": "dashboard", "Content-Type": "application/json"},
        )
        with client.open(req, timeout=5) as resp:
            assert json.load(resp)["snapshots"] == 1
        env.pop("AGENT_USAGE_MIMO_KEY", None)
        result = json.loads(cmd("quota", "--provider", "mimo"))
        assert len(result["items"]) == 1 and result["items"][0]["remaining"] == 721
        # 在另一天测试 Google 采集，不改变下方按固定日期核对的已知合计。
        assert (
            json.loads(get("api/prices?q=gemini-2.5-pro"))["items"][0]["tiers"][
                "200000"
            ][0]
            == 2.5
        )
        ag = dict(
            model={"id": "gemini-2.5-pro"},
            conversation_id="test-agi",
            context_window={"total_input_tokens": 54, "total_output_tokens": 6},
            quota={"gemini-weekly": {"remaining_fraction": 0.47}},
        )
        for _ in range(2):
            assert "60 Token" in cmd("agy-status", msgs=json.dumps(ag))
        assert any(
            r.get("remaining") == 47 and r.get("shared")
            for r in json.loads(get("api/quotas"))["items"]
        )
        snap = json.loads(
            get("api/report?from=2020-01-01&to=2099-01-01&agent=Antigravity")
        )
        assert snap["summary"]["tokens"] == 60
        gem = {
            "responseId": "g2",
            "modelVersion": "gemini-2.5-pro",
            "usageMetadata": {
                "promptTokenCount": 10,
                "thoughtsTokenCount": 3,
                "candidatesTokenCount": 2,
                "totalTokenCount": 15,
            },
        }
        assert json.loads(cmd("capture", msgs=json.dumps(gem)))["inserted"] == 1
        assert (
            json.loads(
                get("api/report?from=2020-01-01&to=2099-01-01&agent=Gemini%20API")
            )["summary"]["tokens"]
            == 15
        )
        env.pop("AGENT_USAGE_TOKEN")
        q = {"from": "2026-03-14", "to": "2026-03-14"}
        ops = [
            (
                "initialize",
                {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "Test", "version": "1"},
                },
            ),
            ("notifications/initialized", {}),
            ("tools/list", {}),
            ("resources/read", {"uri": "ui://agent-usage/overview.html"}),
        ]
        ops += [
            ("tools/call", {"name": "agent_usage_" + tool, "arguments": args})
            for tool, args in [
                ("quota", {}),
                ("summary", q),
                ("trend", q),
                ("dashboard", q),
                ("table", {**q, "dimension": "session"}),
            ]
        ]

        def exchange(ops):
            msgs = "".join(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "method": k,
                        "params": v,
                        **({"id": i} if i != 1 else {}),
                    }
                )
                + "\n"
                for i, (k, v) in enumerate(ops)
            )
            return [json.loads(x)["result"] for x in cmd("mcp", msgs=msgs).splitlines()]

        price = exchange(
            [
                (
                    "tools/call",
                    {
                        "name": "agent_usage_prices",
                        "arguments": {"q": "gemini-2.5-pro"},
                    },
                )
            ]
        )
        assert price[0]["structuredContent"]["items"][0]["price"][0] == "1.25"
        res = exchange(ops)
        assert (
            len(res[1]["tools"]) == 7
            and "ui/initialize" in res[2]["contents"][0]["text"]
        )
        assert res[4]["structuredContent"]["summary"]["tokens"] == 80
        trend = res[5]["structuredContent"]["trend"]
        assert (
            len(trend) == 24
            and trend[12]["label"] == "12"
            and trend[12]["tokens"] == 54
        )
        assert len(res[6]["structuredContent"]["rows"]) == 2
        sid = res[-1]["structuredContent"]["rows"][0]["label"]
        detail = exchange(
            ops[:2]
            + [
                (
                    "tools/call",
                    {"name": "agent_usage_session", "arguments": {**q, "session": sid}},
                )
            ]
        )
        assert detail[-1]["structuredContent"]["items"][0]["model"] == "N"
        print(
            "PASS packaged assets, Zstd, Node SDK, HTTP, matrix, quota, widget, seven MCP tools and session drilldown"
        )
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(sys.argv[1]).resolve(), Path(tmp))
