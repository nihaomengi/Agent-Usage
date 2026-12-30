"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const palette = [
  "#1677ff",
  "#16b99a",
  "#8b65ea",
  "#ff9542",
  "#14afcf",
  "#ea6188",
  "#7385ad",
  "#bc9226",
  "#5ac05a",
  "#9e8ed9",
];
const paths = {
  overview: "M3 4h7v7H3z M14 4h7v4h-7z M3 15h7v5H3z M14 12h7v8h-7z",
  project:
    "M3 7V5a1.5 1.5 0 0 1 1.5-1.5H10l2 3h7.5A1.5 1.5 0 0 1 21 8v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M3 10h18",
  session:
    "M21 11.5a9 8.5 0 0 1-9 8.5 9.8 9.8 0 0 1-4.1-.9L3 21l1.5-5a8.5 8.5 0 0 1-1.5-4.5 9 8.5 0 0 1 18 0Z M8 10h8 M8 14h5",
  model: "m12 2 9 5-9 5-9-5 9-5Z M3 12l9 5 9-5 M3 17l9 5 9-5",
  quota:
    "M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z M3 10h18 M7 15h3",
  pivot: "M3 4h18v16H3z M3 10h18 M3 15h18 M9 4v16 M15 10v10",
  race: "M3 5v15h18 M7 15h10 M7 10h14 M7 5h6",
  source:
    "m9 15 6-6 M11 6l2-2a5 5 0 0 1 7 7l-3 3 M13 18l-2 2a5 5 0 0 1-7-7l3-3",
  settings:
    "M4 6h10 M18 6h2 M4 18h2 M10 18h10 M4 12h3 M11 12h9 M18 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M11 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M10 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0",
  refresh: "M20 5v6h-6 M4 19v-6h6 M20 11a8 8 0 0 0-14-5 M4 13a8 8 0 0 0 14 5",
  down: "M12 3v12 M7 10l5 5 5-5 M4 15v5h16v-5",
  up: "M5 15l7-7 7 7",
  sort: "m5 9 7 7 7-7",
  right: "m9 5 7 7-7 7",
  left: "m15 5-7 7 7 7",
  menu: "M3 4h18v16H3z M9 4v16",
  close: "M6 6l12 12 M6 18 18 6",
  calendar: "M3 5h18v16H3z M3 10h18 M8 3v4 M16 3v4",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6",
  dollar:
    "M19 5A10 10 0 1 1 5 19 10 10 0 0 1 19 5Z M15 8h-4a2 2 0 0 0 0 4h2a2 2 0 1 1 0 4H9 M12 6v12",
  cache: "M13 2 4 14h7l-1 8 10-13h-8z",
  token: "M12 2 21 7v10l-9 5-9-5V7Z M3 7l9 5 9-5 M12 12v10",
  moon: "M20 15a9 9 0 0 1-11-11 9 9 0 1 0 11 11Z",
  play: "M6 4v16l13-8Z",
  pause: "M8 4v16 M16 4v16",
  copy: "M9 8h11v13H9z M15 8V3H4v13h5",
  bars: "M5 20V9 M12 20V4 M19 20v-7",
  line: "M3 17l6-7 4 4 8-10",
  plus: "M5 12h14 M12 5v14",
};
const icon = (k) =>
  `<svg aria-hidden="true" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg>`;
const btn = (action, content, title = "", cls = "", data = "") =>
  `<button class="${cls}" data-do="${action}" data-value="${esc(data)}" ${title ? `title="${esc(title)}" aria-label="${esc(title)}"` : ""}>${content}</button>`;
const seg = (id, options, on) =>
  `<div class="seg">${Object.entries(options)
    .map(([key, label]) =>
      btn(
        id,
        label,
        id === "style" ? (key === "line" ? "折线图" : "堆叠柱状图") : "",
        String(on) === key ? "on" : "",
        key,
      ),
    )
    .join("")}</div>`;
const pages = {
  overview: "用量概览",
  project: "项目分析",
  model: "模型与平台",
  session: "会话明细",
  quota: "额度与账单",
  pivot: "透视表",
  race: "动态排行",
  source: "接入中心",
  settings: "偏好设置",
};
const dims = {
  model: "模型",
  project: "项目",
  session: "会话",
  agent: "Agent",
  provider: "平台",
  role: "角色",
  mode: "模式",
};
const metrics = { usd: "费用", tokens: "Token", requests: "记录数" };
const choices = (options, selected) =>
  Object.entries(options)
    .map(
      ([key, val]) =>
        `<option value="${esc(key)}" ${key === selected ? "selected" : ""}>${esc(val)}</option>`,
    )
    .join("");
const select = (id, opts, on, title) =>
  `<select id="${id}" aria-label="${title}" title="${title}">${choices(opts, on)}</select>`;
const iso = (d) =>
  [d.getFullYear(), d.getMonth() + 1, d.getDate()]
    .map((x) => String(x).padStart(2, "0"))
    .join("-");
