"""识别本机客户端，按明确的用户操作安装或撤销本产品的 MCP 项。"""

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib
from urllib.parse import urlencode

from . import logins, protected

# 安装信息只做识别，绝不用发现的程序路径启动进程或决定要改写的文件。
CLIENTS = {
    "codex": ("Codex", "codex", "codex"),
    "workbuddy": ("WorkBuddy", "workbuddy", "workbuddy"),
    "dsh": ("DeepSeek Harness", "dsh", "deepseek harness"),
    "antigravity": ("Antigravity", "antigravity", "antigravity"),
    "agy": ("Antigravity CLI", "agy", "antigravity cli"),
    "cc": ("CC Switch", "cc-switch", "cc switch"),
    "gemini": ("Gemini CLI", "gemini", "gemini cli"),
    "claude": ("Claude Code", "claude", "claude code"),
    "cursor": ("Cursor", "cursor", "cursor"),
    "qwen": ("Qwen Code", "qwen", "qwen code"),
    "kimi": ("Kimi CLI", "kimi", "kimi cli"),
    "kimi_code": ("Kimi Code", "kimi-code", "kimi code"),
    "codebuddy": ("CodeBuddy", "codebuddy", "codebuddy"),
    "trae": ("TRAE", "trae", "trae"),
    "trae_cn": ("TRAE CN", "trae-cn", "trae cn"),
    "qoder": ("Qoder", "qoder", "qoder"),
    "qoder_cn": ("Qoder CN", "qodercn", "qodercn"),
    "qodercli": ("Qoder CLI", "qodercli", "qoder cli"),
    "qodercncli": ("Qoder CN CLI", "qodercncli", "qoder cn cli"),
    "cherry": ("Cherry Studio", "cherry-studio", "cherry studio"),
    "iflow": ("iFlow CLI", "iflow", "iflow cli"),
    "opencode": ("OpenCode", "opencode", "opencode"),
    "vscode": ("VS Code", "code", "microsoft visual studio code"),
    "openclaw": ("OpenClaw", "openclaw", "openclaw"),
    "pi": ("Pi", "pi", "pi"),
    "cline": ("Cline", "cline", "cline"),
    "roo": ("Roo Code", "roo", "roo code"),
    "kilo": ("Kilo Code", "kilo", "kilo code"),
}
SNIPPET = {
    "agy": "Antigravity",
    "qoder_cn": "Qoder",
    "qodercli": "Qoder",
    "qodercncli": "Qoder",
    "trae_cn": "TRAE",
    "kimi": "Kimi Code",
    "cursor": "Claude Code · Cursor · Gemini CLI",
    "claude": "Claude Code · Cursor · Gemini CLI",
}


def locations():
    root = Path.home()
    app = Path(os.getenv("APPDATA") or root / ".config")
    codex = Path(os.getenv("CODEX_HOME") or root / ".codex")
    dsh = Path(os.getenv("DSH_HOME") or root / ".dsh")
    qcn = Path(os.getenv("QODERCN_CONFIG_DIR") or root / ".qoder-cn")
    q = Path(os.getenv("QODER_CONFIG_DIR") or root / ".qoder")
    targets = {
        "codex": codex / "config.toml",
        "openclaw": root / ".openclaw/openclaw.json",
        "dsh": dsh / "profiles/desktop/cordis.patch.yml",
        "antigravity": root / ".gemini/config/mcp_config.json",
        "gemini": root / ".gemini/settings.json",
        "claude": root / ".claude.json",
        "cursor": root / ".cursor/mcp.json",
        "workbuddy": root / ".workbuddy/mcp.json",
        "codebuddy": root / ".codebuddy/mcp.json",
        "qwen": root / ".qwen/settings.json",
        "kimi": root / ".kimi/mcp.json",
        "kimi_code": root / ".kimi-code/mcp.json",
        "iflow": root / ".iflow/settings.json",
        "trae": app / "Trae/User/settings/mcp.json",
        "trae_cn": app / "Trae CN/User/settings/mcp.json",
        "qoder": q / "mcp.json",
        "qoder_cn": qcn / "mcp.json",
        "qodercli": q / "settings.json",
        "qodercncli": qcn / "settings.json",
        "vscode": app / "Code/User/mcp.json",
        "opencode": root / ".config/opencode/opencode.json",
    }
    # agy 和桌面使用同一个全局文件，操作和撤销统一归到 Antigravity。
    return {
        k: p
        for k, p in targets.items()
        if p.is_absolute() and not str(p).startswith("\\\\")
    }


