# 千问官方插件：Office 套件与深度研究

两款可以直接上架 Plugins 广场的官方插件。Office 技能基于 anthropics/skills，深度研究技能基于 google-gemini/demolab，都针对中文场景和 Qwen Code 的工具做了改写。Skill-Creator 和 Plugin-Management 直接使用 Qwen Code 自带能力，不在本目录。

| 插件 | 显示名 | 技能（调用名） | 版本 | 分类 |
|---|---|---|---|---|
| [qwen-office](qwen-office/) | 千问 Office 套件 | `qwen-office:docx`、`qwen-office:xlsx`、`qwen-office:pptx`、`qwen-office:pdf` | 1.0.0 | productivity |
| [qwen-deep-research](qwen-deep-research/) | 千问深度研究 | `qwen-deep-research:deep-research` | 1.0.0 | research |

## 目录

```
.claude-plugin/marketplace.json      marketplace 清单（Claude 插件格式，Qwen Code 可直接读取）
plugins/
  qwen-office/                       Office 套件插件包
    qwen-extension.json              Qwen Code 扩展清单（中英文显示名和简介）
    .claude-plugin/plugin.json       marketplace 安装时读取的插件清单
    skills/{docx,xlsx,pptx,pdf}/     四个技能：SKILL.md、scripts/、references/
    LICENSE  NOTICE  README.md
  qwen-deep-research/                深度研究插件包（结构同上）
  runtime/65-qwen-cjk-aliases.conf   运行环境的中文字体别名配置（不进插件包）
  tools/validate.py                  上架前检查
  tools/package.py                   打上架包
  tests/smoke_test.py                端到端冒烟测试
  tests/trigger_evals.json           技能触发评测集
  tests/fixtures/                    测试用报告样例
```

## 上游选型

