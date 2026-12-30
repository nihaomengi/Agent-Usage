"""账号中心。网页只提交平台编号，所有主机、命令、参数含义均由服务端决定。"""

import hashlib
import json
import os
import time
import urllib.error
from urllib.parse import urlsplit

from . import cn_quota, cloud_accounts, google_usage, logins, protected, quotas
from .store import config

# 官方网页仅供本人登录和管理权限。浏览器的登录态不代表 API 凭据已可查询。
CONSOLES = {
    "deepseek": "https://platform.deepseek.com/api_keys",
    "moonshot": "https://platform.moonshot.cn/console/api-keys",
    "kimi_code": "https://www.kimi.com/code/console",
    "glm": "https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys",
    "minimax": "https://platform.minimaxi.com/",
    "mimo": "https://mimo.mi.com/",
    "tokenhub": "https://console.cloud.tencent.com/cam/capi",
    "aliyun": "https://ram.console.aliyun.com/",
    "tencent": "https://console.cloud.tencent.com/cam/capi",
    "volcengine": "https://console.volcengine.com/iam/keymanage/",
    "baidu": "https://console.bce.baidu.com/iam/",
    "openrouter": "https://openrouter.ai/settings/management-keys",
    "openai": "https://platform.openai.com/settings/organization/admin-keys",
    "anthropic": "https://platform.claude.com/settings/admin-keys",
    "gemini": "https://console.cloud.google.com/",
    "antigravity": "https://antigravity.google/",
    "codex": "https://chatgpt.com/codex/settings/usage",
    "siliconflow": "https://cloud.siliconflow.cn/",
    "stepfun": "https://platform.stepfun.com/",
    "trae": "https://www.trae.cn/",
    "qoder": "https://qoder.cn/",
    "workbuddy": "https://www.codebuddy.cn/workbuddy/",
    "bailian": "https://bailian.console.aliyun.com/",
    "ark": "https://console.volcengine.com/ark/",
}
MANUAL = {
    "siliconflow": "硅基流动",
    "stepfun": "阶跃星辰",
    "trae": "TRAE",
    "qoder": "Qoder",
    "workbuddy": "WorkBuddy",
    "bailian": "百炼 Token Plan",
    "ark": "火山方舟套餐",
}
EXTRA = {
    "codex": ("Codex", "官方客户端登录 · 从新会话日志读取额度窗口"),
    "antigravity": ("Antigravity", "使用官方 agy 登录并查询共享额度与模型窗口"),
    "gemini": (
        "Gemini CLI",
        "Code Assist 项目与 Google OAuth 访问令牌，令牌到期需重新授权",
    ),
}
NOTES = {
    **cn_quota.TIPS,
    "openai": "使用 Admin Key 查询本月 API 组织支出，独立于 ChatGPT 订阅",
    "anthropic": "使用 Admin Key 查询本月 API 组织支出，独立于 Claude 个人订阅",
    "openrouter": "Management Key · 累计充值、支出与剩余额度",
    "tokenhub": "腾讯云个人套餐积分和到期时间 · 需 TokenHub 查询权限",
}


def saved(db, k):
    return protected.present(db, "account/" + k)


def env_fields(k):
    # 兼容旧版本显式配置的变量。CLI 路径绝不能通过界面提交。
    if k == "gemini":
        return {
            "project": os.getenv("AGENT_USAGE_GEMINI_PROJECT"),
            "token": os.getenv("AGENT_USAGE_GEMINI_ACCESS_TOKEN"),
        }
    values = {"token": os.getenv(quotas.MANDATORY[k][2])}
    if k == "baidu":
        values["secret"] = os.getenv("AGENT_USAGE_BAIDU_SK")
    return values


def gateway_id(conf):
    # 将绑定锁定到整个配置。换域名、请求头或路径后必须重新确认，不能把原密钥转交新站点。
    value = json.dumps(conf, sort_keys=True, separators=(",", ":")).encode()
    return "gateway-" + hashlib.sha256(value).hexdigest()


def gateways():
    for _, name, var, conf in quotas.connections():
        if not conf:
            continue
        try:
            target = urlsplit(conf["url"])
            if (
                target.scheme == "https"
                and target.hostname
                and target.username is None
                and target.password is None
                and not target.fragment
                and target.netloc.isascii()
                and "\\" not in target.netloc
            ):
                yield gateway_id(conf), (name, target.netloc, var, conf)
        except (KeyError, ValueError, TypeError):
            continue


