"use strict";
// 账号和接入管理只在本机页面操作。页面状态只保存筛选条件和服务返回的非敏感摘要。
let clientList = { clients: [] },
  accountGroup = "all",
  accountSearch = "";
const loginTimers = new Map();
const accountById = (id) => quotas.accounts.find((p) => p.id === id);
const connected = (p) =>
  p.kind !== "orphan" &&
  (p.saved ||
    p.legacy ||
    (p.kind === "antigravity" && p.state === "已连接") ||
    (p.kind === "codex" && accountRows(p).length > 0));
const accountRows = (p) =>
  quotas.items
    .filter(
      (q) =>
        q.owner === p.id ||
        (!q.owner &&
          ((p.id === "codex" && q.name.startsWith("Codex · ")) ||
            q.source === p.name ||
            q.name === p.name)),
    )
    .sort((a, b) => b.at - a.at);
const consoleLink = (p) =>
  `<a class="consoleLink" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">登录官网 ${icon("outside")}</a>`;
const badge = (name, index) =>
  `<span class="accountBadge" aria-hidden="true" style="--brand:${palette[index % palette.length]}">${esc(
    name
      .replace(/[^a-zA-Z\u4e00-\u9fff]/g, "")
      .slice(0, 2)
      .toUpperCase(),
  )}</span>`;
