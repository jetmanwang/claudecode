# Qwen Code vs Claude Code：功能对比与能力差距

调研日期：2026-12-01

## 0. 版本与资料口径

- **Qwen Code**：v0.29.1（2026-11-29 发布，npm `latest`）。另有 Qwen Code 1.0 Preview，合并了 Qoder 的 agent harness；官方说明接口和配置在稳定前可能变化，且目前暂停接收社区 PR（预计 2026 年 12 月之后恢复）。资料来自 QwenLM/qwen-code 仓库 main 分支（2026-12-01）的 README、CHANGELOG、`docs/users`、`docs/developers/roadmap.md`。
- **Claude Code**：v2.1.333（2026-11-30 发布，npm `latest`；`stable` 通道为 2.1.330）。资料来自 code.claude.com 官方文档与 changelog。
- 模型与基准测试数据来自厂商自报或第三方评测，单独标注出处。
- 一个背景：Qwen Code 官方 roadmap 写明的目标就是 “Catch up with Claude Code's product functionality”。它的 Mods 文档也写明实现的是 “a small subset of the Claude Code Mod API”。

## 1. 结论

1. **单机 Agent 能力，Qwen Code 已基本追平。** 子 Agent、Plan 模式、分类器自动审批、allow/ask/deny 权限规则、Skills、MCP、Hooks、自动记忆、/goal、/loop、worktree、回退、多 Agent 代码审查、/autofix-pr、Agent Teams、动态工作流、Code Mode，Qwen Code 都有对应实现。只是不少还标着实验或需手动开启。
2. **差距集中在“单机以外”**：
   - 云端托管与跨设备连续性（最大）；
   - 团队级 PR 自动化服务；
   - 企业治理与用量管控；
   - 安全沙箱纵深；
   - 扩展体系深度；
   - 成熟度；
   - 高难度工程任务上的模型能力。
3. **Harness 本身差距不大。** 第三方用同一个模型测 13 个编码 harness，Terminal-Bench 2.1 上 Claude Code 74.7%（第 4），Qwen Code 72.8%（第 10）。模型层面，在更接近真实工程的 SWE-bench Pro 上，Qwen3.8-Max（67.7）仍落后 Claude Fable 5（80.0）约 12 分（厂商自报），而 Claude 现在已更新到 Fable 5.2 / Opus 5.5。
4. **Qwen Code 有自己的领先项**：开源、可接任意模型（含本地模型）、多模型 Arena、国内 IM 渠道、图片生成、实时语音、Java SDK、兼容多家插件格式、价格。

## 2. 逐项对比

图例：✅ 已具备｜🧪 实验 / 预览 / 需手动开启｜◐ 部分具备｜— 未见

### 2.1 Agent 核心

| 能力 | Claude Code | Qwen Code | 判断 |
|---|---|---|---|
| 子 Agent | ✅ 前台/后台、可恢复、Agent View 统一管理 | ✅ 前台/后台，完成后可常驻 | 持平 |
| Agent Teams | 🧪 实验，默认关闭 | 🧪 实验，默认关闭；leader 最多分配 3 条独立工作流 | 持平 |
| 动态工作流 | ✅ Workflow 工具，可单独停止某个运行中的 agent | 🧪 需开启 `tools.workflowsEnabled` | Claude 更成熟 |
| Code Mode（写代码批量调工具） | 🧪 实验 | 🧪 实验（`tools.codeModeOnly`） | 持平 |
| /goal 持续目标 | ✅ | ✅ 独立 verifier 判定 + token 预算 | 持平 |
| 权限模式 | 6 种：default / acceptEdits / plan / auto / dontAsk / bypassPermissions | 5 种：plan / default / auto-edit / auto / yolo | 持平 |
| 分类器自动审批 | ✅ auto mode | ✅ Auto Mode | 持平 |
| 权限规则 | allow / ask / deny；可限定只认托管规则；`denyInsteadOfPrompting` | allow / ask / deny；roadmap 仍把“权限系统优化”列为待做 | Claude 略强 |
| 回退 | `/rewind`：代码与对话一起回到检查点 | `/restore`（文件）+ `/rewind`（对话） | 持平 |
| 上下文 | 1M 上下文、自动压缩、`/context` | `/compress`、`/context detail`、常驻上下文成本分析 | 持平 |
| 记忆 | CLAUDE.md、rules、自动记忆 | QWEN.md / AGENTS.md、rules、自动记忆，另可接 Mem0 外部记忆 | 持平 |
| 第二意见 | ✅ advisor 工具 | ✅ `/advisor` | 持平 |
| 多模型同题对比 | — | 🧪 Agent Arena：多个模型各自在独立 worktree 里做同一任务，比较后合并胜者 | Qwen 独有 |