def profiles(db):
    states = {r["k"]: r["status"] for r in db.execute("select * from source_status")}
    rows = []
    for k, url in CONSOLES.items():
        login = False
        env = False
        host = ""
        if k in MANUAL:
            kind = "manual"
            name = MANUAL[k]
            note = "登录官网查看余量，可在此记录余额或套餐快照"
        elif k in EXTRA:
            name, note = EXTRA[k]
            kind = k
            login = bool(logins.executable(k))
            if k == "gemini":
                host = urlsplit(google_usage.GEMINI_ENDPOINT).hostname
                env = all(env_fields(k).values())
        else:
            name, target, _ = quotas.MANDATORY[k]
            note = NOTES[k]
            host = cloud_accounts.HOSTS.get(k) or urlsplit(target).hostname
            kind = "cloud" if k in cloud_accounts.HOSTS else "key"
            env = all(env_fields(k).values())
        rows.append(
            dict(
                id=k,
                name=name,
                kind=kind,
                note=note,
                url=url,
                host=host,
                login=login,
                saved=saved(db, k),
                legacy=env,
                state=states.get(name if k in EXTRA else k, ""),
            )
        )
    active = dict(gateways())
    for k, (name, host, var, conf) in active.items():
        rows.append(
            dict(
                id=k,
                name=name,
                kind="custom",
                host=host,
                note="自定义网关 · " + host,
                saved=saved(db, k),
                legacy=bool(var and os.getenv(var)),
                state=states.get(k, ""),
            )
        )
    # 配置移除后不再访问旧地址，但仍允许本人删除残留的加密记录。
    for (key,) in db.execute(
        "select k from protected_data where k like 'account/gateway-%'"
    ):
        k = key.split("/", 1)[1]
        if k not in active:
            rows.append(
                dict(
                    id=k,
                    name="已停用的网关 · " + k[-6:],
                    kind="orphan",
                    saved=True,
                    note="原配置已更改，可解除旧绑定。",
                )
            )
    return rows


def validate(k, fields):
    if not isinstance(fields, dict):
        raise ValueError()
    required = {"token"}
    if k in cloud_accounts.HOSTS:
        required.add("secret")
        if k == "tokenhub":
            required.add("product")
            if fields.get("product") not in ("personal", "personal-hunyuan"):
                raise ValueError()
    elif k == "gemini":
        required.add("project")
        if fields.get("mode") == "gcloud":
            required = {"project", "mode"}
    if set(fields) != required or any(
        not isinstance(v, str)
        or not 1 <= len(v) <= 8192
        or not v.isascii()
        or not v.isprintable()
        or any(c.isspace() for c in v)
        for v in fields.values()
    ):
        raise ValueError()
    if k == "gemini" and len(fields["project"]) > 160:
        raise ValueError()


def records(k, fields, legacy, gateway=None):
    if gateway:
        return quotas.query(
            "custom", gateway[0], fields["token"], custom=gateway[3], fetch=quotas.get
        )
    if k in ("gemini", "antigravity"):
        if k == "gemini":
            token = (
                logins.google_access()
                if fields.get("mode") == "gcloud"
                else fields["token"]
            )
            body = google_usage.gemini_quota(fields["project"], token)
        else:
            body = google_usage.agy_quota(logins.executable(k))
        return list(
            google_usage.quota_rows(
                body, account=config().get("google_account_alias", "")
            )
        )
    token = fields["token"]
    if k in cloud_accounts.HOSTS and not legacy:
        response = cloud_accounts.fetch(
            k, token, fields["secret"], fields.get("product", "personal")
        )
        return list(cn_quota.parse(k, response))
    return quotas.query(k, quotas.MANDATORY[k][0], token, fetch=quotas.get)


def mark(db, k, state):
    db.execute(
        "insert or replace into source_status values(?,?,?)",
        (EXTRA[k][0] if k in EXTRA else k, int(time.time()), state),
    )


def clear(db, k):
    # 清理本平台的账号快照，不触碰其他平台、手动快照或历史会话。
    db.execute("delete from snapshots where json_extract(payload,'$.owner')=?", (k,))