function accountSummary(p) {
  const rows = accountRows(p),
    q = rows[0];
  const state = info.logins?.[p.id]?.status;
  if (state === "waiting") return "等待授权";
  if (p.state === "查询失败" || p.state === "待登录") return p.state;
  if (p.kind === "orphan") return "已停用";
  if (p.saved) return "已绑定";
  if (p.legacy) return "已配置";
  if (p.kind === "manual") return q ? "已有快照" : "官网查看";
  if (q)
    return expired(q) ? "待更新" : p.state === "已连接" ? "已连接" : "已有快照";
  if (state === "done") return "已授权";
  return p.login ? "可登录" : "未连接";
}
function accountCards() {
  const options = quotas.accounts.filter((p) => {
    const group =
      p.kind === "manual" ? "manual" : p.kind === "cloud" ? "cloud" : "api";
    return (
      (accountGroup === "all" ||
        accountGroup === group ||
        (accountGroup === "connected" && connected(p))) &&
      [p.name, p.id, p.host, p.note]
        .join(" ")
        .toLowerCase()
        .includes(accountSearch.toLowerCase().trim())
    );
  });
  if (!options.length)
    return `<div class="card">${empty("没有匹配的账号", "试试平台名称、域名，或切换分类。", false)}</div>`;
  return options
    .map((p) => {
      const rows = accountRows(p),
        q = rows[0],
        state = accountSummary(p);
      const value = q
        ? q.disabled
          ? "暂不可用"
          : qval(q, q.remaining ?? q.used)
        : "";
      const title =
        p.kind === "manual"
          ? "记录快照"
          : p.kind === "codex" || p.kind === "antigravity"
            ? "登录与查询"
            : p.saved || p.legacy
              ? "管理账号"
              : "连接账号";
      return `<section class="card accountBox">
    <div class="providerName">${badge(p.name, quotas.accounts.indexOf(p))}<div><h2>${esc(p.name)}</h2>
    <small class="statusText ${["待更新", "待登录", "查询失败"].includes(state) ? "warn" : connected(p) ? "ok" : ""}">${esc(state)}</small></div></div>
    ${q ? `<button class="accountNumber" data-do="showBalance" data-value="${p.id}" aria-label="查看${esc(p.name)}明细"><b>${esc(value)}</b>${icon("right")}</button><small>${expired(q) ? "过期快照" : q.remaining != null ? "剩余" : "已使用"} · ${dateTime(q.at)}${rows.length > 1 ? " · 共 " + n(rows.length) + " 项" : ""}</small>` : `<p class="sub">${esc(p.note)}</p>`}
    <div class="controls">${p.kind === "manual" ? consoleLink(p) : ""}
    ${p.kind !== "orphan" && (p.saved || p.legacy || (p.kind === "antigravity" && p.login)) ? btn("checkAccount", "查询", "查询" + p.name, "primary", p.id) : ""}
    ${p.kind === "orphan" ? btn("forgetAsk", "解除绑定", "", "box", p.id) : btn("accountOpen", title, title + " · " + p.name, "box", p.id)}</div>
    </section>`;
    })
    .join("");
}
function accountsPage() {
  const list = quotas.accounts;
  const ready = list.filter(connected).length;
  return `${info.errors.length ? `<div class="notice">${esc(info.errors.join(" / "))}</div>` : ""}<section class="card accountHeader">
   <div class="cardhead"><div><h2>我的账号</h2><small>${ready} 个已接入 · ${list.filter((p) => accountRows(p).length).length} 个平台有快照</small></div>
   <div class="controls">${btn("nav", "本机 Agent " + icon("right"), "", "link", "source")}${btn("nav", "额度与账单 " + icon("right"), "查看全部额度", "link", "quota")}</div></div>
   <div class="spread controls">${seg("accountGroup", { all: "全部", connected: "已接入", api: "模型与订阅", cloud: "云账户", manual: "官网查询" }, accountGroup)}
   <input type="search" id="accountSearch" aria-label="搜索平台" placeholder="搜索平台或域名" value="${esc(accountSearch)}"></div>
   <small>只在官网输入密码。${quotas.canSave ? "验证通过后可由当前 Windows 用户加密保存，也可仅查一次。" : "本系统支持单次查询，凭据不保存。"} 查询费用与套餐余额按平台分别展示。</small></section>
   <div class="accountGrid" id="accountCards">${accountCards()}</div>`;
}
function accountOpen(k) {
  const p = accountById(k);
  if (p.kind === "manual") return manualSnapshot(p.name);
  const cli = ["codex", "antigravity"].includes(k);
  const google = k === "gemini",
    cloud = p.kind === "cloud";
  const tc = ["tokenhub", "tencent"].includes(k);
  const authButton = p.login
    ? btn(
        "startLogin",
        google ? "使用 Google Cloud 登录" : "打开官方登录",
        "",
        "box",
        k,
      )
    : "";
  const password = (label, id) =>
    input(
      label,
      id,
      "",
      "password",
      'autocomplete="off" spellcheck="false" autocorrect="off" maxlength="8192" data-private',
    );
  const keyLabel = cloud
    ? tc
      ? "SecretId"
      : "Access Key ID"
    : google
      ? "OAuth 访问令牌"
      : k === "openrouter"
        ? "Management Key"
        : ["openai", "anthropic"].includes(k)
          ? "Admin Key"
          : k === "kimi_code"
            ? "Kimi Code 访问令牌"
            : k === "mimo"
              ? "Token Plan 专用 Key"
              : "API Key";
  const help =
    k === "codex"
      ? "登录后使用一次 Codex，随后扫描会话日志。用量按本机历史记录汇总，切换账号后不会自动拆分旧会话。"
      : k === "antigravity"
        ? "登录完成后自动调用 agy usage。"
        : google
          ? "项目需要启用 Code Assist。使用短期令牌时，到期后请重新连接。"
          : "请使用本产品有查询权限的独立凭据。";
  popup(
    p.name,
    `<div id="accountForm" data-id="${k}"><p class="sub">${esc(p.note)}</p>
 <div class="controls">${authButton}${p.kind === "custom" ? "自定义站点，请确认域名并使用此站点专用的凭据。" : consoleLink(p)}</div>
 ${p.login ? `<small>将启动本机官方 ${google ? "gcloud" : k === "codex" ? "Codex" : "agy"} 授权，可能切换客户端当前账号。</small>` : cli ? "<small>未检测到可启动的官方命令行工具，可在官网或客户端登录。</small>" : ""}
 <p>${help}</p>
 ${
   cli
     ? ""
     : `<div class="accountDomain">查询目标 <b>${esc(p.host)}</b></div>
 ${google ? input("Google Cloud 项目 ID", "acctProject", "", "text", 'autocomplete="off" data-private maxlength="160"') : ""}
 ${google && p.login ? `<label class="field">查询凭据${select("authMode", { gcloud: "使用 gcloud 当前账号", token: "填写 OAuth 访问令牌" }, "gcloud", "查询凭据")}</label>` : ""}
 ${k === "tokenhub" ? `<label class="field">个人版套餐${select("acctProduct", { personal: "个人版", "personal-hunyuan": "混元个人版" }, "personal", "个人版套餐")}</label>` : ""}
 <div id="tokenField" ${google && p.login ? "hidden" : ""}>${password(keyLabel, "acctKey")}</div>
 ${cloud ? password(tc ? "SecretKey" : "Secret Access Key", "acctSecret") : ""}
 <small>${p.saved ? "验证新账号成功后会替换当前绑定及其快照。" : quotas.canSave ? "绑定后在此电脑加密保存，单次查询只保留快照。" : "单次查询只保存快照。"}${google && p.login ? "使用 gcloud 时只保存项目和登录方式。" : ""}</small>`
 }
 <div class="controls accountActions">${
   cli
     ? k === "codex"
       ? btn("codexScan", "扫描本机额度", "", "primary")
       : p.login
         ? btn("checkAccount", "查询额度", "", "primary", k)
         : ""
     : (quotas.canSave
         ? btn(
             "saveAccount",
             p.saved ? "验证并更换账号" : "验证并连接",
             "",
             "primary",
             k,
           )
         : "") +
       (!p.saved ? btn("onceAccount", "仅查询一次", "", "box", k) : "")
 }
 ${p.saved ? btn("forgetAsk", "解除绑定", "", "link danger", k) : ""}</div>
 <small id="accountMessage" role="status"></small></div>`,
  );
  if (info.logins?.[k]?.status === "waiting") pollLogin(k);
}
function accountMessage(k, message) {
  const text = $("accountMessage");
  if ($("pop").open && $("accountForm")?.dataset.id === k && text)
    text.textContent = message;
  else toast(message);
}
function showBalance(p) {
  const q = accountRows(p)[0];
  if (!q) return toast("没有可用快照，请在官方客户端产生用量后重试。");
  $("pop").close();
  quotaSearch = q.source ? "" : p.name;
  quotaType = q.source || "all";
  state.page = "quota";
  window.scrollTo(0, 0);
  return load();
}
// 只轮询本机官方进程状态，成功后再查余额。关闭窗口仍可稍后回到账户中心。
function pollLogin(k) {
  clearTimeout(loginTimers.get(k));
  const tick = async () => {
    try {
      const jobs = await api("logins");
      info.logins = jobs;
      if (jobs[k]?.status === "waiting") {
        loginTimers.set(k, setTimeout(tick, 1600));
        return;
      }
      loginTimers.delete(k);
      if (jobs[k]?.status !== "done")
        return accountMessage(k, "登录已取消或超时，可重试。");
      if (k === "antigravity") return await queryAccount(k, "query");
      accountMessage(
        k,
        k === "codex"
          ? "登录成功，请使用一次 Codex 后扫描额度。"
          : "登录成功，填写项目 ID 后即可查询。",
      );
      if (state.page === "accounts")
        $("accountCards").innerHTML = accountCards();
    } catch (err) {
      accountMessage(k, err.message);
    }
  };
  loginTimers.set(k, setTimeout(tick, 1200));
}
async function queryAccount(k, action) {
  const payload = { id: k, action };
  if (action === "save" || action === "once") {
    const data = {};
    if ($("acctProject")) data.project = $("acctProject").value.trim();
    if ($("authMode")?.value === "gcloud") data.mode = "gcloud";
    else data.token = $("acctKey").value.trim();
    if ($("acctSecret")) data.secret = $("acctSecret").value.trim();
    if ($("acctProduct")) data.product = $("acctProduct").value;
    if (Object.values(data).some((x) => !x))
      return accountMessage(k, "请填写完整的查询凭据。");
    payload.fields = data;
    // 密钥不经 URL、持久化前端状态或通用日志传递。
    document
      .querySelectorAll("#accountForm input[type=password]")
      .forEach((e) => (e.value = ""));
  }
  const form = $("accountForm");
  const open = form?.dataset.id === k && $("pop").open;
  if (open) {
    form.querySelectorAll("button").forEach((e) => (e.disabled = true));
    accountMessage(k, action === "forget" ? "正在解除绑定…" : "正在查询…");
  }
  try {
    const result = await api("account", payload);
    if (open && form.isConnected && $("pop").open) $("pop").close();
    await load(true);
    toast(
      action === "forget"
        ? "已删除本机绑定与该账号的在线快照"
        : accountById(k).name + " · 已更新 " + result.count + " 项",
    );
  } catch (err) {
    accountMessage(k, err.message);
  } finally {
    if (open)
      form.querySelectorAll("button").forEach((e) => (e.disabled = false));
  }
}
function discovery() {
  const clients = clientList.clients;
  return `<section class="card discovery"><div class="cardhead"><div><h2>本机 Agent</h2><small>检测到 ${clients.filter((v) => v.installed).length} 个已安装客户端 · ${clients.filter((v) => v.data).length} 个来源有本地记录</small></div>${btn("detect", icon("refresh") + "重新检测", "", "box")}</div>
 <p class="sub">用量按本机日志自动采集。接入后可以直接在客户端查询账本。配置会先加密备份，重载客户端后生效。</p>
 <div class="localList">${
   clients
     .map((c, i) => {
       const installed = ["undo", "ready"].includes(c.action);
       return `<div class="clientRow">${badge(c.name, i)}<div class="clientInfo"><b>${esc(c.name)}</b>
   <small>${[c.installed ? "已安装" : "发现本地配置或记录", c.data ? "发现用量来源" : "", installed ? "已配置 MCP" : "", c.note].filter(Boolean).map(esc).join(" · ")}</small>
   ${c.target ? `<details><summary>配置位置</summary><code>${esc(c.target)}</code></details>` : ""}</div>
   <div class="controls">${
     c.action === "cc"
       ? `<a class="consoleLink" href="${esc(clientList.cc)}">导入到 Codex ${icon("outside")}</a>`
       : c.action === "install"
         ? btn("installClient", "一键接入", "一键接入 " + c.name, "box", c.id)
         : c.action === "undo"
           ? btn("undoClient", "撤销接入", "撤销接入 " + c.name, "link", c.id)
           : installed
             ? '<span class="pill ok">配置就绪</span>'
             : btn(
                 "clientCopy",
                 "复制配置",
                 "复制 " + c.name + " 配置",
                 "box",
                 c.id,
               )
   }
   </div></div>`;
     })
     .join("") ||
   '<p class="sub">暂未检测到受支持的客户端，可在下方查看接入说明。</p>'
 }</div></section>`;
}
async function connectAction(el, a, k) {
  el.disabled = true;
  try {
    switch (a) {
      case "accountGroup":
        accountGroup = k;
        return render();
      case "accountOpen":
        return accountOpen(k);
      case "showBalance":
        return await showBalance(accountById(k));
      case "startLogin": {
        await api("account", { id: k, action: "login" });
        accountMessage(k, "等待在官方浏览器窗口中完成授权…");
        return pollLogin(k);
      }
      case "codexScan": {
        await api("scan", { external: false });
        await load(true);
        return await showBalance(accountById("codex"));
      }
      case "checkAccount":
        return await queryAccount(k, "query");
      case "saveAccount":
        return await queryAccount(k, "save");
      case "onceAccount":
        return await queryAccount(k, "once");
      case "forgetAsk":
        popup(
          "解除绑定",
          `<div id="accountForm" data-id="${k}"><p>删除此电脑上 ${esc(accountById(k).name)} 的加密凭据及其在线快照。会话、手动记录和官网授权保持不变。</p><div class="controls">${btn("forgetAccount", "确认解除", "", "box danger", k)}${btn("dismiss", "取消", "", "box")}</div><small role="status" id="accountMessage"></small></div>`,
        );
        return;
      case "forgetAccount":
        return await queryAccount(k, "forget");
      case "detect":
        await load(true);
        return toast("已重新检测客户端");
      case "clientCopy": {
        const c = clientList.clients.find((x) => x.id === k);
        await navigator.clipboard.writeText(info.plugin[c.snippet]);
        return toast("已复制，请在 " + c.name + " 的 MCP 设置中导入");
      }
      case "installClient":
      case "undoClient":
        await api("client", {
          id: k,
          action: a === "installClient" ? "install" : "undo",
        });
        await load(true);
        return toast(
          a === "installClient"
            ? "已写入插件配置，重载客户端后生效"
            : "已恢复接入前的配置",
        );
    }
  } catch (err) {
    accountMessage(k, err.message);
  } finally {
    el.disabled = false;
  }
}
