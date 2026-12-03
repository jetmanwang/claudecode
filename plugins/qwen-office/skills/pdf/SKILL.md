---
name: pdf
description: "处理 PDF 和 OFD 文件时使用：读取、提取 PDF 文字和表格；合并、拆分、旋转页面；加水印（如“内部资料”）；新建 PDF（报告、证书、票据）；填写 PDF 表单；加密、解密；提取图片；识别扫描件内容；读取 OFD 版式文件（电子发票、电子公文）的文字和发票字段。用户提到 .pdf / .ofd 文件、发票报销、或要求输出 PDF 时都应触发。Use for any PDF task (read, extract, merge, split, rotate, watermark, create, fill forms, encrypt, OCR) and for reading Chinese OFD files such as e-invoices."
license: Apache-2.0. Complete terms in LICENSE.txt
metadata:
  version: "1.0.0"
  upstream: "anthropics/skills@6e83444 skills/pdf (modified by Qwen Team)"
---

# PDF 与 OFD 处理指南

本文件覆盖常用的 PDF 操作。高级功能、JavaScript 库和更多示例见 `REFERENCE.md`；要填写 PDF 表单，先读 `FORMS.md` 并照做。

> 下文脚本路径都相对于本 skill 目录（加载 skill 时给出的 Base directory）。用 `run_shell_command` 执行时拼成绝对路径。

## 按任务选工具

| 任务 | 工具 |
|---|---|
| 提取文字 | `pdftotext -layout`（中文最稳）或 pdfplumber |
| 提取表格 | pdfplumber `extract_tables()` |
| 合并、拆分、旋转、加密 | pypdf |
| 新建文档类 PDF（报告、公文、合同） | 先用 **docx** 技能生成 Word，再 `soffice` 转 PDF，见“新建 PDF” |
| 新建程序化 PDF（证书、票据、标签、批量套打） | reportlab + `scripts/cjk_fonts.py` |
| 扫描件、截图型 PDF | 渲染成图片后用 `read_file` 直接看，见“扫描件” |
| 填写表单 | 见 `FORMS.md`；**填中文时最后一步用 `scripts/fill_form_cjk.py`**（原脚本的西文字体显示不了中文） |
| OFD（电子发票、电子公文） | `scripts/ofd.py`，见“OFD 文件” |

## 快速开始

```python
from pypdf import PdfReader, PdfWriter

reader = PdfReader("document.pdf")
print(f"页数：{len(reader.pages)}")

text = ""
for page in reader.pages:
    text += page.extract_text()
```

## Python 库

### pypdf：基础操作

#### 合并

```python
from pypdf import PdfWriter, PdfReader

writer = PdfWriter()
for pdf_file in ["doc1.pdf", "doc2.pdf", "doc3.pdf"]:
    reader = PdfReader(pdf_file)
    for page in reader.pages:
        writer.add_page(page)

with open("merged.pdf", "wb") as output:
    writer.write(output)
```

#### 拆分

```python
reader = PdfReader("input.pdf")
for i, page in enumerate(reader.pages):
    writer = PdfWriter()
    writer.add_page(page)
    with open(f"page_{i+1}.pdf", "wb") as output:
        writer.write(output)
```

#### 读取元数据

```python
reader = PdfReader("document.pdf")
meta = reader.metadata
print(f"标题：{meta.title}")
print(f"作者：{meta.author}")
print(f"主题：{meta.subject}")
print(f"创建工具：{meta.creator}")
```

#### 旋转页面

```python
reader = PdfReader("input.pdf")
writer = PdfWriter()

page = reader.pages[0]
page.rotate(90)  # 顺时针旋转 90 度
writer.add_page(page)

with open("rotated.pdf", "wb") as output:
    writer.write(output)
```

### pdfplumber：提取文字和表格

#### 按版面提取文字

```python
import pdfplumber

with pdfplumber.open("document.pdf") as pdf:
    for page in pdf.pages:
        print(page.extract_text())
```

#### 提取表格

```python
with pdfplumber.open("document.pdf") as pdf:
    for i, page in enumerate(pdf.pages):
        for j, table in enumerate(page.extract_tables()):
            print(f"第 {i+1} 页 表 {j+1}：")
            for row in table:
                print(row)
```

#### 表格合并导出到 Excel

```python
import pandas as pd

with pdfplumber.open("document.pdf") as pdf:
    all_tables = []
    for page in pdf.pages:
        for table in page.extract_tables():
            if table:  # 跳过空表
                all_tables.append(pd.DataFrame(table[1:], columns=table[0]))

if all_tables:
    pd.concat(all_tables, ignore_index=True).to_excel("extracted_tables.xlsx", index=False)
```

### 中文提取的常见问题

- **提取出乱码、方框或空白**：PDF 里的字体缺少 Unicode 映射（ToUnicode），任何文字提取工具都拿不到正确的字。改为渲染成图片后用 `read_file` 看（见“扫描件”）。
- **字与字之间多出空格**：字间距较大的 PDF，pdfplumber 会把每个字当成一个词。改用 `pdftotext -layout`，或给 pdfplumber 调大容差：`page.extract_text(x_tolerance=1.5)`。
- **竖排、多栏**：提取顺序可能错乱，先渲染看版面，再按区域裁切提取（`page.crop((x0, top, x1, bottom)).extract_text()`）。