| 方向 | 选用 | 理由 |
|---|---|---|
| Office | [anthropics/skills](https://github.com/anthropics/skills) `6e83444` 的 docx、xlsx、pptx、pdf | 公开的 Office 技能里最完整：OOXML 校验、修订和批注脚本、LibreOffice 重算公式、PDF 表单流程、渲染检查都有现成脚本；上游说明这四个技能支撑 Claude 的文件创建功能，并以 Apache-2.0 开源 |
| 深度研究 | [google-gemini/demolab](https://github.com/google-gemini/demolab) `6a5e364` 的 deep-research | Gemini 团队开源（Apache-2.0）的多 Agent 研究编排：拆题、并行子 Agent、综合成文，流程清晰，便于映射到 Qwen Code 的 `agent` 工具 |
| 对比过 | [openai/skills](https://github.com/openai/skills) `49f948f` | 精选技能里文档类只有 pdf（Apache-2.0），没有 docx、xlsx、pptx 和通用深度研究 |

在上游基础上补的中文能力：

- **Word**：党政机关公文版式（GB/T 9704—2012）规则与可运行示例；中文字体检查脚本；中文引号用中文字体显示。
- **Excel**：中文数字格式（万元、亿元、日期、负数）；人民币大写金额公式；三大报表科目与勾稽检查。
- **PowerPoint**：主题写入东亚字体，中文不再落到默认字体；中文字号、配色和版式建议；字体检查。
- **PDF**：自动选择可嵌入的中文字体；中文表单填写（上游脚本写中文会显示空白）；中文水印；读取 OFD 电子发票和电子公文（GB/T 33190—2016）。
- **深度研究**：中文权威来源清单和来源分级；证据规则和子 Agent 任务模板；GB/T 7714—2015 参考文献格式；引用审计脚本 `check_report.py`；医疗、法律、投资和个人信息的使用边界。

## 安装

```bash
# 1. 平台上架包（推荐）
python plugins/tools/package.py            # 先自动运行 validate.py，产物在 dist/
qwen extensions install dist/qwen-office-1.0.0.zip --consent
qwen extensions install dist/qwen-deep-research-1.0.0.zip --consent

# 2. 从 marketplace 安装（仓库地址或本地路径 + 插件名）
qwen extensions sources add <仓库地址或本地路径>
qwen extensions install <仓库地址或本地路径>:qwen-office

# 3. 开发调试：直接链接目录，改动立即生效（会提示确认安装）
qwen extensions link plugins/qwen-office
```

以上三种方式都已用 Qwen Code 0.29.3 实测。两点差异：

- 通过 zip 包或目录安装时读取 `qwen-extension.json`，按界面语言显示中文、繁体或英文名称。通过 marketplace 安装时，Qwen Code 只读取 Claude 格式清单，显示名是插件 ID（`qwen-office`），简介取 `marketplace.json` 里的中文简介。
- Qwen Code 0.29.3 从**本地目录**形式的 marketplace 安装时，会在该目录下留下一个 `plugin<哈希>` 暂存目录且不清理。从仓库副本安装，或用 git 地址安装，可以避开；建议反馈给 Qwen Code 团队修复。

## 运行环境要求

技能在会话沙箱里执行脚本，运行镜像需要预装下面的软件。SKILL.md 告诉模型这些依赖“已预装”，缺失时才临时安装；沙箱不能联网时缺失就会失败。

**系统软件**（以 Debian / Ubuntu 为例）

```bash
apt-get install -y libreoffice poppler-utils pandoc \
  fonts-noto-cjk fonts-wqy-zenhei fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea
# 可选：扫描件 OCR 和 PDF 高级操作
apt-get install -y tesseract-ocr tesseract-ocr-chi-sim ocrmypdf qpdf
```

**Node.js 包**：全局安装，并把全局目录加入 `NODE_PATH`（Node 默认不从全局目录 `require`）。

```bash
npm install -g docx pptxgenjs react react-dom react-icons sharp
export NODE_PATH="$(npm root -g)"
```

**Python 包**（Python 3.10 或更高版本）

```bash
pip install openpyxl pandas "markitdown[docx,pptx,xlsx,pdf]" pypdf pdfplumber reportlab pypdfium2 \
  pdf2image python-pptx pillow lxml defusedxml
```

**中文字体**

1. 至少装一款 **TrueType 轮廓**的中文字体（`.ttf` 或 TrueType 的 `.ttc`，例如文泉驿正黑）。reportlab 生成 PDF 时只能嵌入这类字体；思源、Noto CJK 是 CFF 轮廓，渲染 Word、PPT 没问题，但 reportlab 用不了，会退回不嵌入的 STSong-Light。
2. 安装 [`runtime/65-qwen-cjk-aliases.conf`](runtime/65-qwen-cjk-aliases.conf)，把文档里常见的“宋体、仿宋_GB2312、楷体_GB2312、方正小标宋简体、黑体、微软雅黑、等线”等字体名映射到镜像里实际安装的中文字体。不配置时，LibreOffice 会把这些字体名匹配到西文字体，再逐字回退，版面和字重都不稳定。

   ```bash
   cp plugins/runtime/65-qwen-cjk-aliases.conf /etc/fonts/conf.d/ && fc-cache -f
   fc-match "仿宋_GB2312"      # 应输出一款中文字体
   ```

3. 需要和 Windows 版式完全一致（例如公文用方正小标宋、仿宋_GB2312）时，按授权采购并安装这些字体；生成的文档会嵌入或引用它们，注意字体授权是否允许嵌入和分发。

**工具**：深度研究需要 `agent`、`web_search`、`web_fetch`；所有技能都用 `run_shell_command`、`read_file`、`write_file`。

## 上架信息

### 千问 Office 套件

| 项目 | 内容 |
|---|---|
| 插件 ID | `qwen-office` |
| 名称 | 千问 Office 套件 ｜ Qwen Office Suite |
| 一句话介绍 | 创建、编辑和分析 Word、Excel、PPT、PDF，懂中文排版和公文格式 |
| 英文介绍 | Create, edit and analyse Word, Excel, PowerPoint and PDF files, with Chinese typography built in. |
| 详细介绍 | 让 Agent 直接交付可用的 Office 文件：写报告、合同和红头公文，按修订模式改稿并加批注；做带公式和图表的报表、财务模型，金额自动转人民币大写；做演示文稿并检查版面；合并、拆分 PDF，加水印，填写中文表单，读取 OFD 电子发票。生成的文件用 Word、WPS、Excel、PowerPoint 直接打开。 |
| 分类 | 效率工具（productivity） |
| 标签 | Word、Excel、PPT、PDF、OFD、公文、报表、文档处理 |
| 示例 | 按公文格式起草一份关于开展冬季安全生产大检查的通知 ／ 把销售明细做成月度报表，金额加人民币大写 ／ 做一份 12 页的新品发布会 PPT ／ 读一下这张 OFD 电子发票，列出金额和开票日期 |
| 数据说明 | 只在会话沙箱内处理用户提供或生成的文件，不把文件发送到第三方服务。缺少依赖时会从 npm、PyPI 安装软件包。 |

### 千问深度研究

| 项目 | 内容 |
|---|---|
| 插件 ID | `qwen-deep-research` |
| 名称 | 千问深度研究 ｜ Qwen Deep Research |
| 一句话介绍 | 多个研究 Agent 并行检索、核对一手来源，产出带引用的研究报告 |
| 英文介绍 | Parallel research agents search, verify primary sources and write a cited report. |
| 详细介绍 | 适合行业与市场研究、竞品分析、技术选型、政策法规梳理和文献综述。Agent 先把问题拆成子问题，派多个研究子 Agent 并行检索，关键数字回到原始页面核实；报告结论先行，每个事实带可点击引用，单列分歧、缺口和置信度，交付前自动审计引用。配合千问 Office 套件可导出 Word。 |
| 分类 | 研究（research） |
| 标签 | 深度研究、行业研究、竞品分析、文献综述、研究报告、引用 |
| 示例 | 深度研究 2026 年国内储能行业的竞争格局 ／ 对比主流开源向量数据库并给出选型建议 ／ 梳理近三年数据跨境流动的法规要求 |
| 数据说明 | 通过联网工具访问公开网页；研究笔记和报告写在会话工作目录。不登录、不绕过付费墙；医疗、法律、投资类结论附免责声明。 |

## 发布流程

1. `python plugins/tools/validate.py`：检查清单一致性、SKILL.md 规范（名称、1024 字符以内的描述、禁止字段、引用的文件是否存在）、包内杂物、脚本语法、多个技能共用脚本是否一致。有错误时退出码为 1。
2. 在生产运行镜像里跑 `python plugins/tests/smoke_test.py`，应全部通过、没有跳过项。
3. 用 [`tests/trigger_evals.json`](tests/trigger_evals.json) 测技能触发：把每条请求发给装好插件的 Agent，统计是否调用了预期技能。建议门槛：应触发召回率不低于 90%，误触发率不高于 10%。
4. `python plugins/tools/package.py` 生成 `dist/<插件>-<版本>.zip` 和 `SHA256SUMS`（同样的输入得到同样的包，便于核对）。上传到 Plugins 广场，填写上面的上架信息。
5. 升级版本时同时修改 `qwen-extension.json`、`.claude-plugin/plugin.json`、`marketplace.json` 和各 SKILL.md 的 `metadata.version`，`validate.py` 会检查是否一致。同步上游时，对比 NOTICE 里记录的上游提交，再合并改动。

## 测试报告

测试日期 2026-12-03。环境：Linux、Qwen Code 0.29.3、LibreOffice 24.2.7.2、Poppler 24.02、pandoc 3.1.3、Node.js 22.23、Python 3.13、docx 9.16.2、pptxgenjs 4.0.1、pypdf 6.17.0、reportlab 5.0.1、openpyxl 3.1.5、pdfplumber 0.11.10；中文字体只有文泉驿正黑。

**自动化测试**：`smoke_test.py` 10 项全部通过，`validate.py` 0 错误。

| 测试 | 内容 | 结果 |
|---|---|---|
| validate | 两个插件、5 个技能的清单和规范检查 | 通过 |
| docx-gongwen | 公文示例生成 → OOXML 校验 → 中文字体检查 → 渲染为 2 页，单页页码居右、双页居左，版记在末页 | 通过 |
| docx-font-check | 中文用西文字体（Arial）时检查脚本报错 | 通过 |
| pptx-theme | 主题写入配色和东亚字体，主题名中的 `&` 正确转义，通过校验并渲染 | 通过 |
| xlsx-rmb-upper | 从 cn-finance.md 取出大写金额公式，LibreOffice 重算后 15 个金额（含 0、负数、角分零位、亿级）全部正确 | 通过 |
| pdf-cjk-font | reportlab 中文 PDF 可提取文字，中文字体已嵌入 | 通过 |
| pdf-form-cjk | 可填写表单和不可填写表单都能填入中文；表单页面可渲染成图片检查 | 通过 |
| pdf-ofd | 合成 OFD 的元数据、页面文字（模板层在前）、发票标引；非 OFD 文件返回退出码 2 | 通过 |
| research-audit | 合格报告 0 错误；问题报告查出 9 个错误（缺失引用、链接不一致、占位文字、示例域名、缺章节等）；未填写的模板不通过 | 通过 |
| qwen-install | zip 包安装后中文名称和 5 个技能都正确；marketplace 安装后技能齐全 | 通过 |

**人工检查**：公文渲染后逐项量了版心、发文机关标志、红色分隔线、页码位置，符合 GB/T 9704—2012；PPT、Excel、PDF 的输出都渲染成图片目视检查过；安装了字体别名配置后重跑渲染测试，结果一致。

**未覆盖，上线前需要补**：

1. **真实模型评测**：本环境没有模型 API，没有跑带模型的端到端任务和触发评测。请用 `trigger_evals.json` 和典型任务（每个技能 5–10 个）做一轮评测。
2. **真实 OFD 样本**：OFD 只用合成文件测过。请用各地电子发票（含全电发票）、电子公文样本回归，重点看标引字段和阅读顺序。
3. **Word、WPS 实机打开**：渲染检查用的是 LibreOffice；请在 Word 和 WPS 里打开公文、PPT 样例各确认一次（中文引号宽度、字体替换）。
4. **生产字体**：本环境只有文泉驿正黑。正式镜像装好字体和别名配置后，重跑 `smoke_test.py` 并目视检查公文版式。
5. **`check_report.py --fetch`**：本环境的网络策略拦截了大部分外部网站，只用 npm 仓库验证过可访问链接返回 200、不存在的链接返回 404。

## 来源与许可

- 本目录代码和文档以 Apache-2.0 发布。上游来源、改动说明和运行时依赖的许可证见各插件的 NOTICE。
- 参考标准：GB/T 9704—2012《党政机关公文格式》、GB/T 7714—2015《信息与文献 参考文献著录规则》、GB/T 33190—2016《电子文件存储与交换格式 版式文档》。