### 2.2 扩展体系

| 能力 | Claude Code | Qwen Code | 判断 |
|---|---|---|---|
| Skills | ✅ 含 MCP 服务器提供的 skills（beta） | ✅ 含 `/learn` 把文档或代码提炼成技能、`/curator` 维护技能库 | 持平 |
| MCP | ✅ OAuth、elicitation、MCP tasks 后台执行、企业托管 MCP 白名单 | ✅ 含 OAuth | Claude 更深 |
| Hooks 事件 | 34 个 | 23 个 | Claude 更全 |
| Hooks 类型 | 5 种：command / http / prompt / agent / mcp_tool | 4 种：command / http / function（仅会话级）/ prompt | Claude 更全 |
| Mods（改界面和行为的 TypeScript 扩展） | ✅ 完整 API：界面渲染、键盘事件、会话读写、模型调用、OTEL 上报 | 🧪 只实现 Claude Code Mod API 的一小部分，默认关闭 | Claude 明显领先 |
| 插件与市场 | ✅ 官方市场、插件依赖、插件 evals、用量度量、组织级启用和锁定 | ✅ 扩展系统；可直接安装 Claude Code 插件、Gemini CLI 扩展、Qoder 插件、Agent Plugins v1 | 兼容面 Qwen 广，治理 Claude 强 |
| LSP 代码智能 | ✅ 内置 LSP 工具 + 代码智能插件 | 🧪 实验，需开启 | Claude 更成熟 |

Hooks 事件差异：

- **Claude 有、Qwen 没有**：ConfigChange、CwdChanged、DirectoryAdded、Elicitation、ElicitationResult、PreModelSwitch、PostModelSwitch、PreSkillShellCommand、Setup、TaskCreated、TaskCompleted、TeammateIdle、WorktreeCreate、WorktreeRemove。
- **Qwen 有、Claude 没有**：SessionDelete、TodoCreated、TodoCompleted。

### 2.3 入口与使用体验

| 能力 | Claude Code | Qwen Code | 判断 |
|---|---|---|---|
| 终端 | ✅ | ✅（Ink / OpenTUI 两套渲染） | 持平 |
| IDE | VS Code 扩展、JetBrains 插件 | VS Code Companion、Zed（ACP）、JetBrains（ACP） | 持平 |
| 桌面端 | Claude Desktop 的 Code 标签：本地和云端会话、Dispatch、定时任务、iOS 模拟器测试、内置浏览器 | Tauri 外壳包住 Web Shell，运行本地 daemon | Claude 领先 |
| 网页 | claude.ai/code，云端会话 | `qwen serve` 本地 Web Shell（🧪） | Claude 领先 |
| 手机 | Claude App（iOS/Android）的 Code 标签；推送通知 | 同一 Wi-Fi 下扫码共享本机会话，或把 daemon 暴露出去后用手机浏览器访问 Web Shell；Android 外壳是开发版，后台连接和原生通知“仍待开发”；没有 iOS 原生应用 | Claude 明显领先 |
| IM | Slack、Claude Tag；Channels 支持 Telegram / Discord / iMessage（研究预览） | Telegram、钉钉、微信、企业微信、飞书、QQ、Email、GitHub、GitLab、通用 Webhook | Qwen 覆盖更广 |
| 浏览器操作 | Claude in Chrome | Browser Use（macOS/Linux，Chrome 125+） | 持平 |
| 电脑操作 | ✅ | ✅ cua-driver（MCP），也能给 Claude Code / Codex 用 | 持平 |
| 语音 | 语音听写 | 语音输入 + 🧪 Qwen Live 实时语音对话 | Qwen 领先 |
| 图片生成 | — | ✅ 内置 `image_gen` 工具 | Qwen 独有 |
| SDK | TypeScript、Python | TypeScript、Python、Java | Qwen 多 Java |
| Headless / 结构化输出 | ✅ | ✅ | 持平 |
| 界面语言 | 可设置回复语言 | 界面多语言（含中文）+ 回复显示翻译 | Qwen 领先 |

