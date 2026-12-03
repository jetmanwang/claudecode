# 千问 Office 套件（qwen-office）

创建、编辑和分析 Word、Excel、PowerPoint、PDF 文件的官方技能，针对中文排版、党政机关公文和 WPS 兼容做了优化。

## 包含的技能

| 技能 | 调用名 | 主要能力 | 中文增强 |
|---|---|---|---|
| Word | `qwen-office:docx` | 新建报告、方案、合同、简历等 Word 文档；修订模式改稿、批注；查找替换、插图、目录、页眉页码；提取内容 | 党政机关公文版式（GB/T 9704—2012）示例与规则；中文字体检查；中文引号按中文字体显示 |
| Excel | `qwen-office:xlsx` | 新建和修改表格、公式、图表、财务模型；清洗数据；格式互转；用 LibreOffice 重算并检查公式错误 | 万元、亿元、日期、负数等中文格式；人民币大写金额公式；三大报表科目与勾稽检查 |
| PowerPoint | `qwen-office:pptx` | 从零做演示文稿、按模板改稿、读取和提取内容、渲染缩略图检查版面 | 主题写入中文（东亚）字体；中文字号、配色和版式建议；中文字体检查 |
| PDF 与 OFD | `qwen-office:pdf` | 提取文字和表格；合并、拆分、旋转；水印；加密解密；新建 PDF；填写表单；识别扫描件 | 嵌入中文字体生成 PDF；中文表单填写；中文水印；读取 OFD 电子发票和电子公文 |

模型根据用户的话自动选用技能；也可以用斜杠命令直接调用，例如 `/qwen-office:docx`。

## 用法示例

- 按公文格式起草一份《关于开展冬季安全生产大检查的通知》，发文机关是××市应急管理局
- 帮我改这份合同，改动保留修订痕迹，并在违约条款加批注
- 把这份销售明细做成月度报表：按区域汇总、算同比，金额列加人民币大写
- 做一份 12 页的新品发布会 PPT，用中国红配色
- 把这三个 PDF 合并，每页加“内部资料”水印
- 读一下这张 OFD 电子发票，列出发票号码、金额和开票日期

## 安装

```bash
# 平台上架包
qwen extensions install qwen-office-1.0.0.zip
# 从插件仓库的 marketplace 安装
qwen extensions install <仓库地址或本地路径>:qwen-office
```

## 运行环境

技能在沙箱里运行脚本，需要预装：

- LibreOffice（`soffice`）、Poppler（`pdftoppm`、`pdftotext`、`pdffonts`）、pandoc
- Node.js 和全局 npm 包 `docx`、`pptxgenjs`（装在别处时设置 `NODE_PATH`）
- Python 3.10 或更高版本，以及 `openpyxl`、`pandas`、`markitdown`、`pypdf`、`pdfplumber`、`reportlab`、`pypdfium2`、`python-pptx`、`Pillow`、`lxml`、`defusedxml`
- TrueType 格式的中文字体和字体别名配置，见 [运行环境要求](../README.md#运行环境要求)
- 可选：`tesseract`（含 `chi_sim` 语言包）、`ocrmypdf`、`qpdf`

缺少 npm 或 Python 包时，技能会先尝试安装；沙箱不能联网时请预装。

## 已知限制

- 渲染检查用 LibreOffice，和 Word、WPS 的显示可能有细微差别，例如中文引号宽度。交付以 Word、WPS 打开为准。
- 公文按 GB/T 9704—2012 的通用要求排版；单位有自己的模板时以单位模板为准。
- OFD 只读取文字、元数据和发票标引，不验证电子签章，也不生成 OFD。
- 扫描件识别依赖 OCR 组件或模型看图，复杂表格的识别结果需要人工核对。

## 许可证

Apache-2.0。基于 anthropics/skills 的 docx、xlsx、pptx、pdf 技能改写，来源和改动见 [NOTICE](NOTICE)。