function ago(n) {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return iso(d);
}
const dateTime = (t) =>
  t
    ? new Date(t * 1000).toLocaleString("zh-CN", {
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "—";
const n = (x) =>
  Number(x).toLocaleString("en-US", { maximumFractionDigits: 2 });
const compact = (x) =>
  Math.abs(x) >= 1e9
    ? n(x / 1e9) + "B"
    : Math.abs(x) >= 1e6
      ? n(x / 1e6) + "M"
      : Math.abs(x) >= 1e3
        ? n(x / 1e3) + "K"
        : n(x);
const pct = (x) => (x == null ? "—" : (x * 100).toFixed(1) + "%");
const last = (k) => k.replace(/\\/g, "/").split("/").filter(Boolean).pop() || k;
const nameOf = (k, dim) =>
  dim === "session"
    ? k.split("\x1f").pop()?.slice(-12) || "未归属会话"
    : dim === "project"
      ? last(k)
      : {
          main: "主会话",
          subagent: "子 Agent",
          standard: "标准",
          unknown: "未确认",
          fast: "加速",
          ultrafast: "超快",
        }[k] || k;
const fmt = (v, d = 2) =>
  v.toLocaleString("en-US", {
    minimumFractionDigits: d,
    maximumFractionDigits: d,
  });
let state = {
  page: "overview",
  period: "7",
  from: ago(6),
  to: ago(0),
  dim: "model",
  column: "model",
  metric: "usd",
  style: "line",
  filter: {},
  unit: localStorage.unit || "CNY",
  sort: "usd",
  desc: true,
  pageNo: 0,
  search: "",
  plugin: "Codex",
  speed: 1,
};
let info,
  quotas,
  doc,
  request = 0,
  tableData = [],
  frames,
  clock,
  prevRange,
  drawerPath = [],
  drawerSeq = 0,
  index = 0,
  toastTimer,
  watch;
const unit = () => (state.unit === "CNY" ? "¥" : "$");
const amount = (v) => v * (state.unit === "CNY" ? info?.prefs.fx || 6.8 : 1);
function money(v, precise = false) {
  const value = amount(v);
  return (
    unit() +
    fmt(
      value,
      value !== 0 && Math.abs(value) < 0.01
        ? precise
          ? 8
          : 6
        : precise
          ? 5
          : 2,
    )
  );
}
// 积分精度可达百万分之一，尤其是 Qoder，不能用货币格式舍入成 0。
const points = (v) =>
  v == null
    ? "—"
    : Number(v).toLocaleString("en-US", { maximumFractionDigits: 6 });
const creditLabels = {
  credits: "WorkBuddy",
  qoder_credits: "Qoder",
  trae_credits: "TRAE",
};
const creditPairs = (r) =>
  Object.entries(creditLabels)
    .filter(([key]) => r[key] != null)
    .map(([key, label]) => [label + " 积分", points(r[key]) + " · 单独计量"]);
const creditOnly = (r) =>
  r.unmetered > 0 && r.unmetered === r.requests && !r.tokens && !r.priced;
const cost = (r) =>
  creditOnly(r)
    ? "仅积分"
    : r.unknown && r.unknown === r.tokens && !r.priced
      ? "未定价"
      : money(r.usd) + (r.unknown ? " *" : "");
const metric = (v, key = state.metric) =>
  key === "usd" ? money(v) : compact(v);
const query = (obj) =>
  new URLSearchParams(
    Object.entries(obj).filter(([, v]) => v != null && v !== ""),
  ).toString();
const range = () => ({ from: state.from, to: state.to, ...state.filter });
function toast(text) {
  clearTimeout(toastTimer);
  $("toast").textContent = text;
  $("toast").className = "on";
  toastTimer = setTimeout(() => ($("toast").className = ""), 3400);
}
async function api(url, data) {
  const r = await fetch("/api/" + url, {
    method: data ? "POST" : "GET",
    headers: {
      "X-Agent-Usage": "dashboard",
      "Content-Type": "application/json",
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  const value = await r.json();
  if (!r.ok) throw Error(value.error || "请求失败");
  return value;
}
const isReport = () => !["quota", "source", "settings"].includes(state.page);
const empty = (heading, detail, button = true) =>
  `<div class="empty"><strong>${esc(heading)}</strong>${esc(detail)}<br>${button ? btn("nav", "接入数据源", "", "primary", "source") : ""}</div>`;
const nav = () => {
  $("navigation").innerHTML = Object.entries(pages)
    .map(
      ([k, v], i) =>
        (["工作空间", null, null, null, null, "数据分析", null, "管理"][i]
          ? `<small>${["工作空间", null, null, null, null, "数据分析", null, "管理"][i]}</small>`
          : "") + btn("nav", icon(k) + v, "", state.page === k ? "on" : "", k),
    )
    .join("");
};
function theme(mode = localStorage.appearance || "system") {
  localStorage.appearance = mode;
  document.documentElement.dataset.theme =
    mode === "system"
      ? matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light"
      : mode;
}
theme();
matchMedia("(prefers-color-scheme: dark)").onchange = () => theme();
$("menu").innerHTML = icon("menu");
document.querySelector("[data-do=theme]").innerHTML = icon("moon");
function chrome() {
  nav();
  $("heading").textContent = pages[state.page];
  $("subtitle").textContent = isReport()
    ? state.from.replaceAll("-", ".") +
      "  –  " +
      state.to.replaceAll("-", ".") +
      "   ·   " +
      (doc ? n(doc.summary.requests) + " 条用量记录" : "正在读取")
    : {
        source: "数据源、API 与客户端插件",
        quota: "账户快照与当月预算 · 独立于报表日期",
        settings: "外观、币种与模型价格",
      }[state.page];
  $("clock").textContent = info?.busy
    ? "正在同步…"
    : info?.at
      ? "上次扫描 " + dateTime(info.at).slice(-5)
      : "本机运行";
  document.querySelector(".lamp").classList.toggle("busy", !!info?.busy);
  $("toolbar").innerHTML =
    (isReport()
      ? seg(
          "period",
          { 1: "今天", 7: "7 天", 30: "30 天", month: "本月", all: "全部" },
          state.period,
        ) + btn("calendar", icon("calendar"), "自定义日期", "box square")
      : "") +
    (state.page === "settings"
      ? ""
      : btn(
          "refresh",
          icon("refresh") + (state.page === "quota" ? "查询账户" : ""),
          state.page === "quota" ? "查询已配置的账户" : "刷新数据",
          state.page === "quota" ? "box" : "box square",
        )) +
    (isReport()
      ? btn("export", icon("down"), "导出当前表格 CSV", "box square")
      : "");
  $("filters").innerHTML =
    (prevRange && isReport()
      ? btn("backRange", icon("left") + "返回原时段", "", "box")
      : "") +
    (isReport()
      ? Object.entries(state.filter)
          .map(([k, v]) =>
            btn(
              "unfilter",
              esc((dims[k] || "小时") + " · " + nameOf(v, k)) + icon("close"),
              "移除筛选",
              "pill",
              k,
            ),
          )
          .join("")
      : "");
}
async function load(force = false) {
  const seq = ++request;
  stop();
  clearTimeout(watch);
  $("tooltip").hidden = true;
  if (force || !info) {
    [info, quotas] = await Promise.all([api("status"), api("quotas")]);
    if (seq !== request) return;
  }
  chrome();
  if (isReport()) {
    $("view").style.opacity = ".65";
    $("view").setAttribute("aria-busy", "true");
    const res = await api(
      "report?" +
        query({
          ...range(),
          dimension: state.dim,
          column: state.page === "pivot" ? state.column : null,
        }),
    );
    if (seq !== request) return;
    doc = res;
  }
  $("view").style.opacity = "";
  $("view").removeAttribute("aria-busy");
  chrome();
  render();
  if (info.busy) watch = setTimeout(() => load(true).catch(fail), 2200);
}
function fail(e) {
  $("view").style.opacity = "";
  $("view").innerHTML =
    `<section class="card">${empty("暂时无法加载", e.message, false)}${btn("refresh", "重试", "", "box")}</section>`;
}
function spark(values, color, key) {
  const max = Math.max(...values, 0.000001),
    step = 100 / Math.max(1, values.length - 1);
  const points = values.map((x, i) => [i * step, 28 - (x / max) * 25]),
    d = curve(points);
  return `<svg class="spark" viewBox="0 0 100 31" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="sp${key}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".19"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><path d="${d} L100 31H0Z" fill="url(#sp${key})"/><path d="${d}" stroke="${color}" fill="none" stroke-width="1.75" vector-effect="non-scaling-stroke"/></svg>`;
}
function stats(data, inside = false) {
  const r = data.summary;
  const values = [
    [
      "dollar",
      "费用合计",
      cost(r),
      r.priced
        ? r.estimated
          ? "含上报与估算"
          : "由数据源上报"
        : creditOnly(r)
          ? "未提供 Token 或现金费用"
          : "API 等价估算 · " + state.unit,
      "usd",
    ],
    [
      "token",
      "Token 总量",
      creditOnly(r) ? "未提供" : compact(r.tokens),
      r.unmetered
        ? n(r.unmetered) + " 条记录缺少 Token"
        : "输出 " + compact(r.out) + " · 推理 " + compact(r.reason),
      "tokens",
    ],
    [
      "session",
      "活跃会话",
      n(r.sessions),
      n(r.modelCount) +
        " 个模型 · " +
        n(data.groups.project.length) +
        " 个项目",
      "sessions",
    ],
    [
      "cache",
      "缓存命中率",
      pct(r.hit),
      "读取 " + compact(r.cache) + " Token",
      "hit",
    ],
  ];
  return `<div class="stats">${values
    .map(
      ([i, label, val, sub, k], j) =>
        `<section class="card stat" title="${esc(k === "usd" ? money(r.usd, true) : k === "tokens" ? n(r.tokens) : sub)}"><div class="label"><span class="ico" style="--c:${palette[j]}">${icon(i)}</span>${label}</div>${
          inside
            ? ""
            : spark(
                data.trend.map((a) => a[k] || 0),
                palette[j],
                j,
              )
        }<div class="value">${val}</div><small>${esc(sub)}</small></section>`,
    )
    .join("")}</div>`;
}
// 每段使用水平切线的三阶曲线连接实际采样点，不产生超出相邻极值的峰。
function curve(pts) {
  return pts
    .map(([x, y], i) =>
      i
        ? `C${(pts[i - 1][0] + x) / 2},${pts[i - 1][1]} ${(pts[i - 1][0] + x) / 2},${y} ${x},${y}`
        : `M${x},${y}`,
    )
    .join(" ");
}
const dot = (c) => `<i class="dot" style="--c:${c}"></i>`;
const meter = (v, c) =>
  `<div class="meter" style="--w:${Math.max(0, Math.min(v * 100, 100))}%;--c:${c}"><i></i></div>`;
const lineTick = (t) =>
  doc.grain === "hour"
    ? t + ":00"
    : doc.grain === "month"
      ? t
      : t.slice(5).replace("-", "/");
function graph() {
  return `<section class="card graph"><div class="cardhead"><h2>消耗趋势</h2><div class="controls">${seg("metric", { usd: "费用", tokens: "Token", requests: "记录" }, state.metric)}${seg("style", { line: icon("line"), bars: icon("bars") }, state.style)}</div></div><div id="chart" class="chart"></div><div class="legend" id="legend"></div></section>`;
}
const partVal = (v, key = state.metric) =>
  key === "usd" ? v[1] / 1e9 : key === "tokens" ? v[2] : v[3];
function draw() {
  if (!$("chart") || !doc) return;
  const a = doc.trend,
    wide = $("chart").clientWidth || 570,
    w = Math.max(275, wide),
    l = w < 380 ? 43 : 57,
    top = 15,
    base = 204;
  const values = a.map((r) => r[state.metric]),
    peak = Math.max(0.0001, ...values),
    p = 10 ** Math.floor(Math.log10(peak));
  const max = (Math.ceil((peak / p) * 2) * p) / 2,
    step = (w - l - 6) / Math.max(a.length, 1);
  const y = (v) => base - ((base - top) * v) / max,
    x = (i) => l + step * (i + 0.5),
    ticks = Math.max(1, Math.ceil(a.length / Math.floor((w - l) / 55)));
  let lines = "",
    marks = "",
    hit = "";
  const ordered = doc.groups[state.dim]
    .slice()
    .sort((a, b) => b[state.metric] - a[state.metric])
    .map((r) => r.key);
  const color = (k) => palette[Math.min(5, Math.max(0, ordered.indexOf(k)))];
  for (let i = 0; i < 5; i++) {
    const m = (i * max) / 4,
      yy = y(m);
    lines += `<path d="M${l} ${yy}H${w - 5}" stroke="var(--line)" stroke-dasharray="${i ? "3 4" : "none"}"/><text x="${l - 8}" y="${yy + 4}" text-anchor="end">${state.metric === "usd" ? unit() + compact(amount(m)) : compact(m)}</text>`;
  }
  a.forEach((t, i) => {
    if (i % ticks === 0)
      lines += `<text x="${Math.min(w - 21, Math.max(l + 11, x(i)))}" y="225" text-anchor="middle">${lineTick(t.key)}</text>`;
    hit += `<rect class="hit" x="${l + i * step}" y="0" width="${step}" height="229" tabindex="0" role="button" aria-label="${t.key} ${metric(values[i])}" data-point="${i}" data-do="point"/>`;
    if (state.style === "bars") {
      const width = Math.min(48, step * 0.7);
      let v = 0;
      const parts = [...t.parts].sort(
        (a, b) => ordered.indexOf(a[0]) - ordered.indexOf(b[0]),
      );
      marks += `<g class="column"><clipPath id="c${i}"><rect x="${x(i) - width / 2}" y="${y(values[i])}" width="${width}" height="${Math.max(0, base - y(values[i]))}" rx="4"/></clipPath><g clip-path="url(#c${i})">`;
      for (const entry of parts) {
        const v0 = v;
        v += partVal(entry);
        marks += `<rect x="${x(i) - width / 2}" y="${y(v)}" width="${width}" height="${Math.max(0, y(v0) - y(v))}" fill="${color(entry[0])}"/>`;
      }
      marks += "</g></g>";
    }
  });
  if (state.style === "line") {
    const pts = values.map((v, i) => [x(i), y(v)]),
      d = curve(pts);
    marks =
      `<defs><linearGradient id="fade" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#1677ff" stop-opacity=".22"/><stop offset="1" stop-color="#1677ff" stop-opacity=".01"/></linearGradient></defs><path d="${d} L${x(a.length - 1)} ${base}H${x(0)}Z" fill="url(#fade)"/><path class="draw" pathLength="1" d="${d}" fill="none" stroke="#1677ff" stroke-width="2.8" stroke-linejoin="round"/>` +
      pts
        .map(([xx, yy], i) =>
          a.length <= 14 || i === a.length - 1
            ? `<circle cx="${xx}" cy="${yy}" r="4.2" fill="var(--card)" stroke="#1677ff" stroke-width="2.5"/>`
            : "",
        )
        .join("");
  }
  $("chart").innerHTML =
    `<svg width="${w}" height="232" viewBox="0 0 ${w} 232" role="group" aria-label="消耗趋势">${lines + marks + hit}</svg>`;
  $("legend").innerHTML =
    state.style === "bars"
      ? ordered
          .slice(0, 5)
          .map(
            (k) => `<span>${dot(color(k))}${esc(nameOf(k, state.dim))}</span>`,
          )
          .join("") + (ordered.length > 5 ? dot(palette[5]) + "其他" : "")
      : `<span>${dot(palette[0])}${metrics[state.metric]}合计</span><span>${doc.grain === "hour" ? "按小时统计" : "点击日期查看明细"}</span>`;
}
function tooltip(rect, event) {
  const point = doc.trend[+rect.dataset.point],
    tip = $("tooltip");
  const parts = [...point.parts]
    .sort((a, b) => partVal(b) - partVal(a))
    .slice(0, 6);
  tip.innerHTML =
    `<div class="spread"><b>${esc(lineTick(point.key))}</b><b>${metric(point[state.metric])}</b></div>` +
    parts
      .map(
        (p) =>
          `<div class="spread"><span>${esc(nameOf(p[0], state.dim))}</span>${metric(partVal(p))}${p[4] ? " *" : ""}</div>`,
      )
      .join("");
  tip.hidden = false;
  const pos = rect.getBoundingClientRect();
  tip.style.left =
    Math.max(
      8,
      Math.min(
        innerWidth - tip.offsetWidth - 12,
        (event.clientX || pos.x) + 12,
      ),
    ) + "px";
  tip.style.top =
    Math.max(
      8,
      Math.min(
        innerHeight - tip.offsetHeight - 12,
        (event.clientY || pos.y) - tip.offsetHeight - 8,
      ),
    ) + "px";
}
const qval = (q, v) =>
  v == null ? "—" : n(v) + (q.unit === "%" ? "%" : " " + q.unit);
const expired = (q) => q.reset && q.reset * 1000 <= Date.now();
function quotaOverview() {
  const list = quotas.items.filter(
    (q) => !q.disabled && (q.remaining != null || q.used != null),
  );
  const q = list.find((v) => v.kind === "window" && !expired(v)) || list[0];
  const title = `<div class="cardhead"><h2>额度监测</h2>${btn("nav", "全部 " + icon("right"), "查看额度与账单", "link", "quota")}</div>`;
  if (!q)
    return `<section class="card quota">${title}${empty("尚未获取额度", "接入账户或设置月度预算。", false)}${btn("nav", "添加额度来源", "", "box", "source")}</section>`;
  const v = q.remaining ?? q.used,
    ratio = q.limit ? Math.min(100, Math.max(0, (v / q.limit) * 100)) : null;
  const c = expired(q)
    ? "#9196a3"
    : ratio != null && ratio < 15
      ? "#ff8a31"
      : "#18b895";
  return `<section class="card quota">${title}<div class="ring"><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="51" fill="none" stroke="var(--track)" stroke-width="9"/><circle cx="60" cy="60" r="51" fill="none" stroke="${c}" stroke-linecap="round" stroke-width="9" pathLength="100" stroke-dasharray="${ratio ?? 0} 100"/></svg><div><strong>${expired(q) ? "已过期" : q.unit === "%" ? qval(q, v) : compact(v)}</strong><small>${q.remaining != null ? "可用额度" : "累计费用"}${q.unit === "%" ? "" : " · " + esc(q.unit)}</small></div></div><div class="spread"><b>${esc(q.name)}</b><span class="pill ${expired(q) ? "warn" : "ok"}">${expired(q) ? "等待更新" : q.used != null ? "已用 " + esc(qval(q, q.used)) : "余额"}</span></div><div class="spread sub"><span>${q.reset ? "重置时间" : "更新时间"}</span><span>${dateTime(q.reset || q.at)}</span></div></section>`;
}
const findColor = (key, dim = state.dim) =>
  palette[
    Math.max(
      0,
      doc.groups[dim].findIndex((r) => r.key === key),
    ) % palette.length
  ];
const rowName = (r, dim) =>
  `<div class="rowname" title="${esc(dim === "session" ? r.sid : r.key)}">${dot(findColor(r.key, dim))}${esc(nameOf(r.key, dim))}</div>${dim === "project" ? `<small title="${esc(r.key)}">${esc(r.key)}</small>` : dim === "session" ? `<small>${esc(last(r.project))} · ${dateTime(r.last)}</small>` : ""}`;
const cols = {
  key: "名称",
  requests: "记录数",
  sessions: "会话",
  tokens: "Token 总量",
  hit: "缓存命中",
  usd: "费用",
  credits: "WorkBuddy 积分",
  qoder_credits: "Qoder 积分",
  trae_credits: "TRAE 积分",
  share: "费用占比",
  last: "最后使用",
};
function orderedRows() {
  const key = state.sort;
  const rows = doc.groups[state.dim].filter((r) =>
    (r.key + " " + (r.project || ""))
      .toLowerCase()
      .includes(state.search.trim().toLowerCase()),
  );
  return rows.sort(
    (a, b) =>
      (state.desc ? -1 : 1) *
      (key === "key"
        ? nameOf(a.key, state.dim).localeCompare(
            nameOf(b.key, state.dim),
            "zh-CN",
          )
        : (a[key] || 0) - (b[key] || 0)),
  );
}
function pricingCoverage() {
  if (state.page !== "model" || state.dim !== "model") return "";
  const models = [...doc.groups.model].sort(
    (a, b) => b.unknown - a.unknown || b.tokens - a.tokens,
  );
  const r = doc.summary;
  const ratio = r.tokens ? (r.tokens - r.unknown) / r.tokens : null;
  return `<section class="card cnArea"><div class="cardhead flexible"><h2>模型定价明细</h2><span class="pill ${r.unknown ? "warn" : "ok"}">${ratio == null ? "无 Token 计量" : "已计价 " + pct(ratio)}</span></div>
    <p class="sub">${r.unknown ? n(r.unknown) + " Token 暂无完整报价，已从费用小计中排除。" : "参考费用按模型公开单价估算。"}免费档保留平台积分记录，同型号 API 价格仅供比较。${r.unmetered ? n(r.unmetered) + " 条记录缺少 Token，未参与计价覆盖率计算。" : ""}</p>
    <div class="priceAudit">${models
      .map(
        (m) => `<div class="item"><div><b>${esc(m.key)}</b>
       <small>${(doc.quotes?.[m.key] || []).map(([src, id]) => esc(src + (id !== m.key ? " · " + id : ""))).join(" / ") || "仅记录平台积分"}</small></div>
       <div class="controls"><span>${m.unknown ? n(m.unknown) + " Token 缺价" : cost(m)}</span>${!creditOnly(m) ? btn("auditPrice", m.unknown ? "补单价" : "查报价", "查看 " + m.key + " 价格", "box", m.key) : ""}</div></div>`,
      )
      .join("")}</div></section>`;
}

function tableBox() {
  const dim = state.dim,
    sub =
      state.page === "overview"
        ? ["model", "project", "session", "agent", "provider"]
        : state.page === "model"
          ? ["model", "provider", "agent", "role", "mode"]
          : [];
  return `<section class="card tablecard"><div class="cardhead"><div class="flex"><h2>${state.page === "overview" ? "用量明细" : dims[dim] + "明细"}</h2><span class="pill">${doc.groups[dim].length}</span></div><div class="controls">${sub.length ? seg("dimension", Object.fromEntries(sub.map((k) => [k, dims[k]])), state.dim) : ""}<label class="search">${icon("search")}<input id="find" type="search" placeholder="搜索${dims[dim]}" aria-label="搜索${dims[dim]}" value="${esc(state.search)}"></label></div></div><div id="table"></div></section>`;
}
function drawTable() {
  const dim = state.dim;
  tableData = orderedRows();
  const per = 12,
    pages = Math.max(1, Math.ceil(tableData.length / per));
  state.pageNo = Math.max(0, Math.min(state.pageNo, pages - 1));
  const start = state.pageNo * per;
  const headers = Object.keys(cols)
    .filter((k) => !(k in creditLabels) || doc.summary[k] != null)
    .filter((k) => k !== "sessions" || dim !== "session")
    .filter(
      (k) => k !== "last" || dim === "session" || state.page === "project",
    );
  $("table").innerHTML = tableData.length
    ? `<div class="hscroll"><table><thead><tr>${headers.map((k) => `<th>${k === "share" ? cols[k] : btn("sort", (k === "key" ? dims[dim] : cols[k]) + (k === state.sort ? icon(state.desc ? "sort" : "up") : ""), "排序", "", "" + k)}</th>`).join("")}</tr></thead><tbody>` +
      tableData
        .slice(start, start + per)
        .map((r, i) => {
          const pctg = doc.summary.usd ? r.usd / doc.summary.usd : 0;
          const cells = {
            key: rowName(r, dim),
            requests: n(r.requests),
            sessions: n(r.sessions),
            tokens: creditOnly(r)
              ? "未提供"
              : `<span title="${n(r.tokens)}">${compact(r.tokens)}${r.unmetered ? " *" : ""}</span>`,
            hit: pct(r.hit),
            credits: points(r.credits),
            qoder_credits: points(r.qoder_credits),
            trae_credits: points(r.trae_credits),
            usd: `<strong title="${money(r.usd, true)}">${cost(r)}</strong>`,
            share: `<div class="share">${meter(pctg, findColor(r.key))}<span>${doc.summary.usd ? pct(pctg) : "—"}</span></div>`,
            last: dateTime(r.last),
          };
          return `<tr tabindex="0" data-do="row" data-value="${start + i}">${headers.map((k) => `<td>${cells[k]}</td>`).join("")}</tr>`;
        })
        .join("") +
      `</tbody></table></div><div class="pager"><span>共 ${n(tableData.length)} 项 · 点击任意行查看明细</span>${btn("page", icon("left"), "上一页", "plain", "-1")}${state.pageNo + 1} / ${pages}${btn("page", icon("right"), "下一页", "plain", "1")}</div>`
    : empty("没有匹配的记录", "试试其他关键词。", false);
}
function analysis() {
  const r = doc.summary;
  const facts = `<div class="notice">含数据源上报 ${money(r.reported / 1e9)}（${n(r.priced)} 条）与本地估算 ${money(r.estimated / 1e9)}。${r.unknown ? `另有 <b>${n(r.unknown)} Token 未计价</b>，* 表示已知小计。${btn("nav", "补充单价", "", "link", "settings")}` : "合计仅用于分析，实际扣费以供应商账单为准。"}</div>`;
  return (
    stats(doc) +
    (state.page === "overview"
      ? `<div class="split">${graph()}${quotaOverview()}</div>`
      : "") +
    tableBox() +
    facts
  );
}
const pairList = (rows) =>
  `<dl>${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`;
function pivotData() {
  const { dim, column, metric: key } = state;
  const a = doc.groups[dim],
    b = doc.groups[column],
    cells = new Map();
  for (const [row, col, ...v] of doc.matrix) {
    if (!cells.has(row)) cells.set(row, new Map());
    cells.get(row).set(col, v);
  }
  const value = (x) =>
    key === "usd" ? x[0] / 1e9 : key === "tokens" ? x[1] : x[2];
  return {
    a,
    b,
    cell: (row, col) => {
      const entry = cells.get(row)?.get(col);
      return entry ? [value(entry), entry[3]] : null;
    },
  };
}
function pivot() {
  const { a, b, cell } = pivotData(),
    key = state.metric;
  const visible = b.slice(0, 40),
    top = Math.max(...a.map((r) => r[key]), 0.00001);
  return `<section class="card tablecard"><div class="cardhead"><div class="controls">行 ${select("rowDim", dims, state.dim, "行维度")} 列 ${select("columnDim", dims, state.column, "列维度")}</div>${seg("metric", metrics, key)}</div><div class="hscroll" style="max-height:65vh"><table><thead><tr><th>${dims[state.dim]} / ${dims[state.column]}</th>${visible.map((r) => `<th title="${esc(r.key)}">${esc(nameOf(r.key, state.column))}</th>`).join("")}<th>合计</th></tr></thead><tbody>${a
    .slice(0, 250)
    .map(
      (r, i) =>
        `<tr><td>${rowName(r, state.dim)}</td>${visible
          .map((c, j) => {
            const v = cell(r.key, c.key);
            return v
              ? `<td style="background:rgba(38,133,255,${0.025 + (v[0] / top) * 0.26})">${btn("cell", metric(v[0]) + (key === "usd" && v[1] ? " *" : ""), "查看交叉明细", "", i + "," + j)}</td>`
              : "<td>—</td>";
          })
          .join(
            "",
          )}<td><b>${key === "usd" ? cost(r) : metric(r[key])}</b></td></tr>`,
    )
    .join(
      "",
    )}<tr><td><b>合计</b></td>${[...visible, doc.summary].map((r) => `<td><b>${key === "usd" ? cost(r) : metric(r[key])}</b></td>`).join("")}</tr></tbody></table></div></section><div class="notice">点击数据格可查看两项条件交叉筛选后的明细。— 表示没有记录，* 表示含未定价 Token。${a.length > 250 || b.length > 40 ? "当前仅展示前 250 行 × 40 列，合计和 CSV 含完整数据。" : ""}</div>`;
}
// 固定每条记录的节点，更新 transform 和条形宽度即可连续播放，暂停和拖动使用同一组累计值。
function race() {
  const totals = new Map();
  frames = doc.trend.map((t) => {
    for (const p of t.parts) {
      const prev = totals.get(p[0]) || [0, 0];
      totals.set(p[0], [prev[0] + partVal(p), prev[1] + p[4]]);
    }
    return {
      date: t.key,
      rank: [...totals].sort((a, b) => b[1][0] - a[1][0]).slice(0, 10),
    };
  });
  index = Math.max(frames.length - 1, 0);
  return `<section class="card"><div class="cardhead"><div><h2>累计${metrics[state.metric]}排行</h2><small>按${doc.grain === "hour" ? "小时" : doc.grain === "month" ? "月" : "天"}回放 · 前 10 项</small></div><div class="controls">${select("rowDim", dims, state.dim, "排名维度")}${seg("metric", metrics, state.metric)}</div></div><div class="spread"><div id="moment"></div>${select("speed", { 0.5: "0.5×", 1: "1×", 2: "2×", 4: "4×" }, String(state.speed), "播放速度")}</div><div class="race" id="chartRace"></div><div class="flex">${btn("play", icon("play") + " 播放", "播放或暂停", "primary")}<input type="range" id="scrub" aria-label="回放进度" min="0" max="${index}" value="${index}">${btn("replay", "从头开始", "", "box")}</div></section><div class="notice">每一帧从所选时段第一天起累计。拖动进度条可逐段查看，点击排行可查看该时段总明细。* 表示部分用量未定价。</div>`;
}
function frame() {
  const box = $("chartRace");
  if (!box || !frames[index]) return;
  const f = frames[index];
  $("moment").textContent =
    doc.grain === "hour" ? doc.from + " · " + f.date + ":00" : f.date;
  $("scrub").value = index;
  const entries = doc.groups[state.dim],
    max = f.rank[0]?.[1][0] || 1;
  box.style.height = Math.max(1, f.rank.length) * 42 + "px";
  for (const ch of [...box.children]) {
    if (!f.rank.some(([k]) => k === ch._key)) {
      ch.style.opacity = 0;
      ch.style.pointerEvents = "none";
    }
  }
  f.rank.forEach(([key, [v, missing]], i) => {
    const id = entries.findIndex((a) => a.key === key);
    let el = $("rank" + id);
    if (!el) {
      el = document.createElement("div");
      el.id = "rank" + id;
      el._key = key;
      el.className = "racer";
      el.innerHTML = `<button class="ellipsis" data-do="rank" data-value="${id}" title="${esc(nameOf(key, state.dim))}">${esc(nameOf(key, state.dim))}</button><div><div class="bar" style="--c:${palette[id % palette.length]};width:0"></div></div><b></b>`;
      box.append(el);
    }
    el.style.opacity = 1;
    el.style.pointerEvents = "";
    el.style.transform = `translateY(${i * 42}px)`;
    el.querySelector(".bar").style.width = (100 * v) / max + "%";
    el.querySelector("b").textContent =
      metric(v) + (missing && state.metric === "usd" ? " *" : "");
  });
}
function stop() {
  clearInterval(clock);
  clock = null;
  const el = document.querySelector("[data-do=play]");
  if (el) el.innerHTML = icon("play") + " 播放";
}
function play() {
  if (clock) {
    stop();
    return;
  }
  if (index >= frames.length - 1) index = 0;
  frame();
  document.querySelector("[data-do=play]").innerHTML = icon("pause") + " 暂停";
  clock = setInterval(() => {
    if (index < frames.length - 1) {
      index++;
      frame();
    }
    if (index === frames.length - 1) stop();
  }, 1250 / state.speed);
}
let quotaSearch = "",
  quotaType = "all";
// 状态行独立写入账本。停留在额度页时只轮询本机快照，不额外访问供应商。
setInterval(async () => {
  if (state.page !== "quota" || document.hidden) return;
  try {
    const next = await api("quotas");
    if (state.page !== "quota" || !$("quotaCards")) return;
    quotas = next;
    $("quotaCards").innerHTML = quotaCards();
    if ($("providerLines")) $("providerLines").innerHTML = providerRows();
  } catch {
    /* 服务重启期间保留最后一次成功的画面。 */
  }
}, 30000);
// 只凭服务器给出的重置时刻倒计时。过期后保留采样值，等待供应商再次确认。
function countdown(at) {
  const left = Math.ceil(at - Date.now() / 1000);
  if (left <= 0) return "已到期 · 等待刷新";
  const h = Math.floor(left / 3600);
  const clock = [h % 24, Math.floor(left / 60) % 60, left % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
  return (h >= 24 ? Math.floor(h / 24) + " 天 " : "") + clock;
}
function quotaCards() {
  const filtered = quotas.items.filter(
    (q) =>
      (quotaType === "all" ||
        (quotaType === "other" ? !q.source : q.source === quotaType)) &&
      ([q.name, q.source, q.group, q.bucket, ...(q.models || [])]
        .join(" ")
        .toLowerCase()
        .includes(quotaSearch.toLowerCase().trim()) ||
        (q.shared &&
          !q.models?.length &&
          ((q.bucket?.startsWith("gemini-") && /^gemini-/i.test(quotaSearch)) ||
            (q.bucket?.startsWith("3p-") &&
              /^(claude|gpt)-/i.test(quotaSearch))))),
  );
  return (
    filtered
      .map((q) => {
        const v = q.remaining ?? q.used,
          old = expired(q),
          missing = q.disabled || v == null;
        const ratio = q.limit && !missing ? v / q.limit : null;
        const color =
          old || missing
            ? "var(--quiet)"
            : q.remaining == null
              ? "var(--blue)"
              : ratio != null && ratio < 0.2
                ? "#ed8740"
                : "#19ad8b";
        const tag = q.disabled
          ? "暂不可用"
          : old
            ? "已过重置时间"
            : q.shared
              ? "共享额度"
              : q.source === "Gemini CLI"
                ? "模型额度"
                : {
                    balance: "可用余额",
                    window: "周期额度",
                    cost: "账单费用",
                    budget: "本地预算",
                  }[q.kind];
        const rows = [
          ...(q.models?.length && q.shared
            ? [["适用模型", q.models.join("、")]]
            : []),
          ...(q.amount != null
            ? [["剩余数量", n(q.amount) + " " + q.amount_unit]]
            : []),
          ...(q.limit != null && !missing
            ? [["已用 / 总额", qval(q, q.used) + " / " + qval(q, q.limit)]]
            : []),
          ...(q.kind === "window"
            ? [
                [
                  "重置时间",
                  q.reset
                    ? new Date(q.reset * 1000).toLocaleString("zh-CN", {
                        hour12: false,
                      })
                    : "来源未提供",
                ],
              ]
            : []),
          ["采样时间", dateTime(q.at)],
        ];
        return `<section class="card quota-card" style="--accent:${color}"><div class="spread"><h2>${esc(q.name)}</h2><span class="pill ${old ? "warn" : ""}">${tag}</span></div>
    <span class="quantity">${esc(missing ? "—" : qval(q, v))}<small>${missing ? "暂无数值" : old ? "上次记录 · 当前值未知" : q.remaining != null ? "剩余" : "已使用"}</small></span>
    ${ratio != null ? meter(ratio, color) : ""}
    ${q.reset ? `<div class="resetline"><span>距重置</span><b data-reset="${q.reset}">${countdown(q.reset)}</b></div>` : ""}
    ${pairList(rows)}<small>${esc(q.note || q.bucket || "")}</small></section>`;
      })
      .join("") ||
    `<div class="card">${empty("没有匹配的额度", quotaSearch ? "可尝试模型系列、供应商或窗口名称。" : "登录对应客户端后查询账户，也可导入官方额度快照。")}</div>`
  );
}
// 只录入用户从控制台看到的数字，快照名称和来源与在线查询分开，防止相互覆盖。
const manualProviders = [
  "硅基流动",
  "阶跃星辰",
  "TRAE",
  "Qoder",
  "百炼 Token Plan",
  "火山方舟套餐",
  "百度智能云",
  "智谱",
  "MiniMax",
  "DeepSeek",
  "月之暗面",
  "腾讯云",
  "小米 MiMo",
  "其他平台",
];
function manualSnapshot() {
  const pick = (x) => Object.fromEntries(x.map((v) => [v, v]));
  popup(
    "记录控制台快照",
    `<p class="sub">适合没有公开余额接口或暂未配置凭据的平台。只填写控制台显示的数值，保存后标记为手动记录。</p>
  <label class="field">平台${select("manualName", pick(manualProviders), manualProviders[0], "快照平台")}</label>
  ${input("模型或套餐名称（可选）", "manualPlan", "", "text", 'maxlength="58" placeholder="例如 个人版 · 5 小时"')}
  <div class="pair">${input("可用余额 / 剩余额度", "manualLeft", "", "number", 'step="any"')}
    <label class="field">单位${select("manualUnit", pick(["CNY", "USD", "积分", "次", "Token", "%"]), "CNY", "余额单位")}</label></div>
  ${input("重置或到期时间（可选，按本机时间）", "manualReset", "", "datetime-local")}
  <p class="sub">保存时记录当前时间。同一平台、名称和单位再次保存会更新上一条手动快照。</p>
  ${btn("saveSnapshot", "保存快照", "", "primary")}<p id="manualResult" role="status"></p>`,
  );
}
function quotaPage() {
  return (
    (info.errors.length
      ? `<div class="notice">${esc(info.errors.join(" / "))}</div>`
      : "") +
    `<section class="card"><div class="cardhead flexible"><h2>模型与额度窗口</h2><div class="controls">
  ${select("quotaType", { all: "全部来源", ...Object.fromEntries([...new Set(["Gemini CLI", "Antigravity", "WorkBuddy", ...quotas.items.map((q) => q.source).filter(Boolean)])].map((k) => [k, k])), other: "其他账户" }, quotaType, "筛选额度来源")}
  <input id="quotaSearch" type="search" value="${esc(quotaSearch)}" aria-label="搜索额度" placeholder="搜索模型或额度组"></div></div>
  <small>相同额度池只展示一次。重置时间使用本机时区，已过期的快照需要重新查询。</small></section>
  <div class="card cnArea"><div class="cardhead"><h2>国内平台查询</h2><div class="controls">${btn("snapshot", icon("plus") + "记录快照", "", "box")}${btn("nav", "接入本机 Agent", "", "link", "source")}</div></div>
 <div class="cnGrid">${quotas.providers
   .filter((p) => p.id)
   .map(
     (
       p,
     ) => `<div class="cnService"><div><strong>${esc(p.name)}</strong><small>${esc(p.hint)}</small>${p.state === "查询失败" ? '<small class="pill warn">上次查询失败，保留历史记录</small>' : ""}</div>
 ${btn("cnQuery", p.connected ? "查询" : p.host ? "单次查询" : "配置", (p.host ? "查询" : "配置") + p.name, "box", p.id)}</div>`,
   )
   .join("")}</div>
 <small>单次查询仅保存余额或套餐快照。硅基流动、阶跃星辰、TRAE、Qoder 等可选择「记录快照」。</small></div>
 <div id="quotaCards" class="grid2">${quotaCards()}</div>
  <section class="card"><div class="cardhead"><h2>供应商查询</h2>${btn("nav", "设置月度预算", "", "link", "settings")}</div><div id="providerLines">${providerRows()}</div>
  <p class="sub">Antigravity 需登录官方 agy CLI。Gemini CLI 使用 Code Assist 项目和 OAuth 访问令牌。完成设置后点击「查询账户」。可在接入中心导入官方 JSON，或用状态行采集额度。套餐共享额度无法拆成独立模型余额。</p></section>`
  );
}
setInterval(() => {
  if (state.page !== "quota") return;
  for (const el of document.querySelectorAll("[data-reset]")) {
    const val = countdown(Number(el.dataset.reset));
    if (val.startsWith("已到期") && !el.textContent.startsWith("已到期")) {
      $("quotaCards").innerHTML = quotaCards();
      break;
    }
    el.textContent = val;
  }
}, 1000);
function providerRows() {
  return quotas.providers
    .filter((p) => !p.id)
    .map(
      (p) =>
        `<div class="item"><div><b>${esc(p.name)}</b><small>${esc(p.variable)}</small></div><span class="pill ${p.connected ? (["查询失败", "待登录"].includes(p.state) ? "warn" : "ok") : ""}">${p.connected ? p.state || "已配置" : "未配置"}</span></div>`,
    )
    .join("");
}
const desktopGuides = {
  trae: [
    "TRAE",
    "IDE 数据库、CLI 和明细导出",
    "支持未加密的 database.db、CLI 的 rollout 或 traces，以及含会话标识和用量的 JSON、CSV。客户端数据库不可读时，请从用量页导出带输入与输出的明细。",
  ],
  qoder: [
    "Qoder",
    "国内版、国际版与 IDE",
    "自动读取 projects 会话和 IDE 的 local.db。有些模型只提供 Credits，工作台保留真实积分和会话。也可放入 JSONL 或明细 CSV。",
  ],
  cherry: [
    "Cherry Studio",
    "内置聊天、Agent 和旧版备份",
    "自动读取 Data 下的 cherrystudio.sqlite 和 Agent 会话。可放入旧版话题 JSON 或包含 data.json 的 ZIP。备份可能包含密钥，务必只放在自己的电脑上，导入后移走副本。",
  ],
  iflow: [
    "iFlow CLI",
    "历史会话用量",
    "读取本机 projects 下带计量信息的助手消息或 JSONL。没有用量字段的聊天记录不会生成虚构的消耗。",
  ],
};
function sourcePage() {
  const names = {
    codex: "Codex",
    claude: "Claude Code",
    gemini: "Gemini CLI",
    openclaw: "OpenClaw",
    antigravity: "Antigravity",
    agy: "Antigravity CLI",
    opencode: "OpenCode",
    pi: "Pi",
    cline: "Cline",
    roo: "Roo Code",
    kilo: "Kilo Code",
    inbox: "第三方导入 / Cursor CSV",
    dsh: "DeepSeek Harness",
    workbuddy: "WorkBuddy",
    codebuddy: "CodeBuddy",
    qwen: "Qwen Code",
    kimi: "Kimi CLI",
    kimi_code: "Kimi Code",
  };
  const active = info.sources.filter(
    (s) =>
      s.files > 0 &&
      ["dsh", "workbuddy", "codebuddy", "kimi", "kimi_code", "qwen"].includes(
        s.source,
      ),
  );
  Object.entries(desktopGuides).forEach(([k, guide]) => {
    names[k] = guide[0];
  });
  const desktopCards = Object.entries(desktopGuides)
    .map(([key, [label, hint]]) => {
      const s = info.sources.find((v) => v.source === key);
      const status =
        s?.note ||
        (s?.records
          ? n(s.records) +
            " 条记录" +
            (s.unmetered ? " · " + n(s.unmetered) + " 条仅积分" : "")
          : s
            ? "未发现可用记录"
            : "已停用");
      return `<article class="nativeAgent"><div class="spread"><strong>${label}</strong><span class="pill ${s?.note ? "warn" : s?.records ? "ok" : ""}">${s?.note ? "请检查" : s?.records ? "已接入" : "待接入"}</span></div>
      <small>${hint}</small><p>${esc(status)}</p>
      <div class="controls">${btn("nativeGuide", "接入说明", label + " 接入说明", "box", key)}${s?.records ? btn("cnAgent", "查用量", "查" + label + "用量", "primary", label) : ""}</div></article>`;
    })
    .join("");
  return `<section class="card"><div class="cardhead"><h2>国内 Agent</h2>${btn("nav", "查余额与套餐", "", "link", "quota")}</div>
  <div class="nativeGrid">${desktopCards}</div>
  <div class="cnGrid">${active.map((s) => `<div class="cnService"><div><strong>${esc(names[s.source])}</strong><small>${n(s.files)} 个会话文件 · 全部历史</small></div>${btn("cnAgent", "查用量", "查" + names[s.source] + "用量", "box", names[s.source])}</div>`).join("")}</div>
  <small>同一平台的积分单独统计。工作台只记录可读取的计量信息，未提供的 Token 不参与估价。</small></section>
  <div class="grid2"><section class="card"><div class="cardhead"><h2>本机数据源</h2>${btn("refresh", "立即扫描", "", "link")}</div>${info.sources.map((s) => `<div class="item"><div><b>${names[s.source]}</b><small>${s.bridge ? "Codex Usage 只读账本 + 额度快照" : s.note ? esc(s.note) : s.records != null ? n(s.records) + " 条账本记录 · " + n(s.files) + " 个文件" : s.exists ? (s.index ? "索引 " + n(s.index.sessions) + " 个会话 · " : "") + n(s.files) + " 个日志文件 · 本轮新增 " + n(s.added) : "未发现本地日志目录"}${s.issues ? " · " + n(s.issues) + " 项异常" : ""}</small></div><span class="pill ${s.issues || s.note ? "warn" : s.records === 0 ? "" : s.exists || s.records || s.bridge ? "ok" : ""}">${s.note ? "请检查" : s.bridge || s.records ? "已连接" : s.records === 0 ? "待接入" : s.exists ? "本机采集" : "未接入"}</span></div>`).join("") || "正在扫描…"}<p class="sub">每 2 分钟检查本机变化。Antigravity 桌面索引只统计会话和步骤。Token 通过状态行、最终用量或 SDK 采集。</p></section>
 <section class="card"><div class="cardhead"><h2>接入 Agent 插件</h2>${btn("copy", icon("copy") + "复制配置", "", "link")}</div>${select("client", Object.fromEntries(Object.keys(info.plugin).map((k) => [k, k])), state.plugin, "选择客户端")}<pre id="snippet">${esc(info.plugin[state.plugin])}</pre><small>将配置合并到对应客户端的 MCP 设置中。重载客户端后，试试「用 agent_usage_dashboard 展示本周模型费用」。插件查询账本，采集另由日志或上报接口完成。</small></section></div>
 <section class="card"><div class="cardhead"><h2>第三方 API 与自建 Agent</h2>${btn("import", icon("plus") + "导入 JSON / JSONL", "", "primary")}<input id="upload" type="file" accept=".json,.jsonl"></div>
 <p>使用 Python 或 JavaScript 采集插件，也可通过本机 HTTP 接口上报用量。请求头使用 Bearer 写入令牌。只提交计量信息，勿包含对话正文、密钥或用户身份信息。</p>
 <pre>POST ${location.origin}/v1/events
${esc(JSON.stringify({ id: "req-001", agent: "Studio", provider: "My API", project: "Demo", session_id: "session-a", timestamp: new Date().toISOString(), model: "model-v1", usage: { input_tokens: 800, cached_input_tokens: 550, output_tokens: 110 }, cost_usd: 0.0028, latency_ms: 630 }, null, 2))}</pre>
 <p class="sub">可将 Cursor CSV 放在数据目录的 inbox 文件夹。OTLP/HTTP JSON 使用 /v1/traces，额度上报使用 /v1/quota。令牌保存在本机数据目录的 ingest.token，连接信息由 config.json 管理。</p><code>${esc(info.data_dir)}</code></section><section class="card"><h2>供应商接口</h2>${providerRows()}${btn("nav", "查看额度与账单 " + icon("right"), "", "link", "quota")}</section>`;
}
const input = (label, key, value, type = "number", extra = "") =>
  `<label class="field">${esc(label)}<input type="${type}" id="${key}" value="${esc(value)}" ${extra}></label>`;
function settings() {
  const prefs = info.prefs;
  return `<div class="grid2"><section class="card"><h2>显示与预算</h2><div class="item">外观${seg("appearance", { system: "自动", light: "浅色", dark: "深色" }, localStorage.appearance)}</div><div class="item">报表币种${seg("currency", { CNY: "¥ 人民币", USD: "$ 美元" }, state.unit)}</div>
 ${input("折算汇率 · 1 美元对应人民币", "fx", prefs.fx)}${input("月度预算 · 美元，0 表示关闭", "budget", prefs.budget)}${btn("save", "保存设置", "", "primary")}<p class="sub">汇率为手动设置。预算按本机自然月汇总，包含估算，所有 Agent 共用。</p></section>
 <section class="card"><h2>添加或调整单价</h2><p class="sub">每百万 Token 的美元单价。模型名精确匹配，手工单价作用于全部历史的估算部分。</p>${input("模型名称", "priceName", "", "text", 'list="models" placeholder="输入或选择模型"')}<datalist id="models">${[...new Set([...Object.keys(info.catalog), ...Object.keys(prefs.prices), ...(doc?.groups.model.map((r) => r.key) || [])])].map((k) => `<option value="${esc(k)}"></option>`).join("")}</datalist>
 <div class="pair">${["普通输入", "缓存读取", "缓存写入", "输出"].map((k, i) => input(k, "price" + i, "")).join("")}</div><div class="controls">${btn("savePrice", "保存单价", "", "primary")}${btn("resetPrice", "移除覆盖", "", "box")}</div></section></div>
 <section class="card tablecard"><div class="cardhead flexible"><h2>模型价格表</h2><div class="controls">
 <input id="priceSearch" type="search" aria-label="搜索模型单价" placeholder="搜索平台或模型" value="${esc(quoteTerm)}">${btn("syncPrices", "立即更新", "", "box")}</div></div>
 <div class="cnPicks">${["深度求索", "千问", "月之暗面", "智谱", "豆包", "混元", "MiniMax", "小米", "阶跃", "硅基流动"].map((k) => btn("cnPrice", k, "查找" + k + "模型价格", "box", k)).join("")}</div>
 <div class="priceSources">${info.price_status
   .map(
     (
       p,
     ) => `<div><div class="spread"><b>${esc(p.source)}</b><span class="pill ${p.error ? "warn" : p.success ? "ok" : ""}">${p.error ? "待重试" : p.success ? n(p.count) + " 条" : "待同步"}</span></div>
 <small>${p.success ? "最近成功 " + dateTime(p.success) : "每天自动检查"}${p.error ? " · " + esc(p.error) : ""}</small></div>`,
   )
   .join("")}</div>
 <p class="sub">单价按百万 Token 显示。主数值为美元，下方是按当前汇率折算的人民币。点击行编辑美元单价。上报费用优先，其次为手工单价、网站快照和内置参考价。缺价保留为空，网络中断时继续使用已保存的报价。</p>
 <div id="quoteList" aria-live="polite"></div></section>`;
}
let quoteTerm = "",
  quotePage = [],
  quoteOffset = 0,
  quoteSeq = 0,
  quoteTimer;
async function refreshPrices() {
  const seq = ++quoteSeq,
    result = await api(
      "prices?" + query({ q: quoteTerm, offset: quoteOffset }),
    );
  if (seq !== quoteSeq || !$("quoteList")) return;
  quotePage = result.items;
  const cells = (row) =>
    row
      .map(
        (x) =>
          `<td>${esc(x ?? "—")}${x == null ? "" : `<small class="cnMoney">¥${Number((x * info.prefs.fx).toFixed(6))}</small>`}</td>`,
      )
      .join("");
  $("quoteList").innerHTML =
    `<div class="hscroll"><table><thead><tr><th>模型名称</th><th>普通输入</th><th>缓存读取</th><th>缓存写入</th><th>输出</th><th>来源 / 版本</th></tr></thead><tbody>${quotePage
      .map(
        (r) =>
          `<tr data-do="price" tabindex="0" data-value="${esc(r.model)}"><td>${esc(r.model)}</td>${cells(r.price)}<td>${esc(r.source)} <small>${esc(r.day || "")}</small></td></tr>` +
          Object.entries(r.tiers || {})
            .map(
              ([threshold, tier]) =>
                `<tr class="tier"><td>输入 &gt; ${n(threshold)} Token</td>${cells(tier)}<td>长上下文</td></tr>`,
            )
            .join(""),
      )
      .join("")}</tbody></table></div>
 <div class="pager"><span>${result.total ? n(quoteOffset + 1) + " – " + n(quoteOffset + quotePage.length) + " / " + n(result.total) : "没有匹配的报价"}</span>
 ${quoteOffset ? btn("pricesPage", "上一页", "", "box", "-50") : ""}${quoteOffset + 50 < result.total ? btn("pricesPage", "下一页", "", "box", "50") : ""}</div>`;
}
function fillPrice(name) {
  $("priceName").value = name;
  const row =
    info.prefs.prices[name] ||
    quotePage.find((r) => r.model === name)?.price ||
    info.catalog[name];
  for (let i = 0; i < 4; i++) $("price" + i).value = row?.[i] ?? "";
}
function render() {
  stop();
  const v = $("view");
  if (!isReport()) {
    v.innerHTML = { quota: quotaPage, source: sourcePage, settings }[
      state.page
    ]();
    if (state.page === "settings")
      refreshPrices().catch((e) => toast(e.message));
    return;
  }
  if (!doc.summary.requests) {
    v.innerHTML = `<div class="card">${empty("这段时间没有记录", "可以调整时间范围、移除筛选或接入其他数据源。")}</div>`;
    return;
  }
  if (state.page === "pivot") v.innerHTML = pivot();
  else if (state.page === "race") {
    v.innerHTML = race();
    frame();
  } else {
    v.innerHTML = analysis() + pricingCoverage();
    drawTable();
    draw();
  }
}
function popup(title, body) {
  $("pop").innerHTML =
    `<div class="cardhead"><h2>${esc(title)}</h2>${btn("dismiss", icon("close"), "关闭", "plain")}</div>` +
    body;
  $("pop").showModal();
}
function openDetail(extra, title) {
  stop();
  const q = { ...(drawerPath.at(-1)?.q || range()), ...extra };
  drawerPath.push({ q, title, offset: 0 });
  return showDetail();
}
function detailTable(a, k) {
  return `<section class="card tablecard"><div class="cardhead"><h2>${dims[k]}分布</h2><small>${a.length} 项</small></div><div class="hscroll" style="max-height:285px"><table><thead><tr><th>${dims[k]}</th><th>记录</th><th>Token</th><th>缓存命中</th><th>费用</th></tr></thead><tbody>${a.map((r, i) => `<tr tabindex="0" data-do="drill" data-value="${k},${i}"><td>${rowName(r, k)}</td><td>${n(r.requests)}</td><td>${creditOnly(r) ? "未提供" : n(r.tokens)}</td><td>${pct(r.hit)}</td><td>${cost(r)}</td></tr>`).join("")}</tbody></table></div></section>`;
}
const dtop = () =>
  `<div class="top spread">${drawerPath.length > 1 ? btn("backDetail", icon("left") + "返回", "", "box") : "<b>用量详情</b>"}<div class="controls">${btn("applyDetail", "应用到报表", "", "box")}${btn("closeDetail", icon("close"), "关闭详情", "plain")}</div></div>`;
async function showDetail() {
  const seq = ++drawerSeq,
    d = $("drawer"),
    node = drawerPath.at(-1),
    q = node.q;
  d.innerHTML = dtop() + `<div class="waiting">正在计算…</div>`;
  if (!d.open) d.showModal();
  try {
    const [sub, events] = await Promise.all([
      node.sub || api("report?" + query(q)),
      api("events?" + query({ ...q, limit: 25, offset: node.offset })),
    ]);
    if (seq !== drawerSeq) return;
    node.sub = sub;
    node.events = events;
    const r = sub.summary;
    const comp = [
      ["普通输入", r.inp - r.cache - r.writing, r.cost_in],
      ["缓存读取", r.cache, r.cost_read],
      ["缓存写入", r.writing, r.cost_write],
      ["输出", r.out, r.cost_out],
    ];
    d.innerHTML =
      dtop() +
      `<div class="stack"><div><h2>${esc(node.title)}</h2><p class="sub" style="overflow-wrap:anywhere">${q.from} 至 ${q.to} · ${esc(
        Object.keys(dims)
          .filter((k) => q[k])
          .map((k) => (k === "session" ? nameOf(q[k], k) : q[k]))
          .join(" / "),
      )}</p></div>${stats(sub, true)}
 <section class="card"><div class="cardhead"><h2>Token 与费用构成</h2><span class="pill">${n(r.requests)} 条记录</span></div>${pairList(
   comp
     .map(([k, v, c]) => [
       k,
       n(v) +
         " Token  ·  " +
         (r.requests === r.priced ? "—" : money(c / 1e9, true)),
     ])
     .concat([
       ["推理（含在输出）", n(r.reason) + " Token"],
       [
         "数据源上报",
         money(r.reported / 1e9, true) + " · " + n(r.priced) + " 条",
       ],
       ["本地估算", money(r.estimated / 1e9, true)],
       ...creditPairs(r),
       ...(r.unmetered ? [["未提供 Token", n(r.unmetered) + " 条记录"]] : []),
       ["未定价 Token", n(r.unknown)],
       [
         "失败记录 / 平均延迟",
         n(r.failures) + " / " + (r.ms == null ? "未上报" : n(r.ms) + " ms"),
       ],
       ["起止时间", dateTime(r.first) + " — " + dateTime(r.last)],
     ]),
 )}<p class="sub">分项金额仅含已定价的估算记录，已上报的整笔费用独立列示。缓存读写已包含在输入中。</p></section>
 ${["model", "project", "session"]
   .filter((k) => !q[k] && (sub.groups[k].length > 1 || k === "session"))
   .map((k) => detailTable(sub.groups[k], k))
   .join("")}
 <section id="reqs" class="card tablecard"><div class="cardhead"><h2>逐条记录</h2><small>从新到旧 · 点行查看分项</small></div><div class="hscroll"><table><thead><tr><th>时间</th><th>模型</th><th>输入</th><th>缓存读</th><th>输出</th><th>费用</th></tr></thead><tbody>${events.items.map((t, i) => `<tr tabindex="0" data-do="request" data-value="${i}"><td>${dateTime(t.stamp)}</td><td>${esc(t.model)}</td><td>${t.unmetered ? "—" : n(t.inp)}</td><td>${t.unmetered ? "—" : n(t.cache)}</td><td>${t.unmetered ? "—" : n(t.out)}</td><td>${t.unmetered && t.reported == null ? "仅积分" : t.unknown && !t.usd ? "未计价" : money(t.usd, true) + (t.unknown ? " *" : "")}</td></tr>`).join("")}</tbody></table></div><div class="pager"><span>${node.offset + 1} – ${node.offset + events.items.length} / ${r.requests}</span>${node.offset ? btn("eventsPage", "上一页", "", "box", "-25") : ""}${events.more ? btn("eventsPage", "下一页", "", "box", "25") : ""}</div></section></div>`;
    d.scrollTop = node.offset ? $("reqs").offsetTop - 60 : 0;
  } catch (e) {
    d.innerHTML = dtop() + empty("无法加载明细", e.message, false);
  }
}
$("pop").addEventListener("close", () => {
  if ($("cnOnce")) $("cnOnce").value = "";
});
$("drawer").addEventListener("close", () => {
  drawerPath = [];
  drawerSeq++;
});
function promptRequest(t) {
  popup(
    "用量记录",
    pairList([
      ["采样时间", new Date(t.stamp * 1000).toLocaleString("zh-CN")],
      ["Agent / 平台", t.agent + " / " + t.provider],
      ["模型", t.model],
      ["会话", t.sid || "无"],
      ["角色 / 模式", t.role + " / " + t.mode],
      ["项目", t.project],
      ["普通输入", t.unmetered ? "未提供" : n(t.inp - t.cache - t.writing)],
      [
        "缓存读 / 写",
        t.unmetered ? "未提供" : n(t.cache) + " / " + n(t.writing),
      ],
      [
        "输出 / 其中推理",
        t.unmetered ? "未提供" : n(t.out) + " / " + n(t.reason),
      ],
      [
        t.reported == null ? "估算费用" : "上报费用",
        t.unmetered && t.reported == null
          ? "仅积分"
          : t.unknown && !t.usd
            ? "未计价"
            : money(t.usd, true),
      ],
      ["未计价 Token", n(t.unknown)],
      ...creditPairs(t),
      ...(t.reported_cny == null
        ? []
        : [
            [
              "原始人民币金额",
              "¥" +
                points(t.reported_cny) +
                " · 入账汇率 " +
                points(t.original_fx),
            ],
          ]),
      ...(t.price_model && t.price_model !== t.model && t.reported == null
        ? [["匹配的报价", t.price_model]]
        : []),
      [
        "计价来源",
        [
          t.price_source,
          t.reported == null ? t.price_day : "",
          t.reported == null && t.price_tier ? "输入 > " + n(t.price_tier) : "",
        ]
          .filter(Boolean)
          .join(" · "),
      ],
      ...(t.unit_price && t.reported == null
        ? [
            [
              "单价 · 输入 / 读 / 写 / 输出",
              t.unit_price.map((x) => x ?? "—").join(" / ") + " USD / 1M",
            ],
          ]
        : []),
      ...(t.session_estimate
        ? [
            [
              "官方会话估价 · 含子任务",
              money(t.session_estimate.usd, true) + " · 仅供核对",
            ],
            ...(t.session_estimate.sub != null
              ? [["其中子任务", money(t.session_estimate.sub, true)]]
              : []),
          ]
        : []),
      ...(t.quality === "agy-status"
        ? [["采集方式", "状态行累计差额 · 缓存与思考未细分"]]
        : []),
      [
        "状态 / 延迟",
        t.status +
          " / " +
          (t.latency == null ? "未上报" : n(t.latency) + " ms"),
      ],
      ["数据标识", t.quality],
    ]),
  );
}
function download() {
  if (!doc?.summary.requests) return toast("当前没有可导出的记录");
  let rows = [];
  if (state.page === "pivot") {
    const { a, b, cell } = pivotData();
    const val = (v) => (state.metric === "usd" ? amount(v) : v);
    rows = [
      [
        dims[state.dim] +
          " / " +
          metrics[state.metric] +
          (state.metric === "usd" ? " " + state.unit : ""),
        ...b.map((x) => x.key),
        "合计",
        "未计价 Token",
      ],
      ...a.map((r) => [
        r.key,
        ...b.map((x) => {
          const v = cell(r.key, x.key);
          return v ? val(v[0]) : "";
        }),
        val(r[state.metric]),
        r.unknown,
      ]),
    ];
  } else if (state.page === "race") {
    rows = [
      [
        "时间",
        "累计排名",
        dims[state.dim],
        metrics[state.metric] +
          (state.metric === "usd" ? " " + state.unit : ""),
        "未计价 Token",
      ],
      ...frames.flatMap((f) =>
        f.rank.map(([k, [v, u]], i) => [
          f.date,
          i + 1,
          k,
          state.metric === "usd" ? amount(v) : v,
          u,
        ]),
      ),
    ];
  } else
    rows = [
      [
        dims[state.dim],
        "起始日期",
        "结束日期",
        "会话数",
        "用量记录",
        "普通输入",
        "缓存读取",
        "缓存写入",
        "输出",
        "其中推理",
        "总 Token",
        "缓存命中比例",
        "上报 USD",
        "估算 USD",
        "合计 USD",
        "合计 CNY",
        "WorkBuddy 积分",
        "Qoder 积分",
        "TRAE 积分",
        "未提供 Token 的记录数",
        "汇率",
        "未计价 Token",
        "平均延迟 ms",
        "错误数",
      ],
      ...orderedRows().map((r) => [
        r.key,
        state.from,
        state.to,
        r.sessions,
        r.requests,
        r.inp - r.cache - r.writing,
        r.cache,
        r.writing,
        r.out,
        r.reason,
        creditOnly(r) ? "" : r.tokens,
        r.hit ?? "",
        r.reported / 1e9,
        r.estimated / 1e9,
        creditOnly(r) ? "" : r.usd,
        creditOnly(r) ? "" : r.usd * info.prefs.fx,
        r.credits ?? "",
        r.qoder_credits ?? "",
        r.trae_credits ?? "",
        r.unmetered,
        info.prefs.fx,
        r.unknown,
        r.ms ?? "",
        r.failures,
      ]),
    ];
  // 避免路径和外部标签在电子表格里被当成公式执行。
  const csv = rows
    .map((row) =>
      row
        .map((x) => {
          let s = String(x).replaceAll("\x1f", " / ");
          if (typeof x === "string" && /^\s*[=+@-]/.test(s)) s = "'" + s;
          return '"' + s.replaceAll('"', '""') + '"';
        })
        .join(","),
    )
    .join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" }),
  );
  link.download = `Agent-Usage-${pages[state.page]}-${state.from}-${state.to}.csv`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
function resetTable() {
  state.search = "";
  state.pageNo = 0;
  state.sort = state.dim === "session" ? "last" : "usd";
  state.desc = true;
}
function period(v) {
  prevRange = null;
  state.period = v;
  state.to = ago(0);
  state.from =
    v === "all"
      ? "1970-01-01"
      : v === "month"
        ? state.to.slice(0, 8) + "01"
        : ago(+v - 1);
  resetTable();
}
async function act(el) {
  const { do: a, value: v } = el.dataset;
  switch (a) {
    case "menu":
      document.body.classList.toggle("show");
      return;
    case "theme":
      theme(
        document.documentElement.dataset.theme === "dark" ? "light" : "dark",
      );
      if (state.page === "settings") render();
      return;
    case "nav":
      document.body.classList.remove("show");
      state.page = v;
      state.dim =
        { project: "project", pivot: "project", session: "session" }[v] ||
        "model";
      state.column = "model";
      resetTable();
      window.scrollTo(0, 0);
      break;
    case "nativeGuide": {
      const [name, _, detail] = desktopGuides[v];
      const path =
        info.data_dir +
        (info.data_dir.includes("\\") ? "\\inbox\\" : "/inbox/") +
        v;
      popup(
        name + " 接入说明",
        `<p>${detail}</p><p class="sub">使用默认目录时自动扫描。手动导入时，把对应文件放进下方目录，再点击「立即扫描」。</p><pre id="nativePath">${esc(path)}</pre>
       <p class="sub">也可选取小于 4 MB 的用量明细。只在本机解析，请勿选择包含密钥的完整备份。</p>
       <input id="nativeFile" type="file" hidden data-client="${esc(v)}" accept="${{ trae: ".json,.jsonl,.csv", qoder: ".jsonl,.csv", cherry: ".json,.jsonl", iflow: ".jsonl" }[v]}">
       <div class="controls">${btn("nativeFile", "选择明细文件", "", "box")}${btn("copyNative", "复制目录", "", "box")}${btn("nativeScan", "立即扫描", "", "primary")}</div>
       <p class="sub">也可在 config.json 的 sources 中指定自定义目录，字段名为 ${esc(v)}。MCP 用于查询已采集的用量。</p>`,
      );
      return;
    }
    case "nativeFile":
      $("nativeFile").click();
      return;
    case "copyNative":
      await navigator.clipboard.writeText($("nativePath").textContent);
      el.textContent = "已复制";
      return;
    case "nativeScan":
      $("pop").close();
      await api("scan", {});
      await load(true);
      toast("已刷新本机采集状态");
      return;
    case "cnAgent":
      state.page = "model";
      state.dim = "model";
      state.filter = { agent: v };
      state.search = "";
      period("all");
      window.scrollTo(0, 0);
      break;
    case "auditPrice": {
      state.page = "settings";
      quoteTerm = v;
      quoteOffset = 0;
      await load(true);
      fillPrice(v);
      $("priceName").focus();
      $("priceName").scrollIntoView({ block: "center" });
      return;
    }
    case "cnPrice":
      quoteTerm = v;
      quoteOffset = 0;
      $("priceSearch").value = v;
      return refreshPrices();
    case "snapshot":
      return manualSnapshot();
    case "saveSnapshot": {
      const provider = $("manualName").value,
        unit = $("manualUnit").value;
      const left = $("manualLeft").value,
        value = Number(left),
        plan = $("manualPlan").value.trim();
      const date = $("manualReset").value,
        reset = date ? Math.floor(new Date(date).getTime() / 1000) : null;
      const feedback = $("manualResult");
      if (
        !left ||
        !Number.isFinite(value) ||
        (!["CNY", "USD"].includes(unit) && value < 0) ||
        (unit === "%" && value > 100)
      ) {
        feedback.textContent = "请填写有效余额，百分比应在 0 至 100 之间。";
        return;
      }
      if (date && (!reset || reset * 1000 <= Date.now())) {
        feedback.textContent = "请选择未来的重置时间，或留空。";
        return;
      }
      const label = [provider, plan, unit, "手动"].filter(Boolean).join(" · ");
      const body = {
        source: provider,
        name: label,
        kind: reset || !["CNY", "USD"].includes(unit) ? "window" : "balance",
        unit,
        at: Math.floor(Date.now() / 1000),
        remaining: value,
        reset,
        note: "手动记录 · 以控制台为准",
        ...(unit === "%" ? { used: 100 - value, limit: 100 } : {}),
        ...(plan ? { models: [plan] } : {}),
      };
      el.disabled = true;
      try {
        await api("import", body);
        $("pop").close();
        quotaSearch = "";
        quotaType = provider;
        await load(true);
        $("quotaCards")?.scrollIntoView({ block: "start" });
        toast("已保存手动快照");
      } catch (err) {
        feedback.textContent = err.message;
      } finally {
        el.disabled = false;
      }
      return;
    }
    case "cnQuery": {
      const p = quotas.providers.find((x) => x.id === v);
      const prompt = p.host
        ? `<p>本次仅向 <b>${esc(p.host)}</b> 查询。凭据不写入账本或本地设置。请使用该平台对应的凭据。</p>
         <label class="field">本次凭据<input id="cnOnce" type="password" autocomplete="off" spellcheck="false" placeholder="${p.connected ? "留空使用已配置的凭据" : "请输入此产品的专用密钥或令牌"}"></label>`
        : p.command
          ? `<p>将下方环境变量设为已配置的官方命令行程序绝对路径，重启工作台后查询。只执行以下只读命令。</p><pre>${esc(p.command)}</pre>`
          : `<p>请在本机环境变量中配置专用凭据并重启工作台。只读查询使用官方签名，密钥不会写入本机账本。</p>`;
      popup(
        p.name,
        `<p class="sub">${esc(p.hint)}</p>${prompt}<small>常用账户可设置专用环境变量</small><pre>${esc([p.variable, p.extra].filter(Boolean).join("\n"))}</pre>
       ${p.host || p.connected ? btn("cnSubmit", "查询并保存快照", "", "primary", v) : ""}<p class="sub" id="cnResult" role="status"></p>`,
      );
      return;
    }
    case "cnSubmit": {
      const p = quotas.providers.find((x) => x.id === v);
      const key = $("cnOnce")?.value.trim();
      if (!key && !p.connected) {
        $("cnResult").textContent = "需要对应平台的查询凭据。";
        return;
      }
      el.disabled = true;
      $("cnResult").textContent = "正在查询…";
      if ($("cnOnce")) $("cnOnce").value = "";
      try {
        const response = await api("scan", {
          provider: v,
          ...(key ? { temporary_key: key } : {}),
        });
        if (response.errors.length) {
          if (el.isConnected)
            $("cnResult").textContent = response.errors.join(" / ");
          return;
        }
        if (!el.isConnected || !$("pop").open) return;
        $("pop").close();
        quotaSearch = "";
        quotaType = p.name;
        await load(true);
        $("quotaCards")?.scrollIntoView({ block: "start" });
        toast("已更新 " + p.name);
      } catch (err) {
        if (el.isConnected) $("cnResult").textContent = err.message;
      } finally {
        el.disabled = false;
      }
      return;
    }
    case "refresh": {
      el.disabled = true;
      el.querySelector("svg")?.classList.add("spin");
      try {
        const res = await api("scan", { external: state.page === "quota" });
        await load(true);
        toast(
          res.busy
            ? "正在同步，请稍候"
            : res.errors.length
              ? "部分来源未更新"
              : "已刷新本地数据",
        );
      } finally {
        el.disabled = false;
        el.querySelector("svg")?.classList.remove("spin");
      }
      return;
    }
    case "period":
      period(v);
      break;
    case "point": {
      if (doc.grain === "hour") {
        const h = doc.trend[Number(el.dataset.point)].key;
        $("tooltip").hidden = true;
        return openDetail(
          { hour: h },
          doc.from + " · " + h + ":00 – " + h + ":59",
        );
      }
      const t = doc.trend[Number(el.dataset.point)].key;
      prevRange ??= { from: state.from, to: state.to, period: state.period };
      if (doc.grain === "month") {
        state.from = t + "-01";
        state.to = iso(new Date(+t.slice(0, 4), +t.slice(5), 0));
      } else state.from = state.to = t;
      state.period = "custom";
      $("tooltip").hidden = true;
      break;
    }
    case "backRange":
      Object.assign(state, prevRange);
      prevRange = null;
      break;
    case "calendar":
      popup(
        "选择日期",
        input("开始日期", "start", state.from, "date") +
          input("结束日期（含）", "end", state.to, "date") +
          btn("dates", "应用日期", "", "primary"),
      );
      return;
    case "dates":
      if (
        !$("start").value ||
        !$("end").value ||
        $("start").value > $("end").value
      )
        throw Error("请检查日期范围");
      state.from = $("start").value;
      state.to = $("end").value;
      state.period = "custom";
      prevRange = null;
      $("pop").close();
      break;
    case "dismiss":
      $("pop").close();
      return;
    case "unfilter":
      delete state.filter[v];
      break;
    case "dimension":
      state.dim = v;
      resetTable();
      break;
    case "style":
      state.style = v;
      render();
      return;
    case "metric":
      state.metric = v;
      render();
      return;
    case "page":
      state.pageNo += Number(v);
      drawTable();
      return;
    case "sort":
      state.desc = state.sort === v ? !state.desc : v !== "key";
      state.sort = v;
      state.pageNo = 0;
      drawTable();
      return;
    case "row":
    case "rank": {
      const r = a === "rank" ? doc.groups[state.dim][+v] : tableData[+v];
      return openDetail({ [state.dim]: r.key }, nameOf(r.key, state.dim));
    }
    case "cell": {
      const [i, j] = v.split(",").map(Number);
      const r = doc.groups[state.dim][i],
        c = doc.groups[state.column][j];
      return openDetail(
        { [state.dim]: r.key, [state.column]: c.key },
        nameOf(r.key, state.dim) + " · " + nameOf(c.key, state.column),
      );
    }
    case "drill": {
      const [k, i] = v.split(",");
      const r = drawerPath.at(-1).sub.groups[k][+i];
      return openDetail({ [k]: r.key }, nameOf(r.key, k));
    }
    case "eventsPage":
      drawerPath.at(-1).offset += Number(v);
      return showDetail();
    case "request":
      promptRequest(drawerPath.at(-1).events.items[+v]);
      return;
    case "closeDetail":
      $("drawer").close();
      return;
    case "backDetail":
      drawerPath.pop();
      return showDetail();
    case "applyDetail": {
      const { from, to, ...flt } = drawerPath.at(-1).q;
      state.filter = flt;
      $("drawer").close();
      state.page = "overview";
      state.dim = "model";
      resetTable();
      break;
    }
    case "play":
      play();
      return;
    case "replay":
      stop();
      index = 0;
      play();
      return;
    case "export":
      download();
      return;
    case "currency":
      localStorage.unit = state.unit = v;
      render();
      return;
    case "appearance":
      theme(v);
      render();
      return;
    case "save":
      info.prefs = await api("settings", {
        fx: $("fx").value,
        budget: $("budget").value,
      });
      await load(true);
      toast("设置已保存");
      return;
    case "syncPrices": {
      el.disabled = true;
      el.textContent = "更新中…";
      try {
        const updates = await api("prices", {});
        info.price_status = updates;
        if (state.page === "settings") render();
        toast(
          updates.some((v) => v.error)
            ? "部分网站未更新，已保留旧价"
            : "价目表已同步",
        );
      } finally {
        el.disabled = false;
        el.textContent = "立即更新";
      }
      return;
    }
    case "pricesPage":
      quoteOffset = Math.max(0, quoteOffset + Number(v));
      await refreshPrices();
      $("priceSearch")?.scrollIntoView({ block: "center" });
      return;
    case "price":
      fillPrice(v);
      $("priceName").focus();
      return;
    case "savePrice":
    case "resetPrice": {
      const prices = { ...info.prefs.prices },
        key = $("priceName").value.trim();
      if (!key || ["__proto__", "constructor", "prototype"].includes(key))
        throw Error("请输入有效模型名");
      if (a === "resetPrice") delete prices[key];
      else prices[key] = [0, 1, 2, 3].map((i) => $("price" + i).value);
      info.prefs = await api("settings", { prices });
      await load(true);
      toast("价格表已更新");
      return;
    }
    case "copy":
      await navigator.clipboard.writeText(info.plugin[state.plugin]);
      toast("已复制当前插件配置");
      return;
    case "import":
      $("upload").click();
      return;
    default:
      return;
  }
  await load();
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-do]");
  if (b) act(b).catch((e) => toast(e.message));
  else if (
    e.target.tagName === "DIALOG" &&
    e.clientX < e.target.getBoundingClientRect().left
  )
    e.target.close();
});
document.addEventListener("keydown", (e) => {
  if (
    (e.ctrlKey || e.metaKey) &&
    e.key.toLowerCase() === "k" &&
    $("find") &&
    !$("drawer").open
  ) {
    e.preventDefault();
    $("find").focus();
  }
  if (e.key === "Escape") document.body.classList.remove("show");
  if (e.key === "Enter" && e.target.matches("tr[data-do],.hit"))
    act(e.target).catch((e) => toast(e.message));
});
document.addEventListener("input", (e) => {
  if (e.target.id === "quotaSearch") {
    quotaSearch = e.target.value;
    $("quotaCards").innerHTML = quotaCards();
  }
  if (e.target.id === "priceSearch") {
    quoteTerm = e.target.value;
    quoteOffset = 0;
    clearTimeout(quoteTimer);
    quoteTimer = setTimeout(
      () => refreshPrices().catch((e) => toast(e.message)),
      220,
    );
  }
  if (e.target.id === "find") {
    state.search = e.target.value;
    state.pageNo = 0;
    drawTable();
  }
  if (e.target.id === "scrub") {
    stop();
    index = Number(e.target.value);
    frame();
  }
});
document.addEventListener("change", async (e) => {
  const id = e.target.id,
    v = e.target.value;
  try {
    if (id === "quotaType") {
      quotaType = v;
      $("quotaCards").innerHTML = quotaCards();
    }
    if (id === "client") {
      state.plugin = v;
      $("snippet").textContent = info.plugin[v];
    }
    if (id === "priceName") fillPrice(v.trim());
    if (id === "rowDim" || id === "columnDim") {
      const k = id === "rowDim" ? "dim" : "column",
        other = k === "dim" ? "column" : "dim";
      if (state[other] === v) state[other] = state[k];
      state[k] = v;
      await load();
    }
    if (id === "speed") {
      state.speed = Number(v);
      if (clock) {
        stop();
        play();
      }
    }
    if (id === "nativeFile" && e.target.files.length) {
      const file = e.target.files[0],
        client = e.target.dataset.client;
      e.target.value = "";
      if (file.size > 4000000) throw Error("大文件请使用本机目录导入");
      const text = await file.text();
      const format = file.name.toLowerCase().split(".").pop();
      if (
        client === "cherry" &&
        format === "json" &&
        /"localStorage"\s*:/.test(text)
      )
        throw Error("完整备份请使用本机目录导入");
      const result = await api("desktop-import", { client, format, text });
      $("pop").close();
      await api("scan", {});
      await load(true);
      toast(
        "已导入 " + result.inserted + " 条，重复 " + result.duplicates + " 条",
      );
      return;
    }
    if (id === "upload" && e.target.files.length) {
      const file = e.target.files[0];
      if (file.size > 4000000) throw Error("请分批导入 4 MB 以内的文件");
      const raw = await file.text();
      const input = file.name.toLowerCase().endsWith(".jsonl")
        ? raw
            .split(/\r?\n/)
            .filter((s) => s.trim())
            .map((s) => JSON.parse(s))
        : JSON.parse(raw);
      const res = await api("import", input);
      toast(
        `新增 ${res.inserted} 条，跳过 ${res.duplicates} 条重复记录，额度快照 ${res.snapshots || 0} 条`,
      );
      await load(true);
    }
  } catch (e) {
    toast(e.message);
  } finally {
    if (id === "upload") e.target.value = "";
  }
});
document.addEventListener("pointermove", (e) => {
  if (e.target.matches(".hit")) tooltip(e.target, e);
  else $("tooltip").hidden = true;
});
document.addEventListener("focusin", (e) => {
  if (e.target.matches(".hit")) tooltip(e.target, e);
  else $("tooltip").hidden = true;
});
window.addEventListener("resize", () => {
  if ($("chart")) draw();
});
window.addEventListener("scroll", () => {
  $("tooltip").hidden = true;
});
load(true).catch(fail);