### 2.4 云端与跨设备

| 能力 | Claude Code | Qwen Code | 判断 |
|---|---|---|---|
| 托管云端会话 | ✅ Anthropic 托管 VM；网页、手机、桌面、终端都能发起；关电脑继续跑 | — 没有接入官方托管服务（coder.qwen.ai 是独立产品）；有 🧪 自托管 Managed Agent 参考实现（Java 控制面 + MySQL + Hosted Harness，Kubernetes 档位不在验收范围） | Claude 明显领先 |
| 云端环境配置 | 网络四档、域名白名单、网络密钥（Agent 看不到 key）、setup 脚本快照缓存、组织共享环境 | 自托管时自行搭建 | Claude 领先 |
| 本地 ↔ 云端迁移 | `claude --cloud`、`claude --teleport`、`claude -p … --cloud <id>` | — | Claude 独有 |
| 远程接管本地会话 | Remote Control：经 Anthropic 中继，任意网络可用，手机和网页同步 | `qwen serve` 暴露端口 + token，或同一 Wi-Fi 扫码 | Claude 领先 |
| 多会话编排 | Projects：一个协调对话 + 多个并行云端线程 + Overview 状态面板 | Agent Teams（本地实验）；Agent Board（同机文件协作） | Claude 领先 |
| 定时任务 | 本地 `/loop`；云端定时任务支持 cron、API、GitHub 事件触发 | 本地 `/loop` + cron（会话内，退出即消失）；IM 渠道有持久调度 | Claude 领先 |
| 会话分享 | 链接分享云端或远程会话 | Web Shell 本地会话管理 | Claude 领先 |
| 产出物 | Artifacts：发布到 claude.ai，可分享、评论、实时拉取连接器数据 | Web Shell 本地 Artifacts 面板 | Claude 领先 |
| 自托管执行 | Self-hosted environments（Team/Enterprise 公测） | 🧪 Managed Agent 自托管 | Claude 已产品化 |

### 2.5 PR 与团队工作流

| 能力 | Claude Code | Qwen Code | 判断 |
|---|---|---|---|
| 本地代码审查 | `/code-review`（支持 REVIEW.md） | `/review`：最多 16 个并行 agent + 分片验证 + 反向审计；可发 PR 行内评论、`--fix`、`--resume` | 持平 |
| 深度审查 | Ultrareview（云端多 agent） | `/review --effort high` | 接近 |
| PR 自动跟进 | `/ship`、`/steward`、`/autofix-pr`；PR Steward 在云端跑（Team/Enterprise 公测） | `/autofix-pr`：在你本地会话里盯 PR，用你自己的 git / gh 身份 | Claude 领先（有托管版） |
| 自动审 PR 服务 | Code Review：GitHub App 自动审每个 PR，按严重度分级，出 check run（Team/Enterprise） | 需自己运行 GitHub 渠道或 qwen-code-action | Claude 领先 |
| 审批策略 | Claude Approvals：在 `.claude/approvals.yml` 里规定谁必须批准 | — | Claude 独有 |
| PR 验证 | — | `/verify-pr`：在 microVM 中验证并附截图证据 | Qwen 独有 |
| CI 集成 | GitHub Actions、GitLab CI/CD | qwen-code-action | Claude 略广 |
| 安全扫描 | Claude Security（全库扫描）、写代码时的安全提示 | `/review` 的安全维度 | Claude 领先 |