## 新建 PDF

### 文档类：Word 转 PDF（中文首选）

报告、公文、合同这类以文字为主、需要分页排版的文档，先用 **docx** 技能写出 `.docx`（中文字体、公文格式在那里都有说明），再转换：

```bash
python <docx 技能目录>/scripts/office/soffice.py --headless --convert-to pdf report.docx
```

LibreOffice 会处理中文字体回退并把字体嵌入 PDF，排版比手写 reportlab 可靠得多。本 skill 目录下没有 `soffice.py`，用 docx、xlsx 或 pptx 技能里的那份。

### 程序化：reportlab

证书、票据、标签、批量套打这类需要精确定位的 PDF 用 reportlab。**reportlab 自带的字体没有中文**，中文会变成黑块或空白，一定先注册中文字体：

```python
import sys
sys.path.insert(0, "<本 skill 目录>/scripts")
from cjk_fonts import register_cjk_font
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak

FONT = register_cjk_font()   # 自动找可嵌入的中文字体；找不到时用 STSong-Light（不嵌入）
title = ParagraphStyle("title", fontName=FONT, fontSize=20, leading=28, alignment=1)
body = ParagraphStyle("body", fontName=FONT, fontSize=12, leading=20, firstLineIndent=24, wordWrap="CJK")

doc = SimpleDocTemplate("report.pdf", pagesize=A4)
story = [Paragraph("报告标题", title), Spacer(1, 12), Paragraph("正文内容……", body), PageBreak()]
doc.build(story)
```

- **中文段落设 `wordWrap="CJK"`**：按汉字断行，并遵守避头尾规则（句号、逗号不出现在行首）。
- **首行缩进二字**：`firstLineIndent` = 字号 × 2。
- **粗体**：中文字体通常没有独立的粗体，`<b>` 不会变粗（`register_cjk_font` 已把粗体映射到同一字体，避免报错）。强调用字号、颜色或另注册一个黑体类字体。
- **用户提供了字体文件**：`register_cjk_font(path="用户字体.ttf")`。只支持 TrueType 轮廓的 `.ttf` / `.ttc`；思源 / Noto CJK 这类 `.otf` 不行，先请用户提供 TTF 版本或改走 Word 转 PDF。
- **字体版权**：嵌入 PDF 等于分发字体。优先用开源字体（文泉驿、思源等）或用户确认有授权的字体，不要擅自嵌入商业字体。
- 生成后用 `pdffonts report.pdf` 确认中文字体在 `emb` 列是 `yes`（STSong-Light 兜底时是 `no`，在没有中文字体的电脑上可能显示不出来，要告诉用户）。

canvas 直接绘制：

```python
from reportlab.pdfgen import canvas
c = canvas.Canvas("hello.pdf", pagesize=A4)
width, height = A4
c.setFont(FONT, 14)
c.drawString(72, height - 72, "你好，世界")
c.line(72, height - 84, 300, height - 84)
c.save()
```

#### 上标和下标

**不要在 reportlab PDF 里用 Unicode 上下标字符**（₀₁₂₃₄₅₆₇₈₉、⁰¹²³⁴⁵⁶⁷⁸⁹）。内置字体没有这些字形，会显示成黑块。在 Paragraph 里用 XML 标签：

```python
chemical = Paragraph("H<sub>2</sub>O", body)
squared = Paragraph("x<super>2</super> + y<super>2</super>", body)
```

canvas 绘制的文字（不是 Paragraph）手动调整字号和位置，不要用 Unicode 上下标。

## 命令行工具

### pdftotext（poppler-utils）

```bash
pdftotext input.pdf output.txt            # 提取文字
pdftotext -layout input.pdf output.txt    # 保留版面
pdftotext -f 1 -l 5 input.pdf output.txt  # 只提取第 1–5 页
```

### qpdf / pdftk（如果有）

先 `command -v qpdf pdftk` 看有没有；没有就用上面的 pypdf 写法，不要为此安装。

```bash
qpdf --empty --pages file1.pdf file2.pdf -- merged.pdf      # 合并
qpdf input.pdf --pages . 1-5 -- pages1-5.pdf                # 拆出第 1–5 页
qpdf input.pdf output.pdf --rotate=+90:1                    # 第 1 页旋转 90 度
qpdf --password=mypassword --decrypt encrypted.pdf out.pdf  # 去除已知密码
pdftk file1.pdf file2.pdf cat output merged.pdf             # pdftk 合并
```

## 常见任务

### 扫描件、截图型 PDF

先判断是不是扫描件：`pdftotext` 输出为空或几乎为空，或 `pdffonts` 没有列出任何字体，就是图片型 PDF。

**读内容**：渲染成图片，用 `read_file` 逐页看，直接理解和转写（中文识别效果通常比传统 OCR 好）：

```bash
pdftoppm -png -r 150 scanned.pdf page        # 页数多时用 -f / -l 分批
ls page-*.png
```