def panel_action(db, body):
    """处理一次本机面板操作。仅接受固定官方平台，不能传入 URL、程序或自定义网关。"""
    if not isinstance(body, dict):
        raise ValueError()
    k, op = body.get("id"), body.get("action")
    if k not in (*quotas.MANDATORY, "gemini", "antigravity") or op not in (
        "save", "query", "once", "forget"
    ):
        raise ValueError()
    if set(body) != ({"id", "action", "fields"} if op in ("save", "once") else {"id", "action"}):
        raise ValueError()
    if k == "antigravity" and op != "query":
        raise ValueError()
    if op in ("save", "once"):
        validate(k, body["fields"])
    return action(db, body)


def action(db, body):
    k, mode = body.get("id"), body.get("action")
    if not isinstance(k, str):
        raise ValueError()
    gateway = dict(gateways()).get(k) if k.startswith("gateway-") else None
    stale = mode == "forget" and k.startswith("gateway-") and saved(db, k)
    if not (
        k in (*quotas.MANDATORY, "gemini", "antigravity") or gateway or stale
    ) or mode not in (
        "save",
        "once",
        "query",
        "forget",
    ):
        raise ValueError()
    key = "account/" + k
    exists = saved(db, k)
    if mode == "forget":
        with db:
            protected.forget(db, key)
            clear(db, k)
            mark(db, k, "")
        return {"ok": True}
    # 单次输入不能替换已连接账号的快照。换绑时先验证，成功后才整体提交。
    if mode == "once" and exists:
        return {"error": "已绑定账号，请使用更换账号或先解除绑定。"}
    legacy = False
    if mode == "save" and os.name != "nt":
        return {"error": "此系统暂不支持本机加密，请使用单次查询。"}
    try:
        if k == "antigravity":
            if mode != "query" or not logins.executable(k):
                return {"error": "请先安装官方 agy 客户端。"}
            fields = {}
        elif mode == "query":
            if exists:
                fields = json.loads(protected.get(db, key))
                validate(k, fields)
            else:
                fields = {"token": os.getenv(gateway[2])} if gateway else env_fields(k)
                legacy = True
                if not all(fields.values()):
                    return {"error": "请先登录或连接此平台。"}
        else:
            fields = body.get("fields")
            validate(k, fields)
    except Exception:
        return {
            "error": (
                "无法读取已保存的凭据，请重新绑定。"
                if mode == "query"
                else "请检查凭据、套餐或项目编号。"
            )
        }
    try:
        rows = records(k, fields, legacy, gateway)
        if not rows:
            raise ValueError()
        # 不在网络等待期间持有写锁。密钥、快照与状态要么一起提交，要么一起回滚。
        with db:
            if mode == "save":
                protected.save(db, key, json.dumps(fields).encode())
            if k != "antigravity":
                clear(db, k)
            for row in rows:
                if k != "antigravity":
                    row.setdefault(
                        "source",
                        (
                            gateway[0]
                            if gateway
                            else EXTRA[k][0] if k in EXTRA else quotas.MANDATORY[k][0]
                        ),
                    )
                quotas.snapshot(db, row, owner=None if k == "antigravity" else k)
            mark(db, k, "已连接" if mode != "once" else "单次查询成功")
        return {"ok": True, "count": len(rows)}
    except Exception as exc:
        # SDK 异常、命令输出和响应正文可能携带账号标识，不能直接回显。
        login = isinstance(exc, PermissionError) and k in EXTRA
        if mode == "query" or not exists:
            with db:
                mark(db, k, "待登录" if login else "查询失败")
        if login:
            reason = "请先完成官方授权"
        elif isinstance(exc, urllib.error.HTTPError):
            reason = {
                401: "凭据无效或已过期",
                403: "此账号缺少查询权限",
                429: "查询过于频繁",
            }.get(exc.code, "服务返回 HTTP " + str(exc.code))
        else:
            reason = "查询未完成，请检查网络、凭据和查询权限"
        return {"error": reason + "。原有绑定和快照已保留。"}


def refresh_saved(db, k):
    result = action(db, dict(id=k, action="query"))
    name = (
        "自定义网关"
        if k.startswith("gateway-")
        else EXTRA[k][0] if k in EXTRA else quotas.MANDATORY[k][0]
    )
    return [name + " · " + result["error"]] if "error" in result else []