### 2.6 安全与企业治理

| 能力 | Claude Code | Qwen Code | 判断 |
|---|---|---|---|
| 命令级沙箱 | macOS / Linux / WSL2 都有；文件范围 + 按域名的出网白名单（本地代理） | 只有 Linux 有（bwrap/landlock，需管理员配置，出网只能整体开或关）；macOS/Windows 只能把整个 CLI 放进 Seatbelt/Docker/Podman | Claude 领先 |
| 默认安全姿态 | — | daemon 默认监听本机且不鉴权，本机任何进程都能调用全部 API（含执行代码） | Qwen 需加固 |
| 策略下发 | 托管设置 + 从 claude.ai 后台下发的服务端设置；托管 MCP 白名单；插件锁定 | 系统级 settings 文件、operator 作用域 | Claude 领先 |
| 用量与成本 | 分析看板、`/usage`、网关预算上限 | roadmap 中 “Costs”“Dashboard” 仍为待做 | Claude 领先 |
| 可观测 | OpenTelemetry 指标、事件、链路 | OTLP telemetry | 接近 |
| 身份与网关 | SSO、Claude apps gateway（OIDC、预算策略）、企业管理控制台 | — | Claude 领先 |
| 合规 | 零数据保留、HIPAA、审计日志、Compliance API | 开源可自部署（数据可不出域） | 路线不同 |

### 2.7 模型与开放性

| 能力 | Claude Code | Qwen Code | 判断 |
|---|---|---|---|
| 可用模型 | 仅 Claude：Fable 5.2、Opus 5.5、Sonnet 5.5、Haiku 5.5 等，均为 1M 上下文；支持 fast mode | 任意：OpenAI / Anthropic / Gemini / Qwen 协议，本地 Ollama / vLLM，运行时切换 | Qwen 更开放 |
| 开源 | 否 | Apache-2.0 | Qwen |
| 计费 | Claude 订阅或 API | Qwen 账号订阅（Plus/Pro）、阿里云 Coding Plan / Token Plan、API key；DashScope 批处理半价 | Qwen 更便宜 |

## 3. 主要能力差距（站在 Qwen Code 一侧看）

1. **云端托管与跨设备连续性（差距最大）**
   - Claude Code 的任务可以在托管 VM 里跑，关电脑继续；可在手机上看进度和审批；终端与云端之间可以互相迁移会话；还能用 Projects 同时调度多个云端线程。
   - Qwen Code 的一切都跑在用户自己的机器或自建 daemon 上。手机端只有同一 Wi-Fi 扫码和开发版 Android 外壳，没有推送通知。托管栈（Managed Agent）是实验性的自托管参考实现。
2. **团队级 PR 自动化服务**
   - Claude 有 Code Review（每个 PR 自动审）、PR Steward（云端修 CI、冲突和评审意见）、Claude Approvals（按策略决定谁要批准），面向 Team/Enterprise。
   - Qwen 的 `/review`、`/autofix-pr`、`/verify-pr` 本身很强，但都要从某个人的本地会话或自建渠道里发起，没有组织级托管服务。
3. **企业治理**
   - Claude：服务端下发策略、托管 MCP、插件锁定、SSO、网关预算、用量看板、审计与合规 API。
   - Qwen：只有系统级配置文件和 OTLP。“Costs”“Dashboard”“权限系统优化”仍在 roadmap 待做列表里。
4. **安全纵深**
   - Claude 的命令级沙箱覆盖 macOS / Linux / WSL2，能按域名控制出网。
   - Qwen 的命令级沙箱只在 Linux 上有，出网只能整体开关；daemon 默认不鉴权。
5. **扩展体系深度**
   - Hooks：34 个事件 / 5 种类型 vs 23 个事件 / 4 种类型。
   - Mods：完整 API vs 实验性子集。
   - 插件：Claude 有 evals、度量和组织治理。