def installed():
    labels = set()
    if os.name == "nt":
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for base in (r"SOFTWARE\Microsoft", r"SOFTWARE\WOW6432Node\Microsoft"):
                try:
                    with winreg.OpenKey(
                        hive, base + r"\Windows\CurrentVersion\Uninstall"
                    ) as key:
                        for i in range(winreg.QueryInfoKey(key)[0]):
                            try:
                                with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                                    label = winreg.QueryValueEx(sub, "DisplayName")[0]
                                    labels.add(
                                        re.sub(
                                            r"\s+(?:v?\d.*|\(.*)$",
                                            "",
                                            str(label).lower(),
                                        )
                                    )
                            except OSError:
                                continue
                except OSError:
                    continue
    # 只检查精确文件名。排除当前目录、相对路径和网络路径，避免遍历工作区。
    folders = [
        Path(d)
        for d in os.get_exec_path()
        if d and Path(d).is_absolute() and not d.startswith("\\\\")
    ]
    local = (
        Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Programs"
    )
    suffixes = (".exe", ".cmd") if os.name == "nt" else ("",)
    found = set()
    for k, (name, cmd, label) in CLIENTS.items():
        if (
            label in labels
            or (local / name / (name + ".exe")).is_file()
            or any(
                (folder / (cmd + suffix)).is_file()
                for folder in folders
                for suffix in suffixes
            )
            or (
                k in ("codex", "agy")
                and logins.executable("antigravity" if k == "agy" else k)
            )
        ):
            found.add(k)
    exts = Path.home() / ".vscode/extensions"
    for k, prefix in (
        ("cline", "saoudrizwan.claude-dev"),
        ("roo", "rooveterinaryinc.roo-cline"),
        ("kilo", "kilocode.kilo-code"),
    ):
        if any(exts.glob(prefix + "-*/package.json")):
            found.add(k)
    return found


def read_file(path):
    if path.is_symlink() or (
        path.exists() and (not path.is_file() or path.stat().st_size > 4_000_000)
    ):
        raise ValueError()
    return path.read_bytes() if path.exists() else None


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError()
    return obj


def merge(k, raw, snippets):
    """返回新字节或 None（已配置）。静默覆盖同名服务、丢弃注释、损坏原格式均不可接受。"""
    text = (raw or b"").decode("utf-8-sig")
    bom = b"\xef\xbb\xbf" if raw and raw.startswith(b"\xef\xbb\xbf") else b""
    newline = "\r\n" if "\r\n" in text else "\n"
    name = SNIPPET.get(k, CLIENTS[k][0])
    snippet = snippets.get(name, snippets["Gemini CLI"])
    if k == "codex":
        orig = tomllib.loads(text)
        services = orig.setdefault("mcp_servers", {})
        wanted = tomllib.loads(snippet)["mcp_servers"]["agent-usage"]
        if "agent-usage" in services:
            if services["agent-usage"] == wanted:
                return None
            raise ValueError()
        result = text + newline + snippet.replace("\n", newline) + newline
        services["agent-usage"] = wanted
        if tomllib.loads(result) != orig:
            raise ValueError()
    elif k == "dsh":
        # Cordis 用户补丁通过 insert 追加独立服务，避免替换管理器从基础配置继承的 servers。
        import yaml

        old = yaml.safe_load(text) if text.strip() else []
        if not isinstance(old, list):
            raise ValueError()
        target = {"insert": yaml.safe_load(snippet)}
        if target in old:
            return None
        if "agent-usage" in text:
            raise ValueError()
        prefix = "" if text.strip() == "[]" else text
        result = (
            prefix
            + newline
            + "- insert:"
            + newline
            + newline.join("    " + line for line in snippet.splitlines())
            + newline
        )
        if yaml.safe_load(result) != old + [target]:
            raise ValueError()
    else:
        orig = json.loads(text, object_pairs_hook=unique) if text.strip() else {}
        group = (
            "servers" if k == "vscode" else "mcp" if k == "opencode" else "mcpServers"
        )
        wanted = json.loads(snippet)[group]["agent-usage"]
        if k == "openclaw":
            # OpenClaw 内置服务表位于 mcp.servers，JSON5 扩展内容继续使用手动合并。
            services = orig.setdefault("mcp", {}).setdefault("servers", {})
        else:
            services = orig.setdefault(group, {})
        if "agent-usage" in services:
            if services["agent-usage"] == wanted:
                return None
            raise ValueError()
        services["agent-usage"] = wanted
        result = (
            json.dumps(orig, ensure_ascii=False, indent=2, allow_nan=False).replace(
                "\n", newline
            )
            + newline
        )
        if json.loads(result) != orig:
            raise ValueError()
    return bom + result.encode()


