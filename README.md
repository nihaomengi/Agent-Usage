# Agent Usage

把不同 Agent 的用量、会话与费用放进一份本地账本。独立工作台提供交互图表，MCP 插件可以直接在客户端里查询同一份数据。Windows 版带有运行时，源码可用 Python 3.11 或 3.12 启动。

## 四步开始

1. 把整个 Windows 压缩包解压到可写目录，保留 `_internal`。双击 `Start.cmd`，在 [本机工作台](http://127.0.0.1:43821/) 使用。保留启动窗口，退出时在该窗口按 `Ctrl+C`。关闭网页不会关掉采集服务。
2. 打开「接入中心」确认本机数据源，首次扫描较大目录可能需要几分钟。导入历史记录可以使用 JSON 或 JSONL，工作台每次接受不超过 4 MB、5000 条，较大的文件请使用命令行。
3. 在「偏好设置」选择人民币或美元，检查汇率与模型单价。初始汇率是手工参考值 6.8，未联网更新。月度预算是可选的本机提示，默认关闭。
4. 要在其他客户端查询，双击 `Setup-Plugins.cmd`，打开生成的 `data/clients`，按照 [插件接入说明](#插件接入) 合并配置。客户端原配置和其他正在使用的程序都会保留。

### 查看和分析

- **用量概览** 支持今天、7 天、30 天、本月、全部、自选起止日。点击折线或堆叠柱中的日期查看小时分布，再点某小时打开逐条明细。左上角可返回原时段。
- **项目分析** 按完整路径分组。点项目打开侧栏，再依次选择模型、会话、请求。点「应用到报表」把当前条件带回主图，点顶部筛选标签可逐个移除条件。`Ctrl+K` 聚焦表格搜索框。
- **模型与平台** 可按模型、Agent、服务平台、角色和速度模式分组。**会话明细** 显示起止时间、缓存读写、输出中的推理量、费用、错误和有记录的延迟。未提供会话 ID 的用量单列，不计入活跃会话数。
- **透视表** 选择行列维度和指标，例如项目 × 模型的费用，点击任意有记录的单元格继续下钻。大表在屏幕上最多显示 250 行 × 40 列，导出完整矩阵。
- **动态排行** 按小时、天或月累计播放前十名，支持暂停、重播、拖动和 0.5 至 4 倍变速。右上角下载当前明细、透视表或逐帧排名 CSV。表格搜索只影响当前列表和它的导出。
- **额度与账单** 显示数据来源、采样时间和已知的重置时间。超过重置时间的旧快照会标记过期。本机自然月预算和供应商账户独立于图表日期。

## v1.1 额度与费用

### Gemini

- Gemini CLI 自动读取 `~/.gemini/tmp/*/chats` 的旧 JSON 和逐行 JSONL。消息重写会按消息 ID 去重。没有本地会话的电脑可在「接入中心」导入带时间戳的 API 记录，或使用下方的采集命令。支持 `usageMetadata`、`usage_metadata` 和 CLI 的 `stats.models`。缓存读属于输入，工具提示计入输入，思考计入输出。
- 「额度与账单 → 查询账户」使用 [Gemini CLI 的 Code Assist 接口](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/code_assist/server.ts)。给 Agent Usage 进程设置 `AGENT_USAGE_GEMINI_PROJECT` 和短期 `AGENT_USAGE_GEMINI_ACCESS_TOKEN`，过期后由使用者更新。项目必须具备对应权限。也可导入带 `buckets` 的接口结果。界面分别展示模型、数量或百分比、采样时间、重置时间，缺少的字段保持未知。这个接口属于 CLI 内部协议，可能随版本变化。
- [Gemini API](https://ai.google.dev/gemini-api/docs/rate-limits) 的 API Key 可用于自己的应用调用模型。Agent Usage 只需要调用返回的计量字段。这里的用量估价与 Code Assist 订阅、AI Studio 的项目限额属于不同口径，不能用一个接口推算另一个账户的余额。

### Antigravity

1. 安装 [Google 官方 CLI](https://antigravity.google/docs/cli/) 并运行 `agy login`。若安装在非标准位置，在本机 `data/config.json` 添加键 `agy_path` 指向 agy 的绝对路径，或通过 `AGENT_USAGE_AGY` 指定。可用 `google_account_alias` 为后续主动查询和状态行快照设置不含个人信息的别名。
2. 「查询账户」仅调用 [agy usage --json](https://antigravity.google/docs/cli/commands/usage/)，不发起付费模型对话。也可以导入该命令的 JSON。支持按模型组查看 5 小时、周或接口给出的其他窗口，显示剩余百分比、次数、重置时间和倒计时。一个共享池展示一次。部分套餐、API Key 登录方式不提供账户配额。查询失败时保留旧快照并标记状态。过期后需重新查询。
3. 合并 `antigravity-settings.json` 中的 `statusLine` 到 `~/.gemini/antigravity-cli/settings.json`，已有自定义状态行时请先保留原命令。它按[官方状态行协议](https://antigravity.google/docs/cli/statusline/)读取会话累计输入和输出，只写入增量，归到采样时模型。中途接入时此前用量集中到首个快照，缺少的缓存、推理拆分无法复原。逐条详情中可核对官方累计会话估价，含子任务，独立展示以防重复计费。
4. 桌面端及 CLI 会话索引只显示会话和步骤数。提供 usage 的 transcript 或 `usage/*.json[l]` 文件才可记入账本。对于没有明文计量的会话，请用状态行、SDK 或最终结果。CLI [流式 JSON](https://antigravity.google/docs/cli/headless/) 只取最后的 result。混用状态行与最终结果或 Gemini 汇总与本机原始日志时，同一会话选择覆盖 Token 更多的来源，相同时优先明细。不同导出可能各缺部分轮次，宜固定一种主采集方式。

以下命令从文件读取已完成的计量输出，无需重跑模型。把示例模型替换为实际模型。原记录没有时间时，`capture` 使用采集时刻。请使用 UTF-8。文件导入保留已有时间戳。

```cmd
agent-usage.exe capture --agent Antigravity --model gemini-2.5-pro --project Demo < agy-result.json
agent-usage.exe capture --agent "Gemini CLI" --project Demo < gemini-result.json
agent-usage.exe prices --force
```

### 每日模型价格

工作台启动时按本机自然日检查 [LiteLLM](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json)、[models.dev](https://models.dev/api.json) 和 [OpenRouter](https://openrouter.ai/api/v1/models)。只下载公开目录，不提交本机模型列表、会话或密钥。后续每半小时检查，成功的来源当天跳过，失败的来源至少间隔一小时重试。关闭工作台后仍需定时检查的 Windows 用户，可在解压目录用 PowerShell 执行 `.\install_daily.ps1`，以当前用户创建 `Agent Usage - Daily prices` 任务，登录期间每天 09:15 检查，错过后补跑。任务调用 `agent-usage.exe prices`，默认写入该程序旁的 data 目录。可在任务计划程序中停用。`AGENT_USAGE_OFFLINE=1` 关闭工作台内的后台价格请求，手动命令与计划任务独立。

「偏好设置」可按平台或模型搜索、翻页、手工更正和立即更新。「用量记录」显示价格来源、版本日期和每百万 Token 单价。首次更新前已有的内置旧模型保留原有计价方式，其他早期记录使用最早可用的参考快照。之后按本地账本日期匹配最近的历史版本。同一天重新抓取会修订当日快照。按每条记录输入量匹配价目提供的上下文分档，整场汇总或状态行增量无法保证与逐请求估价完全一致。OpenRouter 路由优先用自身报价。不同地区、图片、音频、搜索、存储、折扣、订阅和税费可能另计。手工单价会覆盖该模型的历史估价。上报金额优先。请用供应商账单核对实际扣款。

## 插件接入

`agent-usage.exe bundle` 与 `Setup-Plugins.cmd` 生成同一套以实际可执行文件为目标的配置，不修改客户端。如果移动了程序，重新生成并更新对应条目。也可以在工作台「接入中心」选择客户端并复制当前配置。

| 客户端 | 生成的文件 | 使用方式 |
| --- | --- | --- |
| Codex | `codex.toml` | 将单个 `mcp_servers.agent-usage` 段合并到所用配置 |
| Gemini CLI | `gemini-settings.json` | 合并到 `~/.gemini/settings.json` 的 `mcpServers` |
| Antigravity | `antigravity-mcp_config.json` | 合并到 `~/.gemini/config/mcp_config.json` 的 `mcpServers` |
| Antigravity CLI | `antigravity-settings.json` | 可选的状态行采集，与 MCP 查询独立 |
| Claude Code、Cursor 等 | `mcp.json` | 在已有 `mcpServers` 对象中增加 `agent-usage` |
| VS Code | `vscode.json` | 合并到 MCP 设置的 `servers` |
| OpenCode | `opencode.json` | 合并到 `mcp`，保留已有服务 |
| CC Switch | `cc-switch.json` | 在 MCP 新增页使用此 stdio 配置，自选分发目标 |
| 支持本地插件目录的宿主 | `clients/agent-usage` | 包含两个宿主的兼容清单和指向本机程序的 `.mcp.json`，按宿主版本导入 |
| 其他 stdio MCP 客户端 | 直接配置 | 命令为程序绝对路径，参数为单独一项 `mcp` |

从源代码使用时执行 `python agent_usage.py bundle`。仓库内的 `plugins/.mcp.json` 是 PATH 模板，Windows 安装建议用生成的配置。客户端在其他设备、容器或远程主机运行时，不能直接读取这台电脑的路径。

插件提供六个只读工具。可直接问「用 Agent Usage 按模型列出最近 7 天的费用，再查花费最高的会话」。模型只在获得客户端授权后通过工具看到查询结果，返回的摘要可能进入该客户端的上下文。项目仅返回目录末级名和短标识，会话使用短编号。插件本身不会拦截客户端请求。请在工作台采集或由 SDK 上报，再使用插件查询。

| 工具 | 内容 |
| --- | --- |
| `agent_usage_summary` | 合计、输入输出、缓存、推理、来源金额、错误与延迟 |
| `agent_usage_table` | Markdown 排行及结构化数据，维度可选 `agent/provider/model/project/session/role/mode` |
| `agent_usage_session` | 传入上述会话表中的短编号及相同日期范围，获取逐条明细 |
| `agent_usage_trend` | 单日 24 个小时，较长时段按天或月，默认最近 100 个时间点 |
| `agent_usage_quota` | 最近采集的本机和供应商快照。可使用 `provider`、`model` 筛选，含共享组、重置倒计时及过期标志，不触发远程请求 |
| `agent_usage_dashboard` | 支持 [MCP Apps](https://modelcontextprotocol.io/extensions/apps/build) 时可加载交互卡片，其他客户端读取文本表格 |

## 接入范围与口径

| 来源 | 数据与边界 |
| --- | --- |
| Codex | 默认扫描 `CODEX_HOME` 或 `~/.codex` 的 sessions、archived_sessions。读取 token_count 和 rate_limits，支持 .jsonl.zst。直读模式用最后一次请求量及累计量去重，缺失历史、分叉、压缩或重放可能导致偏差。已有 Codex Usage 账本时优先配置只读模式。 |
| Claude Code | `~/.claude/projects` 下的 JSONL，按消息和请求标识去重，合并普通输入和缓存的各项计数。 |
| Gemini CLI | `~/.gemini/tmp/*/chats/session-*.json` 及新版 JSONL 的 Gemini 消息 tokens。 |
| Antigravity | `~/.gemini/antigravity` 和 `~/.gemini/antigravity-cli` 中的可用计量、状态行与最终结果，见上文。 |
| OpenCode 与 Pi | `~/.local/share/opencode/opencode.db` 的助手消息与 `~/.pi/agent/sessions` 的逐条 usage。 |
| Cline、Roo Code、Kilo Code | VS Code 的 globalStorage 下各扩展 tasks 目录内 `ui_messages.json` 中已完成的 API 统计。可通过 `sources` 修改路径。 |
| Cursor 与外部导出 | 在数据目录新建 `inbox`，放入 Cursor 用量 CSV，或统一事件 JSON、JSONL 和 CSV。按文件大小和修改时间增量读取。 |
| OpenTelemetry | 向 `/v1/traces` 发送 OTLP/HTTP JSON，使用本机写入令牌。按 traceId、spanId 去重，读取 gen_ai.usage.* 等计量属性，忽略 Agent、工具等父级汇总。暂不接收 Protobuf 或压缩请求。 |
| OpenClaw | `~/.openclaw/agents/*/sessions/*.jsonl` 中带 usage 的助手消息。 |
| CC Switch | 可选读取 4.0.18 的代理请求表，只取 `data_source=proxy`。排除会话导入与日汇总。按输入语义还原缓存，正数费用作为源端上报金额。 |
| API、自建 Agent、第三方网关 | 本机 HTTP、Python / Node SDK、JSON 或 JSONL。兼容 OpenAI Chat 与 Responses、Anthropic Messages、Gemini usageMetadata 计量字段。其他格式先转成统一事件。 |
| 封闭客户端 | 需要至少一种外部可用的日志、导出、接口或上报能力。只安装 MCP 查询插件不会赋予访问供应商内部账单的权限。 |

**账本口径** 输入含缓存读取和写入，输出含推理，Token 总量为输入加输出。会话按 Agent、平台和会话 ID 联合去重，跨模型会话数不可相加。显式上报 `cost_usd` 优先，包括显式 0。其余按普通输入、缓存读、缓存写和输出四项单价估算，Codex 只读账本中已知的 fast、ultrafast 使用对应倍率。估算优先采用用户覆盖价，随后查每日价目和内置基础价。未定价量单列，带星号的金额是已知小计。金额在汇总后折算。不同采集通道若没有共同的请求标识，不能自动识别重复来源，同一客户端请只指定一种主采集通道。

## 额度与第三方接入

工作台的「查询账户」与 `agent-usage.exe quota` 调用已发现或指定的 Google CLI，并查询已有专用环境变量的供应商。请通过操作系统的私密环境配置设置并重启程序。不要把真实值放进仓库、报表、截图或插件清单。余额、组织累计费用、订阅可用百分比是独立指标，不能相加。

| 官方接口 | 专用环境变量 | 返回内容 |
| --- | --- | --- |
| [DeepSeek 用户余额](https://api-docs.deepseek.com/api/get-user-balance/) | `AGENT_USAGE_DEEPSEEK_KEY` | 分币种可用余额、充值及赠送余额 |
| [OpenRouter Credits](https://openrouter.ai/docs/api/api-reference/credits/get-credits) | `AGENT_USAGE_OPENROUTER_KEY` | 使用有查询权限的管理密钥，显示累计充值、消耗及差额 |
| [OpenAI Organization Costs](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs) | `AGENT_USAGE_OPENAI_ADMIN_KEY` | Admin API Key 查询 UTC 自然月内的组织费用，不能据此计算 ChatGPT 个人订阅余额 |

其他平台可以复制 `config.example.json` 中的 providers 到本机数据目录的 `config.json`。仅使用自己信任的 HTTPS 地址，`key_env` 必须是以 `AGENT_USAGE_` 开头的**专用**变量名。`header` 可选 Authorization、x-api-key 或 api-key，`prefix` 可设空，`remaining/used/limit/reset` 为 JSON 点路径，可包含数组下标。请避免把同一密钥配置给不同站点。冷启动或刷新本地统计不会触发供应商请求。网络失败保留旧数据和采样时间。

### 本机配置

打包版把数据写入程序旁的 `data`，源码版默认使用 `~/.agent-usage`，均可通过 `AGENT_USAGE_HOME` 指向自选目录。界面接入中心显示当前目录。配置保存在其中的 `config.json`，修改后重启。以下示例各项均为可选，删除没有使用的账本配置。`sources` 中的 `false` 关闭对应自动采集。切换数据源时历史记录会保留，建议为不同采集策略使用独立数据目录。

```json
{
  "sources": {"claude": false, "openclaw": false},
  "codex_ledger": "D:/Example/codex-usage/data/usage.sqlite",
  "cc_proxy": {"path": "~/.cc-switch/cc-switch.db", "apps": ["claude", "openclaw"]}
}
```

只读桥接要求兼容的 Codex Usage `usage_events` 表，优先使用 `session_jsonl` 规范记录，避免再次叠加直读结果。上游服务负责更新该表，额度取最近未压缩日志尾部的可用快照。独立价格表与原程序中自行修改的单价不会自动同步。时间以本机日历为准，只读模式沿用原账本的日期与小时。扫描过程中遇到异常文件请检查接入中心的异常数，历史已缺失的记录不能凭空补全。

### 上报 API

HTTP 接口只监听 `127.0.0.1:43821`，本机程序可访问面板。`POST /v1/events` 和 `POST /v1/quota` 需要 `Authorization: Bearer <本机写入令牌>`，令牌由首次启动生成，位于数据目录的 `ingest.token`。这是本机记账专用令牌，请与供应商 API 密钥分开。请求体为 application/json，支持单个对象或数组。不要发送请求正文、聊天内容或认证信息。

```json
{"id":"request-17","timestamp":"2026-03-14T10:03:00+08:00","agent":"Studio","provider":"Local Gateway","project":"Sample","session_id":"s1","model":"example-model","input_tokens":1000,"cached_input_tokens":500,"cache_write_input_tokens":50,"output_tokens":160,"reasoning_output_tokens":35,"latency_ms":810,"cost_usd":0.012}
```

同一个 `agent + provider + id` 重试相同内容时只入账一次。字段冲突或不合法时整个批次回滚。时间支持 ISO 8601、秒或毫秒时间戳。流式响应使用最终汇总一次，重试复用原事件。无 Token 的失败请求可以使用 `status: "error"`。额外的额度快照格式如下，外部服务定期上报时请使用真实采样时间。

```json
{"name":"Gateway · 5h","kind":"window","unit":"%","used":23,"remaining":77,"limit":100,"at":1773453600,"reset":1773471600}
```

#### Python

```python
from plugins.agent_usage_sdk import event, send
# 把现有调用的最终响应转换成元数据，写入令牌由 AGENT_USAGE_TOKEN 提供。
row = event(response, agent="Studio", provider="Gateway", project="Demo", session_id="s1")
send(row)
```

#### Node.js 18+

```js
import {event, send} from "./plugins/agent-usage.mjs";
const row = event(response, {agent:"Studio", provider:"Gateway", session_id:"s1"});
await send(row);
```

下载的 Windows 包中两个 SDK 文件直接放在程序旁。请按实际路径导入。SDK 不会转发模型请求，调用方可以捕获写入异常、缓存在本地后重试。`send` 也支持显式传入本机 token，Python 使用 `quota=True` 或 JavaScript 传入 `{quota:true}` 可上报额度。

## 源码运行与验证

```powershell
python -m pip install -r requirements.txt
python agent_usage.py serve
python agent_usage.py scan
python agent_usage.py report --from 2026-03-01 --to 2026-03-14 --dimension project
python agent_usage.py import events.jsonl
python agent_usage.py bundle
python -m unittest discover -s tests -v
```

Windows x64 构建请在全新虚拟环境中安装 `requirements-build.txt`，指定新的构建目录，接着用 Node.js 和 Python 验证成品。

```powershell
python -m pip install -r requirements-build.txt
python scripts/build_windows.py ./build/v1
python tests/check_release.py ./build/v1/dist/agent-usage/agent-usage.exe
```

真实日志、生成的客户端配置、令牌和数据库不应进入版本控制。导出表格可能含项目路径与会话标识。程序只适合受信任的个人电脑，避免将本机端口转发到局域网或公网。程序未签名，不设置开机启动。工作台不加载外部前端资源。

价格参考表沿用 [Codex Usage v3.0.0](https://github.com/zJay26/codex-usage/tree/v3.0.0) 的本地快照，原许可保存在 `licenses/codex-usage-MIT.txt`。插件协议参考 [MCP 工具规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) 和 [MCP Apps](https://modelcontextprotocol.io/extensions/apps/build)。