6. **成熟度**
   - Qwen 有大量实验或需手动开启的功能：Agent Teams、Arena、动态工作流、LSP、Web UI 与 daemon、Managed Agent、Mods、Qwen Live、Code Mode。
   - roadmap 里“跨平台兼容（Windows 等）”仍在进行中。
   - 1.0 Preview 在合并 Qoder 的 harness，接口可能变化，目前暂停接收社区 PR。
7. **模型能力**
   - 在高难度真实工程任务上（SWE-bench Pro），Qwen 旗舰模型仍落后 Claude 顶级模型约 12 分（厂商自报，对比的还是上一代 Fable 5）。
   - 在 Terminal-Bench 2.1 上两边接近。
   - Qwen Code 也能接 Claude 模型，所以“Qwen Code + Claude 模型”的组合在模型这一项上没有劣势。

## 4. Qwen Code 领先或独有的地方

- 开源（Apache-2.0），可接任意模型并在运行时切换，包括本地模型。
- Agent Arena：多模型同题对比、选优合并。
- 国内 IM 全覆盖：钉钉、企业微信、飞书、微信、QQ，另有 Email、GitHub、GitLab。
- 多模态：内置图片生成、Qwen Live 实时语音、图片/音视频输入。
- 生态兼容：可直接安装 Claude Code 插件、Gemini CLI 扩展、Qoder 插件、Agent Plugins v1。
- Java SDK；DashScope 批处理半价；界面多语言与回复显示翻译。
- 本地 microVM 里验证 PR（`/verify-pr`）。
- 价格：Qwen3.8-Max 约 $2 / $6 每百万 token；Claude Opus 5.5 为 $4 / $20，Sonnet 5.5 为 $2 / $10。

## 5. 补差距的优先级建议

1. **托管云端会话 + 手机端**：与 coder.qwen.ai 打通，做 `--cloud` / `--teleport` 式迁移，补 iOS/Android 应用和推送通知。
2. **组织级代码托管 App 服务**：自动审 PR、托管版 autofix、审批策略；同时支持 GitHub、云效 Codeup、GitLab。
3. **企业治理**：服务端下发策略、用量与成本看板、SSO（钉钉 / 阿里云 RAM）、预算上限。
4. **安全**：macOS/Windows 的命令级沙箱、按域名出网控制、daemon 默认鉴权。
5. **成熟度**：把实验特性转正，补齐 Windows，平稳完成 1.0 的 harness 合并。

## 6. 资料来源

Qwen Code：

- [QwenLM/qwen-code 仓库（README、CHANGELOG、docs）](https://github.com/QwenLM/qwen-code)
- [Qwen Code roadmap](https://github.com/QwenLM/qwen-code/blob/main/docs/developers/roadmap.md)
- [Qwen Code 1.0 Preview](https://github.com/QwenLM/qwen-code/tree/v1.0.0-preview)
- [@qwen-code/qwen-code（npm）](https://www.npmjs.com/package/@qwen-code/qwen-code)

Claude Code：

- [Claude Code changelog](https://code.claude.com/docs/en/changelog)
- [Features overview](https://code.claude.com/docs/en/features-overview)
- [Hooks reference](https://code.claude.com/docs/en/hooks)
- [Sandboxing](https://code.claude.com/docs/en/sandboxing)
- [Claude Ship](https://code.claude.com/docs/en/claude-ship)
- [Code Mode](https://code.claude.com/docs/en/code-mode)
- [Claude Code on the web](https://code.claude.com/docs/en/claude-code-on-the-web)
- [@anthropic-ai/claude-code（npm）](https://www.npmjs.com/package/@anthropic-ai/claude-code)

基准测试：

- [Terminal-Bench 2.1：13 个编码 harness 同一模型对比（Agentfield）](https://agentfield.ai/benchmarks/terminal-bench-2-1)
- [Qwen3.8-Max: Features, Benchmarks, and Pricing（DataCamp）](https://www.datacamp.com/blog/qwen3-8-max)
