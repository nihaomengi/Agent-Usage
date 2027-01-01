# Agent Usage

把不同 Agent 的用量、会话与费用放进一份本地账本。独立工作台提供交互图表，MCP 插件可以直接在客户端里查询同一份数据。Windows 版带有运行时，源码可用 Python 3.11 或 3.12 启动。

> 项目署名「由gpt6.3astra生成」 · [引用与致谢](#引用与致谢)

## 四步开始

1. 把整个 Windows 压缩包解压到可写目录，保留 `_internal`。双击 `Start.cmd`，在 [本机工作台](http://127.0.0.1:43821/) 使用。保留启动窗口，退出时在该窗口按 `Ctrl+C`。关闭网页不会关掉采集服务。
2. 打开「接入中心」确认本机数据源，首次扫描较大目录可能需要几分钟。导入历史记录可以使用 JSON 或 JSONL，工作台每次接受不超过 4 MB、5000 条，较大的文件请使用命令行。
3. 在「偏好设置」选择人民币或美元，检查汇率与模型单价。初始汇率是手工参考值 6.8，未联网更新。月度预算是可选的本机提示，默认关闭。
4. 打开「账号中心」连接平台，再到「接入中心」给已识别的客户端一键接入插件。也可用 Setup-Plugins.cmd 生成独立配置。

### 查看和分析

- **用量概览** 支持今天、7 天、30 天、本月、全部、自选起止日。点击折线或堆叠柱中的日期查看小时分布，再点某小时打开逐条明细。左上角可返回原时段。
- **项目分析** 按完整路径分组。点项目打开侧栏，再依次选择模型、会话、请求。点「应用到报表」把当前条件带回主图，点顶部筛选标签可逐个移除条件。`Ctrl+K` 聚焦表格搜索框。
- **模型与平台** 可按模型、Agent、服务平台、角色和速度模式分组。**会话明细** 显示起止时间、缓存读写、输出中的推理量、费用、错误和有记录的延迟。未提供会话 ID 的用量单列，不计入活跃会话数。
- **透视表** 选择行列维度和指标，例如项目 × 模型的费用，点击任意有记录的单元格继续下钻。大表在屏幕上最多显示 250 行 × 40 列，导出完整矩阵。
- **动态排行** 按小时、天或月累计播放前十名，支持暂停、重播、拖动和 0.5 至 4 倍变速。右上角下载当前明细、透视表或逐帧排名 CSV。表格搜索只影响当前列表和它的导出。
- **额度与账单** 显示数据来源、采样时间和已知的重置时间。超过重置时间的旧快照会标记过期。本机自然月预算和供应商账户独立于图表日期。

## v1.4 账号中心与一键接入

在「账号中心」搜索平台或域名，按模型订阅、云账户、官网查询分类查看。在「额度与账单」中可看余量、单位、重置倒计时、明细及采样时间。点击账号卡片上的数值会跳到对应来源。单独点「查询」只更新该平台，「查询账户」会刷新已配置的来源，同时尝试本机可用的官方 Google CLI。不会启动付费对话。

| 入口 | 登录和查询方式 |
| --- | --- |
| Codex | 检测到受支持的官方 CLI 后可发起登录。使用一次客户端再扫描日志获取窗口。历史日志可能跨账号，界面显示的是日志快照，无法从组织支出推算订阅余额 |
| Antigravity | 在[官方 agy](https://antigravity.google/docs/cli/reference/)中授权，登录完成后自动查询共享额度。官方 CLI 不可用时仍可导入快照 |
| Gemini CLI | 填写 Code Assist 项目 ID。检测到 [gcloud](https://docs.cloud.google.com/sdk/gcloud/reference/auth/login) 时可登录并使用当前账号，程序保存项目和方式，每次查询临时取得访问令牌。也可输入短期 OAuth 令牌，到期后重新授权 |
| DeepSeek、月之暗面、Kimi Code、智谱、MiniMax、小米 MiMo、OpenRouter | 在对应官网登录，按提示提供有读取权限的产品密钥或访问令牌。订阅令牌和 API Key 不能混用 |
| 腾讯云、TokenHub、阿里云、火山引擎、百度智能云 | 输入只具备所需查询权限的访问密钥对，通过随包官方 SDK 签名。TokenHub 可选个人版和混元个人版。云账户共享余额与个人订阅分开 |
| OpenAI、[Claude](https://platform.claude.com/docs/en/manage-claude/usage-cost-api) | 使用组织 Admin Key 查询本月 API 支出，按 UTC 自然月统计。仅支持提供相应报表的组织账号 |
| 硅基流动、阶跃星辰、TRAE、Qoder、WorkBuddy、百炼 Token Plan、火山方舟套餐 | 直接打开官网，按控制台信息记录快照。Qoder CLI 可在客户端执行 [/usage](https://docs.qoder.cn/cli/usage)。可读取的本机日志和积分继续独立采集 |

「验证并连接」先查询，成功后在本机保存。每个平台同时管理一个绑定，验证新账号失败会保留旧绑定和快照。「仅查询一次」只保存结果。「解除绑定」删除当前账本中该绑定及其受管快照，不会注销官方账号、吊销密钥或删除手工记录。原有兼容配置仍然有效。授权期间请在官方页面完成登录和验证，切换 CLI 登录会改变那个客户端的当前账号。

### 本机识别与恢复

「接入中心 → 本机 Agent」检查 Windows 卸载注册信息、标准安装位置、可执行文件名、部分编辑器扩展目录和已有计量来源。找到日志或遗留配置不代表仍然安装了程序。自定义安装、便携版和非标准配置路径可能需要使用原有导入入口。

- 点击「一键接入」只为选中的客户端合并本机 MCP 项，自动备份配置。支持 Codex、WorkBuddy、CodeBuddy、DeepSeek Harness 桌面 profile、Antigravity、Gemini CLI、Qwen Code、Kimi、iFlow、Qoder 不同发行版、TRAE、Claude Code、Cursor、VS Code、OpenCode 和 OpenClaw 的可识别配置。桌面和 CLI 可能使用不同配置文件，接入前可展开「配置位置」核对。重载客户端后，授权使用所需工具。
- 「撤销接入」只恢复此次接入后未再变动的文件。已有同名服务、含注释的 JSON 或无法安全解析的配置将跳过自动改写。客户端另有设置或支持范围不确定时，使用「复制配置」并在对应客户端确认。CC Switch 使用[客户端自己的导入确认](https://github.com/farion1231/cc-switch/blob/main/docs/guides/deeplink-site-integration-guide-en.md)，目标为 Codex。Cherry Studio 等使用客户端自带的导入功能。
- 自动采集与插件查询分开。客户端侧看到配置不代表已加载，可在客户端询问「用 agent_usage_summary 查看本周用量」。移动程序或数据目录前建议先撤销接入。
- Windows 使用[当前用户 DPAPI](https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) 保护已保存的凭据和可撤销的配置备份，密文随本机账本保存。快照数值、路径、用量等普通数据不加密。仅在可信的个人电脑上运行，同一系统用户下的其他程序仍可能访问数据。不要分享账本或其备份。其他系统支持单次查询及手工合并配置。

## 国内模型、额度与 Agent

### 查余额和套餐

优先使用「账号中心」，无需设置环境变量。下表的变量仅为旧版命令行和已有自动化保留。接口失败会保留旧记录，窗口过期后当前值未知。

| 平台 | 变量 | 可查信息 |
| --- | --- | --- |
| [DeepSeek](https://api-docs.deepseek.com/zh-cn/api/get-user-balance) | `AGENT_USAGE_DEEPSEEK_KEY` | 按币种列出余额，分充值和赠送金额 |
| 月之暗面 Kimi API 国内站 | `AGENT_USAGE_MOONSHOT_KEY` | 可用人民币余额、现金和代金券。保留负余额 |
| Kimi Code | `AGENT_USAGE_KIMI_CODE_KEY` | 需产品支持的访问令牌。主周期、短窗口、月度额度及重置时间，以接口实际提供的字段为准 |
| [智谱 GLM Coding Plan](https://github.com/zai-org/zai-coding-plugins/blob/main/plugins/glm-plan-usage/skills/usage-query-skill/scripts/query-usage.mjs) | `AGENT_USAGE_GLM_KEY` | 国内站套餐已用与剩余百分比、工具调用、重置时间 |
| MiniMax 国内 Coding Plan | `AGENT_USAGE_MINIMAX_KEY` | 按套餐接口中的模型和窗口展示剩余次数。旧版 coding_plan/remains 的 usage_count 按剩余量处理 |
| [小米 MiMo Token Plan](https://mimo.mi.com/docs/zh-CN/api/asset/credits-get) | `AGENT_USAGE_MIMO_KEY` | 专用 tp- 密钥，查询周期积分及结束时间，UTC 转本地时间 |
| [腾讯云 TokenHub](https://cloud.tencent.com/document/api/1823/140967) | `AGENT_USAGE_TCCLI` | 配置好腾讯云官方 tccli 后，设置其可执行文件绝对路径。仅读取个人套餐总积分与消耗、套餐到期和周期结束时间。可选 `AGENT_USAGE_TOKENHUB_PRODUCT` 取 personal 或 personal-hunyuan，`AGENT_USAGE_TOKENHUB_REGION` 默认 ap-guangzhou |
| [阿里云账户](https://help.aliyun.com/zh/cli/bssopenapi-cli-reference) | `AGENT_USAGE_ALIYUN_CLI` | 配置 `aliyun` 绝对路径。查询可用额度、现金、信控等信息，保留返回币种 |
| [火山引擎账户](https://docs.volcengine.com/docs/billing-center/query-balance-acct-query-user-account-balance-information?lang=zh) | `AGENT_USAGE_VOLC_CLI` | 配置 `ve` 绝对路径。查询方舟所在云账户的可用余额、现金、欠费和冻结金额 |
| [腾讯云账户](https://intl.cloud.tencent.com/zh/document/product/555/50284) | `AGENT_USAGE_TENCENT_CLI` | 国内站 `tccli` 绝对路径。查询可用余额，分转为元，单独保留 TokenHub 套餐 |
| [百度智能云账户](https://cloud.baidu.com/doc/Finance/s/Skhtyytwu) | `AGENT_USAGE_BAIDU_AK` 及 `AGENT_USAGE_BAIDU_SK` | 百度 SDK 对财务中心现金余额查询签名。请使用有最小查询权限的专用凭据 |

云账户余额可能覆盖其他云资源。它与模型预付包、个人订阅、团队积分独立。兼容旧版的环境变量接入需要预先配置对应 CLI，Windows 请指定 .exe 文件。账号中心的直接查询内置签名支持。不要把访问密钥写进插件、日志、配置文件或聊天记录。未配置时显示配置说明。查询遇到权限或网络错误会保留历史快照。

命令行执行 `agent-usage.exe quota --provider deepseek` 只更新这一家。可选 `deepseek`、`moonshot`、`kimi_code`、`glm`、`minimax`、`mimo`、`tokenhub`、`aliyun`、`volcengine`、`tencent`、`baidu`。Kimi Code、GLM 和 MiniMax 的套餐查询接口可能随客户端或套餐变化。若上游只开放控制台，请使用本机快照和账单导入。硅基流动已[停用旧接口](https://docs.siliconflow.cn/docs/release-notes/overview?release=api-service-adjustment-userinfo-endpoint-deprecation)。硅基流动、阶跃星辰、TRAE、Qoder 等可在「额度与账单 → 记录快照」填写控制台显示的余量、单位和重置时间。手动数据有独立来源标签和采样时刻，需按需更新。

除 DeepSeek 采用通用余额格式外，上表套餐与云账户查询响应也支持手工导入。将供应商原始查询结果放入 `payload`，填写真实采样时刻 `at`，不要包含密钥或请求正文。以下为演示数据。

```json
{"quota_provider":"mimo","at":"2026-12-30T09:00:00+08:00","payload":{"period":{"end_at":"2027-01-01 00:00:00"},"quota":{"total_credits":1000,"used_credits":279,"remaining_credits":721}}}
```

### 查本机 Agent、模型和价格

「接入中心 → 国内 Agent → 查用量」打开该 Agent 的全部历史，点击模型、项目或会话继续查看。WorkBuddy、Qoder、TRAE 积分按平台单列，支持排序、逐条查看、普通表格 CSV 导出和 MCP 查询。免费窗口的百分比来自最近一条有额度的用量记录。平台积分和按 API 报价折算的参考费用属于不同口径，不相加。缺价显示未定价，不把缺失单价当成免费。第三方网关的实际折扣、订阅抵扣和 DeepSeek 峰谷价可能影响实际账单。

| 客户端 | 计量来源和约束 |
| --- | --- |
| DeepSeek Harness | `~/.dsh/sessions` 的多帧 `session*.jsonl.zstd`、`.zst` 或明文 JSONL。只处理有用量的最终 assistant/message，按回复记录实际供应商和模型。跳过早于分支创建时间的继承历史。 |
| 腾讯 WorkBuddy 与 CodeBuddy | `~/.workbuddy/projects`、`~/.codebuddy/projects` 的兼容 JSONL。支持主会话和子 Agent。WorkBuddy 支持 rawUsage.credit 和 quota 快照。 |
| Qwen Code | `~/.qwen/projects` 中有 usageMetadata 或 usage 的助手记录 |
| Kimi CLI、Kimi Code | `~/.kimi/sessions` 和 `~/.kimi-code/sessions` 中的 wire.jsonl。兼容 StatusUpdate 及 usage.record，忽略整会话累计用量避免重复计数。 |

在 `sources` 中分别设置 `dsh`、`workbuddy`、`codebuddy`、`qwen`、`kimi`、`kimi_code` 为目录路径或 false。价格搜索支持千问、豆包、智谱、混元、小米、月之暗面等中文关键词，单价下方按本机汇率展示人民币。前三个公开价目来源继续每日更新，明细显示实际匹配的报价标识。没有可用计量的客户端可使用 SDK、HTTP 或导出文件接入。

### 桌面客户端与历史会话

「接入中心 → 国内 Agent」展示采集状态、记录数及缺少 Token 的记录。打开「接入说明」可以选择明细文件，或将大文件放进数据目录下对应的 `inbox` 子目录后点击「立即扫描」。直接选取的文件只在内存中解析，最多 5000 条，整个 HTTP 请求体上限为 4 MB。命令行和目录扫描都只保存计量字段，不保存原始对话。目录中由用户自行放入的原文件由用户管理。

| 客户端 | 自动读取 | 手动导入和限制 |
| --- | --- | --- |
| TRAE | 国内版和国际版 `ModularData/ai-agent/database.db` 的可读 `chat_turn`、`~/.trae/cli/sessions`、`archived_sessions` 和旧版 `traces.jsonl` | `inbox/trae` 支持 rollout JSONL、含 `session_id`、`usage_time`、`extra_info` 的用量 JSON 及明细 CSV。数据库加密时请使用[账户用量导出](https://docs.trae.cn/trae-enterprise_check-individual-usage?lang=zh)。工具不访问登录信息、不解密数据库 |
| Qoder | `~/.qoder-cn/projects`、`~/.qoder/projects` 两套 JSONL 与子 Agent，以及 QoderCN、Qoder 的 `SharedClientCache/cache/db/local.db` | `inbox/qoder` 支持 JSONL 和明细 CSV。客户端只有积分时明确标记「仅积分」，保留请求与会话数。可在 [Qoder CLI 的 /usage](https://docs.qoder.cn/cli/usage) 核对当前额度 |
| Cherry Studio | `CherryStudio/Data/cherrystudio.sqlite` 的 [ai_usage_record](https://github.com/CherryHQ/cherry-studio/blob/main/src/main/data/db/schemas/aiUsageRecord.ts) 表和 `Data/Agents/.claude/projects` | `inbox/cherry` 支持话题 JSON、Agent JSONL 或内含 data.json 的旧版备份 ZIP。完整备份可能含密钥，只能放入本机目录，限定未压缩数据文件不超过 128 MiB。仅读取单次调用，跳过迁移汇总；有 Agent 会话映射时优先使用对应的 transcript |
| iFlow CLI | `~/.iflow/projects` 历史 JSONL 的助手用量记录 | `inbox/iflow` 支持带 usage 或 usageMetadata 的 JSONL。没有用量的记录无法计算 Token |

`sources` 中 `trae`、`qoder`、`cherry`、`iflow` 接受目录、目录数组或 false，显式配置会替换整组默认路径。默认只读扫描，不改写第三方客户端。原生与导出记录有相同会话号时优先采用原生数据。不同版本可能省略会话号、Token 或时间，无法可靠合并的记录请避免重复导入。

TRAE 和 Qoder 明细 CSV 使用 UTF-8，输入 Token 含缓存读取与写入。时间支持 ISO 8601 或 Unix 秒、毫秒。会话 ID 与请求 ID 至少提供一项，建议同时提供。可选列包括 `cache_write_tokens`、`cost_usd` 和 `project`。项目、模型和费用不齐全时仅使用已有字段。

```csv
session_id,request_id,usage_time,model,input_tokens,cached_tokens,output_tokens,credits
example-session,example-request,2026-12-01T08:00:00+08:00,example-model,1000,800,120,0.128
```

「模型与平台 → 模型定价明细」列出匹配的模型标识和价格来源。缺价时可直接进入补价界面。WorkBuddy 的混元免费档保留实际积分，API 参考价只去掉明确的免费档后缀，优先使用原厂同型号目录。缺少直报价格时使用 [OpenRouter 的同名模型](https://openrouter.ai/zh-CN/tencent/hy4.1-flash) 参考价。没有同名型号或单价分项时保留未定价标识。上游为 Cherry Studio 上报的人民币金额按首次入账时的本机汇率折算成美元，单条明细同时保留人民币原值与该汇率。

### 国内客户端插件

执行 `bundle` 或双击 `Setup-Plugins.cmd` 生成配置，按所需客户端合并。用户原有客户端设置保持不变。

- [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.zh.md) 使用 `deepseek-harness-mcp.yml`，在目标 profile 的 Cordis 配置中添加该插件项，需客户端支持官方 dsh-mcp-client。
- [WorkBuddy](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide) 使用 `workbuddy-mcp.json`，合并到 `~/.workbuddy/mcp.json`。CodeBuddy 使用 `codebuddy-mcp.json`。
- [Qwen Code](https://qwenlm.github.io/qwen-code-docs/en/developers/tools/mcp-server/) 使用 `qwen-settings.json`，合并到 `~/.qwen/settings.json`。[Kimi Code](https://moonshotai.github.io/kimi-code/en/customization/mcp) 使用 `kimi-mcp.json`，合并到 `~/.kimi-code/mcp.json`。
- TRAE、Cherry Studio、Qoder、iFlow CLI 提供标准 stdio 片段。仅支持表单的客户端应分别填入 command 和 args，实际能否加载由客户端版本决定。MCP 插件只查询本机账本，不会自动采集客户端的私有对话。
- 可询问「查 WorkBuddy 近 30 天各模型用量和积分」「用 agent_usage_prices 查千问单价」「查智谱套餐最近的额度快照」。

## v1.1 额度与费用

### Gemini

- Gemini CLI 自动读取 `~/.gemini/tmp/*/chats` 的旧 JSON 和逐行 JSONL。消息重写会按消息 ID 去重。没有本地会话的电脑可在「接入中心」导入带时间戳的 API 记录，或使用下方的采集命令。支持 `usageMetadata`、`usage_metadata` 和 CLI 的 `stats.models`。缓存读属于输入，工具提示计入输入，思考计入输出。
- 「额度与账单 → 查询账户」使用 [Gemini CLI 的 Code Assist 接口](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/code_assist/server.ts)。通过账号中心连接。旧版配置仍支持 `AGENT_USAGE_GEMINI_PROJECT` 和短期 `AGENT_USAGE_GEMINI_ACCESS_TOKEN`，过期后由使用者更新。项目必须具备对应权限。也可导入带 `buckets` 的接口结果。界面分别展示模型、数量或百分比、采样时间、重置时间，缺少的字段保持未知。这个接口属于 CLI 内部协议，可能随版本变化。
- [Gemini API](https://ai.google.dev/gemini-api/docs/rate-limits) 的 API Key 可用于自己的应用调用模型。Agent Usage 只需要调用返回的计量字段。这里的用量估价与 Code Assist 订阅、AI Studio 的项目限额属于不同口径，不能用一个接口推算另一个账户的余额。

### Antigravity

1. 安装 [Google 官方 CLI](https://antigravity.google/docs/cli/) 后在账号中心点击「打开官方登录」。若安装在非标准位置，在本机 `data/config.json` 添加键 `agy_path` 指向 agy 的绝对路径，或通过 `AGENT_USAGE_AGY` 指定。可用 `google_account_alias` 为后续主动查询和状态行快照设置不含个人信息的别名。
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

## DeepSeek Harness 原生插件

推荐使用 [Agent Usage Panel](https://github.com/nihaomengi/dsh-agent-usage-panel)。在 Harness 的「插件 → 添加插件」中输入 [`dsh-agent-usage-panel`](https://www.npmjs.com/package/dsh-agent-usage-panel)，确认安装最新稳定版并启用。

如需搜索安装，在「插件」中启用「自定义插件索引」，进入「发现」添加[公开索引](https://raw.githubusercontent.com/nihaomengi/dsh-agent-usage-panel/main/index.json)，搜索 `dsh-agent-usage-panel` 并安装。也可以直接在「添加插件」粘贴[安装包地址](https://github.com/nihaomengi/dsh-agent-usage-panel/releases/download/v1.0.13/dsh-agent-usage-panel-1.0.13.tgz)。

[查看 1.0.13 功能截图](https://github.com/nihaomengi/dsh-agent-usage-panel/blob/v1.0.13/README.md#功能截图) · [反馈问题或建议功能](https://github.com/nihaomengi/dsh-agent-usage-panel/issues/new)

面板可直接读取本机 Harness 会话，从项目、对话和子任务查到单次请求，按模型核对 Token、缓存与费用。可自选分钟级时段、切换币种和查询余额。绑定 [Agent Usage 1.4.1 Windows 版](https://github.com/nihaomengi/Agent-Usage/releases/tag/v1.4.1) 后，可在面板的「接入设置」里使用本机账号中心，并查询多个平台的额度。参见[独立插件的绑定说明](https://github.com/nihaomengi/dsh-agent-usage-panel/blob/v1.0.13/README.md#额度与接入设置)。

从插件 1.0.12 起，各环境在运行时[自动更新本地价格](https://github.com/nihaomengi/dsh-agent-usage-panel/blob/v1.0.13/README.md#每个环境自动更新模型价格)。独立模式读取 DeepSeek 官方价目，绑定模式调用本机 `prices` 命令并与工作台按日去重。断网保留上次报价，关闭应用后下次启动补查，无需另设 Codex 定时任务。

原有 [Windows 侧栏插件](plugins/deepseek-harness/README.md) 可继续使用。两个面板只需启用一个，原有 MCP 工具可以同时保留。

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

插件提供七个只读工具。可直接问「用 Agent Usage 按模型列出最近 7 天的费用，再查花费最高的会话」。模型只在获得客户端授权后通过工具看到查询结果，返回的摘要可能进入该客户端的上下文。项目仅返回目录末级名和短标识，会话使用短编号。插件本身不会拦截客户端请求。请在工作台采集或由 SDK 上报，再使用插件查询。

| 工具 | 内容 |
| --- | --- |
| `agent_usage_prices` | 传入 `q` 按模型或中文厂商名查报价，`offset` 每次增加 50 翻页 |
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

工作台的「查询账户」与 `agent-usage.exe quota` 优先使用已绑定账号，并兼容以下可选变量。不要把真实值放进仓库、报表、截图或插件清单。余额、组织累计费用、订阅可用百分比是独立指标，不能相加。

| 官方接口 | 专用环境变量 | 返回内容 |
| --- | --- | --- |
| [DeepSeek 用户余额](https://api-docs.deepseek.com/api/get-user-balance/) | `AGENT_USAGE_DEEPSEEK_KEY` | 分币种可用余额、充值及赠送余额 |
| [OpenRouter Credits](https://openrouter.ai/docs/api/api-reference/credits/get-credits) | `AGENT_USAGE_OPENROUTER_KEY` | 使用有查询权限的管理密钥，显示累计充值、消耗及差额 |
| [OpenAI Organization Costs](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs) | `AGENT_USAGE_OPENAI_ADMIN_KEY` | Admin API Key 查询 UTC 自然月内的组织费用，不能据此计算 ChatGPT 个人订阅余额 |
| [Claude 组织费用](https://platform.claude.com/docs/en/manage-claude/usage-cost-api) | `AGENT_USAGE_ANTHROPIC_ADMIN_KEY` | 本月支出，接口美分值折算为美元 |

其他平台可以复制 `config.example.json` 中的 providers 到本机数据目录的 `config.json`。仅使用自己信任的 HTTPS 地址，在账号中心输入该站专用凭据即可。配置变更后需要重新连接，原来保存的密钥不会随地址迁移。可选的 `key_env` 必须是以 `AGENT_USAGE_` 开头的**专用**变量名。`header` 可选 Authorization、x-api-key 或 api-key，`prefix` 可设空，`remaining/used/limit/reset` 为 JSON 点路径，可包含数组下标。请避免把同一密钥配置给不同站点。冷启动或刷新本地统计不会触发供应商请求。网络失败保留旧数据和采样时间。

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

## 引用与致谢

感谢以下项目的作者与维护者。项目署名仅适用于本项目制作的内容，第三方组件和资料保留各自的署名与许可。

| 来源 | 在 Agent Usage 中的用途 |
| --- | --- |
| [zJay26 / Codex Usage v3.0.0](https://github.com/zJay26/codex-usage/tree/v3.0.0) | [内置价目表](usage/catalog.json)沿用了[上游价格快照](https://github.com/zJay26/codex-usage/blob/v3.0.0/internal/pricing/catalog.json)的 17 条记录。可选账本桥接只读访问其 `usage_events` 表。原署名为 Copyright (c) 2026 Codex Usage contributors，保留 [MIT 许可全文](licenses/codex-usage-MIT.txt)。 |
| [BerriAI / LiteLLM](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json) | 内置的 11 条 Gemini 和 Claude 报价取自该价目表，各条记录保留来源链接。原署名为 Copyright (c) 2023 Berri AI，保留[上游许可全文](licenses/litellm-LICENSE.txt)。 |
| [LiteLLM](https://github.com/BerriAI/litellm)、[models.dev](https://models.dev/api.json) 和 [OpenRouter](https://openrouter.ai/api/v1/models) | [每日价格更新](usage/prices.py)分别记录各来源的报价和快照日期。 |
| [farion1231 / CC Switch](https://github.com/farion1231/cc-switch) | 可选读取代理请求记录，接入流程参考[客户端导入指南](https://github.com/farion1231/cc-switch/blob/main/docs/guides/deeplink-site-integration-guide-en.md)。 |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | [Windows 绑定版](plugins/deepseek-harness/README.md)使用宿主提供的侧栏、主面板和本机连接。 |
| [MCP 工具规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) 和 [MCP Apps](https://modelcontextprotocol.io/extensions/apps/build) | 用量查询工具和客户端交互卡片的协议依据。 |

云账户查询使用百度智能云、阿里云、腾讯云和火山引擎的官方 SDK。依赖版本见 [requirements.txt](requirements.txt)，仓库另保留[百度智能云 SDK 许可](licenses/baidu-bce-sdk-Apache-2.0.txt)和[腾讯云 SDK 许可](licenses/tencentcloud-sdk-python-Apache-2.0.txt)。
