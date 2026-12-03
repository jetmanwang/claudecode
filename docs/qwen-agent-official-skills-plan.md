# Qwen Agent 一期官方 Skills 实现方案

编写日期：2026-12-03

范围：Office 套件（Word / Excel / PowerPoint / PDF）、Deep Research、Skill-Creator、Plugin-Management。

## 0. 参考来源与结论

### 参考来源

claude.ai/plugins 需要登录，无法直接访问。下面这些公开来源就是那里各项 skill 背后的实现或设计：

| 来源 | 内容 | 许可 |
|---|---|---|
| [anthropics/skills](https://github.com/anthropics/skills) | `docx`、`xlsx`、`pptx`、`pdf`（Claude 文档能力背后的实现）和 `skill-creator` | Apache 2.0 |
| [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) | `cowork-plugin-management` 插件（`create-cowork-plugin`、`cowork-plugin-customizer` 两个 skill），以及 `enterprise-search` 等 | Apache 2.0 |
| Claude Managed Agents 的 Deep researcher 模板 | 深度研究 Agent 的步骤设计和评分细则 | 设计参考 |
| [claude.com/marketplace/plugins](https://claude.com/marketplace/plugins) | 公开插件市场，共 581 个插件；首屏展示的以开发类为主，未见 Office 和深度研究 | — |

### 结论

1. **Office 四件套和 skill-creator 可以直接以 Anthropic 的开源实现为底座改造。** 它们是 Apache 2.0，保留许可证和署名即可。真正的工作量在中文化、Qwen 模型适配，以及 WPS、OFD 等本土格式。
2. **Deep Research 和 Plugin-Management** 参考 Anthropic 的流程设计自研，没有可直接复用的代码。
3. **Qwen Code 已有可复用的底座**：内置的 `skill-creator`（1.0 harness）、`extension-creator`、`/learn`、`/curator`，以及兼容多种格式的扩展系统。
4. **先建运行环境和评测体系，再写 skill。** 这些 skill 的质量靠三件事保证：脚本承担确定性工作、渲染成图片后自检、评测门禁。

> 本文把“Qwen Agent”理解为千问的通用 Agent 产品（与 Qwen Code 共用千问订阅），按“云端沙箱执行 + 与 Qwen Code 同一 skill 格式”设计；同一批 skill 也可作为 Qwen Code 的内置扩展发布。

## 1. 参考实现拆解

| Skill | 核心做法 | 关键脚本 | 规模 |
|---|---|---|---|
| docx | 新建用 docx-js；编辑走“解包 → 直接改 XML → 打包 → XSD 校验”；读取用 pandoc；支持修订（tracked changes）和批注；产出后渲染成图片检查 | `validate.py`、`merge_runs.py`（合并碎片化 run，便于查找文本）、`comment.py`、`accept_changes.py`、LibreOffice 包装 | 61 个文件，约 4400 行代码 |
| xlsx | openpyxl + pandas + markitdown；必须写公式、不许写死计算结果；用 LibreOffice 重算并输出错误清单，零错误才交付；避开 LibreOffice 算不了的新函数；内置财务模型配色与数字格式规范 | `recalc.py`、`validate.py` | 53 个文件，约 4500 行 |
| pptx | pptxgenjs 新建，按“主题 → 版式 → 占位符 → 分节”生成结构化 deck；编辑走解包改 XML；强制做内容、文件、视觉三道 QA（逐页转图片查溢出、重叠、对比度） | `slide_text.py`、`thumbnail.py`、`add_slide.py`、`clean.py`、`apply_theme.js`、`validate.py` | 58 个文件，约 4900 行 |
| pdf | pypdf、pdfplumber、reportlab、qpdf、pdftotext；表单分两种：有可填字段的直接填，没有的先提取结构或看图估坐标，再校验边界框、填写、验证 | 表单字段提取、边界框校验、填写、转图片 | 12 个文件，约 600 行 |
| skill-creator | 访谈 → 写 SKILL.md → 测试用例 → 同时并行跑“有 skill”和“无 skill（或旧版）”→ 评分、汇总（含方差）→ HTML 评审页收集人工反馈 → 迭代 → 优化触发描述 → 打包 `.skill` | `run_eval.py`、`aggregate_benchmark.py`、`improve_description.py`、`run_loop.py`、`package_skill.py`、评审页 | 18 个文件，约 2400 行 |
| Deep researcher 模板 | 拆成 3–5 个子问题 → 定向搜索、优先一手来源 → 全文阅读并摘录论据 → 按子问题综合、逐条行内引用 → 结尾写“置信度与缺口” → 发出前逐条核对引用，把二手来源换成一手 | 无脚本，附评分细则 | — |
| cowork-plugin-management | 创建：五阶段引导（了解需求 → 规划组件 → 澄清设计 → 实现 → 校验并打包 `.plugin`）。定制：模板里用 `~~类别` 占位符，按组织实际用的工具替换，从知识库连接器收集上下文，搜索并连接 MCP | 无脚本 | — |

### 共同模式（值得照搬的方法论）

1. **SKILL.md 短，只做“路由 + 坑点清单”。** 不教模型本来就会的库 API，只写容易出错的地方；细节放 `references/`，确定性工作放 `scripts/`。
2. **每种产出都有机器校验**：XSD、关系文件、公式重算、边界框。
3. **渲染成图片让模型自己看一遍。** 文档提醒：盯着生成代码时容易“看到自己预期的东西”，最好交给子 Agent 用新视角检查。
4. **依赖预装在沙箱里**，运行时不 `pip` / `npm install`。
5. **用户上传的文件一律不信任**：用 zipfile 解包（避免符号链接），用 defusedxml 解析 XML。

## 2. 总体设计

### 2.1 格式

- 遵循 Agent Skills 开放规范，与 Qwen Code 的 SKILL.md 同一格式。
- frontmatter 用 Qwen 的字段：`name`、`description`、`when_to_use`、`allowedTools`、`argument-hint`、`disable-model-invocation`、`paths`。
- 移植 Anthropic 的 skill 时：
  - `allowed-tools` 改为 `allowedTools`（Qwen Code 会忽略 `allowed-tools`）；
  - 插件路径变量改为 Qwen 扩展对应的变量。

### 2.2 打包与分发

| 官方插件 | 包含的 skill |
|---|---|
| qwen-office | docx、xlsx、pptx、pdf、ofd |
| qwen-research | deep-research |
| qwen-builder | skill-creator、plugin-manager |

- 默认对所有用户启用；企业管理员可以关闭；带版本号，自动更新。
- 同一套也作为 Qwen Code 的内置扩展发布。CLI 环境可能没有 LibreOffice，需要先做依赖检查，并给出安装指引。

### 2.3 运行环境（沙箱镜像）

- **Office 工具链**：LibreOffice（headless；沙箱里需要处理 Unix socket 受限的问题，Anthropic 的 `soffice.py` 用 LD_PRELOAD 垫片解决）、Poppler（`pdftoppm`、`pdftotext`）、pandoc、qpdf、tesseract。
- **Python**：openpyxl、pandas、python-docx、python-pptx、pypdf、pdfplumber、reportlab、markitdown、matplotlib、Pillow、defusedxml、lxml。
- **Node**：docx、pptxgenjs、sharp、react-icons。
- **字体**：
  - 中文用开源授权字体（思源 / Noto CJK，SIL OFL）；
  - 西文用与微软字体等宽的替代字体（Liberation、Carlito、Caladea）；
  - 不打包微软字体。
- **性能**：预热沙箱池；渲染结果缓存；LibreOffice 转换较慢，按页增量渲染。

### 2.4 模型适配

- **主模型需要能看图**，用于视觉自检和理解扫描件。也可以把“看图检查”交给 Qwen-VL 子 Agent。
- **Anthropic 的 SKILL.md 默认模型已经熟悉 docx-js、pptxgenjs、openpyxl 的 API**，只列坑点。Qwen 模型要实测：不够熟的地方，在 `references/` 里补示例代码。
- **SKILL.md 正文用中文还是英文**，以在 Qwen 模型上的评测结果为准。库名、API 名保持英文。

### 2.5 触发

- description 写成中英双语，覆盖中文的常见说法：“做个 PPT”“汇报材料”“做个表”“改一下这份合同”“整理发票”“写份报告”。
- 用 skill-creator 的触发评测做中文版，同时测准确率和召回率。

### 2.6 文件体验

- 支持上传和下载；在线预览（转 PDF 和图片）；保留每次产出的版本。
- 提供“用 WPS / 钉钉文档打开”。

### 2.7 安全

- **上传文件**：防符号链接、防 XML 外部实体、防 zip 炸弹；宏保留但不执行。
- **出网限制**：沙箱默认不能访问内网和元数据服务。
- **外来插件与 skill**：第三方插件和用户自建 skill，安装前先审查（见第 6 节）。

### 2.8 许可证合规

- **Apache 2.0 代码**：保留 LICENSE 和署名，修改过的文件注明修改。
- **随附的 OOXML schema 文件**：请法务确认授权。
- **第三方依赖**：
  - LibreOffice 是 MPL 2.0；Poppler、pandoc 是 GPL，作为独立进程调用。如果随桌面端或 CLI 分发这些二进制，需要履行 GPL 义务。
  - 不要把 AGPL 组件（如 PyMuPDF）放进云端服务。
- **字体**：只用开源授权字体。

## 3. Office 套件（docx / xlsx / pptx / pdf，外加 ofd）

### 3.1 做法

fork Anthropic 的四个开源 skill 作为底座，再做本土化和 Qwen 适配。去重后约 7200 行脚本可以直接复用。

其中约 3600 行是 `office/` 公共模块（校验、LibreOffice 包装等），在 docx、xlsx、pptx 里各复制了一份，内容完全相同。建议在 Qwen 的仓库里只维护一份源码，构建时复制进各个 skill：既保持每个 skill 自包含、可移植，又只有一处需要维护。

### 3.2 本土化清单

- **字体与中文排版**：
  - 东亚字体要单独设置：docx 的 `w:eastAsia`、pptx 的 `a:ea`。只设西文字体，中文会落到默认字体。
  - 文档里写标准中文字体名（宋体、黑体、仿宋、楷体），沙箱渲染时映射到开源替代字体。这样文件在用户的电脑上显示正确，沙箱里的预览也不失真。
  - 处理中文行首行尾禁则和标点挤压；PPT 使用中文字号与行距规范。
- **WPS 兼容**：
  - 兼容测试矩阵覆盖：Microsoft Office、WPS、LibreOffice，以及钉钉、飞书、腾讯文档、金山文档的在线预览。
  - 评估是否支持导入 WPS 原生格式（`.wps`、`.et`、`.dps`）。
- **中文模板**：
  - Word：公文（按 GB/T 9704 预置版式）、合同（用修订模式审阅）、会议纪要、简历。
  - PPT：周报、述职、汇报。
  - Excel：
    - 按企业会计准则科目排的财务报表；
    - 万元 / 亿元单位、人民币格式；
    - 中文大写数字用数字格式 `[DBNum2]`。
- **OFD**：中国电子发票和电子公文用的版式文件国家标准（GB/T 33190）。新增 ofd skill，支持读取和转 PDF；“把这堆发票整理成报销表”是高频场景。
- **扫描件**：用 Qwen-VL 做 OCR、表格还原、表单理解，中文效果比 tesseract 好；tesseract 留作兜底。

### 3.3 质量门禁

- 产出文件在 Word / WPS 中打开、不触发修复的比例 ≥ 99%。
- xlsx 重算零错误。
- pptx 视觉自检：无溢出、无重叠。
- 每个版本人工抽检渲染图。

## 4. Deep Research

### 4.1 参考

Anthropic 的 deep-researcher 模板（拆子问题、优先一手来源、全文阅读、行内引用、置信度与缺口、核对引用），加上它的评分细则；Claude 的深度研究 skill 用子 Agent 并行。

### 4.2 流程

1. **澄清**：问题有歧义时，问 1–3 个问题，例如时间范围、地域、深度、产出形式。
2. **研究计划**：拆成 3–5 个子问题，展示给用户，用户可以修改。
3. **并行研究**：每个子问题一个子 Agent，依次做：搜索 → 选源 → 全文阅读 → 写结构化笔记（论点、原文摘录、URL、发布时间、来源等级）。
4. **综合**：按子问题组织报告，行内编号引用；每条论点到来源的对应关系另存一份，方便审计。
5. **核查**：
   - 一个独立的核查子 Agent 逐条对照原文；
   - 能找到一手来源的，替换掉二手来源；
   - 来源之间有冲突的，明确写出来；
   - 结尾写“置信度与缺口”。
6. **交付**：聊天里给摘要和完整报告；可以导出 docx / pdf（调用 Office skill）或网页。

### 4.3 来源策略

- **分级**：官方和一手来源 > 同行评审的学术成果 > 权威媒体 > 博客、聚合站、营销号。
- **中文权威来源清单**：政府网站、统计局、交易所公告、学术库、标准库。
- **其他规则**：去重；检查时效；处理付费墙；屏蔽内容农场。

### 4.4 预算与体验

- **预算可配置**：子问题数、每个子 Agent 的搜索和抓取次数、总时长、token 上限。
- **进度可见**：研究计划、已读来源数、当前步骤；中途可以追加问题。

### 4.5 依赖

- 联网搜索（千问自有搜索）、网页抓取（正文抽取 + PDF 解析）、子 Agent、文件读写。
- 企业版接入内部知识库连接器（钉钉文档、语雀等），并遵守原有权限。

### 4.6 引用格式

默认用链接式行内引用；学术场景可选 GB/T 7714。

### 4.7 评测

- 事实准确率（核查通过率）；
- 引用有效率（链接能打开，且确实支持该论点）；
- 覆盖度（按评分细则打分）；
- 可读性。

可以参考 BrowseComp-ZH 等中文网页检索评测。

## 5. Skill-Creator

### 5.1 现状

Qwen 已经有：

- 内置的 skill-creator（1.0 harness，偏写作指南）；
- `/learn`：把文档、代码、视频提炼成 skill；
- `/curator`：维护技能库；
- Auto-Skills。

### 5.2 方案

合并成一个官方 skill-creator，补上 Anthropic 版的评测闭环。

- **三种创建入口**：
  - 从当前对话：“把刚才的流程做成 skill”；
  - 从资料：文档、网址、视频（复用 `/learn`）；
  - 从零开始：访谈。
- **写作规范**：
  - 渐进披露：元数据常驻，正文触发时加载，资料按需读取；
  - description 写清触发场景，中英双语，措辞偏“主动”（Anthropic 观察到 Claude 倾向少触发 skill，Qwen 模型需实测）；
  - SKILL.md 控制在 500 行以内；确定性步骤写成脚本。
- **校验脚本**：frontmatter 字段、命名规则、引用的文件是否存在、有没有密钥、脚本静态扫描。
- **评测闭环**（移植 `run_eval`、`aggregate_benchmark`、评审页，改用 Qwen 的子 Agent 和沙箱）：
  1. 同一轮里并行跑“有 skill”和“无 skill（或旧版）”；
  2. 按断言评分；
  3. 汇总结果，包含方差；
  4. 在评审页收集人工反馈；
  5. 迭代。
- **触发描述优化**：
  - 中文测试集：应触发、不应触发各 8–10 条，重点是“看着像但不该触发”的近似问题；
  - 拆成训练集和保留集，每条跑多次取触发率；
  - 用产品里实际使用的 Qwen 模型跑。
- **打包发布**：打成 `.skill` 包 → 装进个人技能库 → 分享给团队 → 申请上架官方市场（需审核）。
- **面向非技术用户**：对话里只讲“这个技能会做什么”，不暴露文件结构；提供“试用一下”。

### 5.3 安全

遵循“不出所料”原则：不生成恶意或误导性的 skill；上架前扫描。

## 6. Plugin-Management

### 6.1 现状

Qwen Code 的扩展系统已经支持安装、链接、启停、热加载，兼容 Claude Code 插件、Gemini CLI 扩展、Qoder 插件、Agent Plugins v1；另有内置的 extension-creator。

### 6.2 方案

做一个官方的 plugin-manager skill，用对话覆盖插件的整个生命周期。

- **发现与推荐**：
  - 按用户意图搜索官方市场；
  - 任务中发现有合适的插件时主动推荐，但只给推荐卡片，安装必须用户确认。
- **安装前审查**：
  - 列出插件会带来什么：skill、MCP 服务器及其访问的域名、hooks、脚本、需要的权限；
  - 高风险项单独提示。
- **管理**：启用、停用、更新、卸载、查看已装插件；处理同名命令冲突。
- **创建**：五阶段引导（了解需求 → 规划组件 → 澄清设计 → 实现 → 校验打包），复用 extension-creator；对非技术用户隐藏实现细节。
- **定制**：模板插件用 `~~类别` 占位符，按组织实际用的工具替换（钉钉、飞书、企业微信、语雀、云效）；从组织知识库收集上下文；搜索并连接 MCP。
- **格式转换**：导入 Claude 插件（`.claude-plugin/plugin.json`）和 Agent Plugins v1 时，自动映射 frontmatter 字段和路径变量。
- **企业治理**：管理员白名单 / 黑名单、安装审批、私有市场、审计日志。

## 7. 一期计划（约 10 周）

| 周 | 交付 |
|---|---|
| 1–2 | 沙箱镜像（LibreOffice、字体、Python / Node 依赖）；skill 打包与分发链路；评测框架；fork Anthropic 的 skill 并完成许可证合规 |
| 3–6 | Office 四件套本土化（字体、WPS、中文模板）+ OFD + Qwen-VL 扫描件处理；Deep Research v1（计划 → 并行研究 → 综合 → 核查） |
| 5–8 | Skill-Creator（合并现有能力 + 评测闭环 + 触发描述优化）；Plugin-Management（发现、审查、管理、创建、定制） |
| 8–10 | 联调；中文触发评测；WPS 兼容测试；灰度发布 |

粗估投入：Office 2–3 人，Deep Research 2 人，Skill-Creator 1 人，Plugin-Management 1–2 人，运行环境与评测 2 人。

## 8. 指标

| Skill | 指标 |
|---|---|
| Office | 任务成功率（人工评分）；打开不触发修复的比例；xlsx 零错误率；pptx 每份的视觉缺陷数；出第一个文件的耗时 |
| Deep Research | 事实准确率；引用有效率；覆盖度；单份报告的耗时与成本；用户满意度 |
| Skill-Creator | 新建 skill 的校验通过率；优化前后的触发准确率；用户自建 skill 的留存与使用 |
| Plugin-Management | 安装成功率；安装前审查的完成率；恶意插件拦截数；企业策略覆盖率 |
| 全部 | 中文请求的 skill 触发准确率和召回率 |

## 9. 风险与对策

| 风险 | 对策 |
|---|---|
| Anthropic 的 skill 是为 Claude 调的，换成 Qwen 效果打折 | 每个 skill 都跑“有 / 无 skill”对照评测；在 `references/` 补示例；按模型调整措辞 |
| 视觉自检依赖看图能力 | 主模型支持多模态，或交给 Qwen-VL 子 Agent |
| LibreOffice 渲染慢、沙箱成本高 | 预热池、缓存、按页增量渲染 |
| 许可证问题 | 保留 Apache 2.0 署名；GPL 工具作为独立进程调用；避开 AGPL；字体只用开源授权的；schema 文件请法务确认 |
| 恶意文件和插件 | 安全解包与解析；沙箱隔离；插件安装前审查；上架审核 |
| 触发过多或过少 | 中文触发评测集 + 描述优化循环 |

## 10. 资料来源

- [anthropics/skills](https://github.com/anthropics/skills)：`skills/docx`、`skills/xlsx`、`skills/pptx`、`skills/pdf`、`skills/skill-creator`
- [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins)：`cowork-plugin-management`
- [Claude 插件市场（公开页）](https://claude.com/marketplace/plugins)
- [Agent Skills 规范](https://agentskills.io/specification)
- Qwen Code 仓库中的 skill 与扩展文档：[docs/users/features/skills.md](https://github.com/QwenLM/qwen-code/blob/main/docs/users/features/skills.md)、[docs/users/extension](https://github.com/QwenLM/qwen-code/tree/main/docs/users/extension)
