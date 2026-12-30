# Agent Usage for DeepSeek Harness

用量分析是 Windows 版 DeepSeek Harness 的原生侧栏插件。面板使用宿主的 React、插件管理器和已登录的本机连接。它在主窗口里显示账本，无需额外启动浏览器或监听端口，也不会替换 DeepSeek 的程序文件。

> 项目署名「由gpt6.3astra生成」 · [引用与致谢](#引用与致谢)

## 使用

- 在「插件 → 已安装插件」确认 **Agent Usage · 用量分析** 已开启，然后选择侧栏「用量分析」。若侧栏收起，可在「更多」中查找。
- 默认看 DeepSeek Harness 近 7 天的记录。可切换全部 Agent、今天、近 30 天，用鼠标或方向键查看趋势。切换 Token、费用和请求次数即可改变纵轴。
- 在明细中点模型可打开该模型的会话，点会话短编号可查看最近 100 次请求。汇总包含筛选范围内的全部请求。模型、会话、项目、Agent、平台、角色、模式各取费用排行前 100 组，支持对已加载行重新排序。
- 「刷新」只重读本机账本。「同步日志」增量扫描 Agent Usage 已启用的本地来源。它不会向模型发请求。缓存读取包含在输入内，推理包含在输出内。
- 「额度」展示本地快照。请先在 Agent Usage 账号中心登录有权限的平台并查询余额。未接入、已过期或缺失的值会明确标注。DeepSeek API 余额、订阅额度和估算费用分别统计。费用按美元展示，已上报金额优先，其他记录按本地价目表估算，未计价的 Token 会单列。

## Windows 安装

适用于 Harness 0.2 系列，开发时验证了 0.2.2-rc.5。使用 Agent Usage 1.4.x Windows x64 或兼容的后续 1.x 版本。

1. 先运行一次 DeepSeek Harness 创建桌面配置。完成正在进行的任务后再退出。
2. 从[插件发行页](https://github.com/nihaomengi/Agent-Usage/releases/tag/harness-v1.0.0)下载 Windows 完整压缩包，解压到固定文件夹。请保留整个目录。首次使用可运行 `Agent-Usage\Start.cmd` 设置账号和价格。已有 Agent Usage 的用户应复用原程序和账本。
3. 在解压目录打开 PowerShell 7。首次安装可执行 `pwsh -NoProfile -File .\install_harness.ps1`。已有账本时，在这条命令末尾加上 `-Executable` 和原程序 `agent-usage.exe` 的完整路径。路径中有空格时加双引号。
4. 重新打开 Harness。安装器仅添加本地插件联接、注册信息和程序路径，输出备份目录。重复运行时不会覆盖不同的绑定。停用或移除可用 Harness 插件管理器，移除之前不要移动插件目录。

## 独立插件与开发

本目录是早期 Windows 绑定版。新用户请使用 [Agent Usage Panel](https://github.com/nihaomengi/dsh-agent-usage-panel) 和[公开索引](https://raw.githubusercontent.com/nihaomengi/dsh-agent-usage-panel/main/index.json)。旧版请使用本仓库发行页的压缩包，避免与第三方同名 npm 包混淆。直接使用源码或插件包需另外安装 Agent Usage。运行时会查找 `DSH_HOME` 下的 `dsh-agent-usage.json` 中的 `executable` 字段，默认主目录为 `~/.dsh`。未指定时从插件同级的 `agent-usage` 目录寻找程序。完整包里的安装器会自动写入该路径。

从仓库源码安装，可在仓库根目录执行以下命令，替换示例中的程序位置。

```powershell
pwsh -NoProfile -File .\scripts\install_harness.ps1 -Plugin .\plugins\deepseek-harness -Executable "D:\Apps\Agent-Usage\agent-usage.exe"
```

插件与会话中的 MCP 工具可以同时使用。插件没有前端构建步骤和第三方运行时依赖。用 `node --test tests/harness.test.mjs` 验证包声明、面板注册和访问控制，用 `npm pack ./plugins/deepseek-harness` 打包。

## 数据边界

宿主校验本机回环地址和 Harness 的所有者浏览器会话。网页请求需要同源，桌面端由受信的应用转发。没有通用命令执行、外部网址或账号写入接口。查询通过本机 Agent Usage 的标准输入输出通道完成。会话使用短编号，项目使用末级名称和短编号。不要把带有个人用量和模型信息的界面截图公开分享。

## 引用与致谢

- 本插件使用 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 的[侧栏入口](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/client/ui-sidebar/README.zh.md)、[主面板接口](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/client/ui-layout/README.zh.md)和[本机 Web 服务](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/host/webserver/README.zh.md)，界面由宿主提供的 [React](https://react.dev/) 渲染。
- 费用由 [Agent Usage 账本](https://github.com/nihaomengi/Agent-Usage#引用与致谢)提供。工作台的内置价目表引用了 [zJay26 / Codex Usage v3.0.0](https://github.com/zJay26/codex-usage/blob/v3.0.0/internal/pricing/catalog.json) 和 [BerriAI / LiteLLM](https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json) 的数据，保留 [Codex Usage contributors 的 MIT 许可](https://github.com/zJay26/codex-usage/blob/v3.0.0/LICENSE)和 [Berri AI 的许可](https://github.com/BerriAI/litellm/blob/main/LICENSE)。