def backup_key(k, path):
    return "mcp/" + k + "/" + hashlib.sha256(str(path).encode()).hexdigest()


def describe(db, sources, snippets):
    found = installed()
    paths = locations()
    signals = {r["source"]: r for r in sources}
    result = []
    for k, (name, _, _) in CLIENTS.items():
        stats = signals.get(k, {})
        data = bool(
            stats.get("files")
            or stats.get("bridge")
            or stats.get("records")
            or (stats.get("index") or {}).get("sessions")
        )
        path = paths.get(k)
        action = "copy"
        note = ""
        known = False
        if path:
            try:
                known = path.is_file()
                if os.name == "nt" and (
                    known or k in found or (k == "antigravity" and "agy" in found)
                ):
                    if k == "dsh" and not path.parent.is_dir():
                        raise ValueError()
                    old = read_file(path)
                    if merge(k, old, snippets) is None:
                        action = (
                            "undo"
                            if protected.present(db, backup_key(k, path))
                            else "ready"
                        )
                    else:
                        action = "install"
            except Exception:
                note = "配置冲突或格式不支持，已跳过自动修改"
        if k == "cc" and k in found:
            action = "cc"
        if k == "agy":
            note = "与 Antigravity 共用 MCP 配置"
        if not (known or data or k in found or action == "install"):
            continue
        result.append(
            dict(
                id=k,
                name=name,
                installed=k in found,
                data=data,
                action=action,
                note=note,
                snippet=SNIPPET.get(k, name if name in snippets else "Gemini CLI"),
                target=str(path) if path else "",
            )
        )
    return sorted(result, key=lambda a: not a["installed"])


def replace(path, before, after):
    """写入同目录临时文件，二次比对原内容。撤销新建文件时只删除未变动的本产品文件。"""
    if after is None:
        if read_file(path) != before:
            raise ValueError()
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        try:
            tmp.write(after)
            tmp.flush()
            os.fsync(tmp.fileno())
        finally:
            tmp.close()
    try:
        if read_file(path) != before:
            raise ValueError()
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def change(db, k, mode, sources, snippets):
    item = next(
        (item for item in describe(db, sources, snippets) if item["id"] == k), None
    )
    if not item or mode not in ("install", "undo") or item["action"] != mode:
        raise ValueError()
    path = locations()[k]
    before = read_file(path)
    key = backup_key(k, path)
    if mode == "install":
        after = merge(k, before, snippets)
        if after is None:
            raise ValueError()
        # 备份含有原配置，必须先按当前用户加密并落盘，随后才能替换文件。
        with db:
            protected.save(
                db,
                key,
                hashlib.sha256(after).digest()
                + bytes([before is not None])
                + (before or b""),
            )
        replace(path, before, after)
    else:
        record = protected.get(db, key)
        if before is None or hashlib.sha256(before).digest() != record[:32]:
            return {"error": "接入后客户端配置已有改动，为保留新设置未自动撤销。"}
        replace(path, before, record[33:] if record[32] else None)
        with db:
            protected.forget(db, key)
    return {"ok": True}


def cc_url(snippets):
    """交给 CC Switch 自己的导入确认页处理，保留其已有的客户端选择和服务配置。"""
    data = base64.b64encode(snippets["Gemini CLI"].encode()).decode()
    return "ccswitch://v1/import?" + urlencode(
        {"resource": "mcp", "apps": "codex", "config": data}
    )