转写时保持原文，看不清的字标注“[无法辨认]”，不要猜。表格按行列转写，金额、日期、编号逐字核对。

**生成可搜索的 PDF（加文字层）**：需要 OCR 引擎。环境里有 `ocrmypdf` 时：`ocrmypdf -l chi_sim+eng scanned.pdf searchable.pdf`；只有 `tesseract` 时用 pytesseract，并确认装了中文语言包（`tesseract --list-langs` 里有 `chi_sim`）。都没有就告诉用户这一步需要安装 OCR 组件，不要擅自安装系统软件。

### 加水印

```python
import io, sys
sys.path.insert(0, "<本 skill 目录>/scripts")
from cjk_fonts import register_cjk_font
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

def make_watermark(text, width, height, font):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    c.setFont(font, 28)
    c.setFillColorRGB(0.6, 0.6, 0.6)
    c.setFillAlpha(0.25)
    for x in range(-200, int(width) + 200, 220):        # 平铺、倾斜 30 度
        for y in range(-200, int(height) + 200, 160):
            c.saveState(); c.translate(x, y); c.rotate(30); c.drawString(0, 0, text); c.restoreState()
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]

reader = PdfReader("document.pdf")
writer = PdfWriter()
font = register_cjk_font()
for page in reader.pages:
    w, h = float(page.mediabox.width), float(page.mediabox.height)
    page.merge_page(make_watermark("内部资料 严禁外传", w, h, font))
    writer.add_page(page)
with open("watermarked.pdf", "wb") as output:
    writer.write(output)
```

页面尺寸不一样时，按每页尺寸生成水印（上面已经这样做）。

### 提取图片

```bash
pdfimages -j input.pdf output_prefix   # 输出 output_prefix-000.jpg、output_prefix-001.jpg …
```

### 加密

```python
from pypdf import PdfReader, PdfWriter

reader = PdfReader("input.pdf")
writer = PdfWriter()
for page in reader.pages:
    writer.add_page(page)
writer.encrypt("userpassword", "ownerpassword")   # 打开密码、权限密码
with open("encrypted.pdf", "wb") as output:
    writer.write(output)
```

密码不要写进回复以外的任何地方（文件名、日志）。

## OFD 文件

OFD 是国家标准 GB/T 33190 的版式文件格式，电子发票（含数电票）、电子公文、电子档案常用。它是一个 ZIP 包，文字存在 XML 里，可以直接读：

```bash
python scripts/ofd.py info  发票.ofd   # 文档信息、页数、页面尺寸、字体、签章数量、附件、标引类型（JSON）
python scripts/ofd.py text  发票.ofd   # 按页输出文字，包含模板页上的固定文字，按阅读顺序排列
python scripts/ofd.py tags  发票.ofd   # 自定义标引解析成文字，电子发票的发票号码、开票日期、金额、购买方等字段在这里（JSON）
```

- 发票报销、对账这类任务，优先用 `tags` 拿结构化字段，再用 `text` 核对；两者不一致时以 `text` 里的版面文字为准并告诉用户。
- `ofd.py` **不验证电子签章的真伪**。用户问发票真伪，告诉他们到国家税务总局全国增值税发票查验平台查验。
- 需要看版面（盖章位置、手写批注）时：当前没有内置的 OFD 渲染器。请用户提供同一份文件的 PDF 版（电子发票一般同时提供 PDF 和 OFD），或在本机用 OFD 阅读器打开。
- 不要把 OFD 改扩展名当 PDF 处理，两者是完全不同的格式。

## 速查

| 任务 | 最佳工具 | 命令 / 代码 |
|------|-----------|--------------|
| 合并 | pypdf | `writer.add_page(page)` |
| 拆分 | pypdf | 每页一个文件 |
| 提取文字 | pdftotext / pdfplumber | `pdftotext -layout`、`page.extract_text()` |
| 提取表格 | pdfplumber | `page.extract_tables()` |
| 新建文档类 PDF | docx 技能 + soffice | Word 转 PDF |
| 新建程序化 PDF | reportlab | `register_cjk_font()` 后用 Canvas 或 Platypus |
| 命令行合并 | qpdf（如果有） | `qpdf --empty --pages ...` |
| 扫描件 | pdftoppm + read_file | 渲染后直接看 |
| 填写表单 | pypdf / `fill_form_cjk.py` | 见 `FORMS.md`，中文用 `fill_form_cjk.py` |
| OFD | `scripts/ofd.py` | `info` / `text` / `tags` |

## 更多

- pypdfium2 的高级用法、JavaScript 库（pdf-lib）、问题排查：见 `REFERENCE.md`
- 填写 PDF 表单：按 `FORMS.md` 的步骤做

## 依赖

`pypdf`、`pdfplumber`、`reportlab`、`pypdfium2`、`pandas`（pip，已预装）· `pdftotext`、`pdftoppm`、`pdfimages`、`pdffonts`（Poppler）· 可选：`pdf2image`（`convert_pdf_to_images.py` 优先使用，没装时改用 `pypdfium2`）、`qpdf`、`pdftk`、`ocrmypdf` / `tesseract`（含 `chi_sim` 语言包）
