---
name: docx
description: "创建、读取、编辑 Word 文档（.docx / .dotx / .doc）时使用。包括：把报告、方案、合同、公文（红头文件、通知、请示）、会议纪要、简历、信函等写成 Word 文件；修改或审阅已有文档（修订模式、批注、查找替换、插图、调格式、加目录页眉页码）；提取或整理 .docx 里的内容。用户说“写个 Word”“出一份文档”“按公文格式排版”“帮我改这份合同并保留修订”时都应触发。Use for any Word/.docx task: create, edit, redline, comment, extract. 不用于 PDF、Excel、PPT、在线文档 API 或与文档无关的编程。"
license: Apache-2.0. Complete terms in LICENSE.txt
metadata:
  version: "1.0.0"
  upstream: "anthropics/skills@6e83444 skills/docx (modified by Qwen Team)"
---

# Word 文档（.docx）的创建、编辑与分析

`.docx` 是由 XML 文件组成的 ZIP 包。按任务选方法：

| 任务 | 方法 |
|---|---|
| **新建**文档 | 写 `docx`（npm）脚本，见“用 docx-js 新建：坑点” |
| **编辑**已有文档 | 解包 → 直接编辑 `word/document.xml` → 打包（docx-js 打不开已有文件） |
| **读取**内容 | `pandoc -t markdown file.docx` |
| **中文公文**（红头文件、通知、请示、报告、函） | 先读 `references/gongwen.md`（GB/T 9704 版式要点），再改用 `references/gongwen-example.js` |

> 下文脚本路径都相对于本 skill 目录（加载 skill 时给出的 Base directory）。用 `run_shell_command` 执行时拼成绝对路径。

## 用 docx-js 新建：坑点

`docx` 已预装，直接 `require('docx')`；只有 require 失败时才 `npm install docx`。模型熟悉它的 API，这里只列容易出错的地方：

- **页面默认 A4**（宽 11906、高 16838，单位 DXA，1440 = 1 英寸），中文文档保持 A4。美国 Letter 为 `{ width: 12240, height: 15840 }`。
- **横向**：传竖向尺寸，再加 `orientation: PageOrientation.LANDSCAPE`，docx-js 会自己交换宽高。
- **表格要设两处宽度**：表格的 `columnWidths` 和每个单元格的 `width`，都用 `WidthType.DXA`（PERCENTAGE 在部分在线文档里会错乱）。各列宽之和等于表格宽度。
- **表格底纹**用 `ShadingType.CLEAR`，不要用 `SOLID`（会渲染成黑色）。
- **列表**不要直接写“•”，用 `numbering` 配置加 `LevelFormat.BULLET`。
- **`ImageRun` 必须写 `type:`**（`"png"`、`"jpg"` 等）。
- **`PageBreak` 必须放在 `Paragraph` 里。**
- **不要用 `\n` 换行**，每段一个 `Paragraph`。
- **标题样式**：用到的每一级（`title`、`heading1`、`heading2`…）都要在 `styles` 里写明字体、字号、`spacing.before` 和 `after`（即使为 0）以及 `keepNext`，内置样式一个都没设。
- **目录（TOC）**：标题必须用内置 `HeadingLevel.*`；自定义标题样式要设 `outlineLevel`，否则进不了目录。
- **不要用表格当分隔线**，用段落下边框。
- **点引导线 / 同一行右对齐**：在 `TextRun` 里用 `PositionalTab`（`alignment: PositionalTabAlignment.RIGHT`，`leader: PositionalTabLeader.DOT`），不要用一串点或空格凑。

## 中文排版（中文文档必读）

- **中文字体放在 `eastAsia` 槽里。** Word 按字符类别选字体：西文用 `ascii` / `hAnsi`，中文用 `eastAsia`。`font: "宋体"` 这种字符串会把所有槽设成同一个字体，可以用；要中西文分开时传对象：

  ```js
  const BODY = { ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia: "仿宋", cs: "Times New Roman", hint: "eastAsia" };
  // styles.default.document.run: { font: BODY, size: 32 }   // size 单位是半磅：32 = 16pt = 三号
  ```

  只给西文字体（如 `font: "Arial"`）时，中文会落到 Word 的默认中文字体，各台电脑显示不一致。
- **`hint: "eastAsia"`**：引号“”、省略号……、破折号——这类中西文共用的标点，Word 默认用西文字体显示成半角。中文正文的字体对象加上 `hint: "eastAsia"`，Word 会改用中文字体。LibreOffice 预览会忽略 hint，图片里的引号仍是半角，这不是文档的问题，不要为此改字符。
- **字体名写标准中文名**（宋体、黑体、仿宋、楷体、微软雅黑）或用户指定的字体。本环境预览用的是替代字体，字形和用户电脑上不同属正常。
- **字号对照**（docx-js 的 `size` 写半磅数）：

  | 字号 | 磅值 | size |
  |---|---|---|
  | 初号 / 小初 | 42 / 36 | 84 / 72 |
  | 一号 / 小一 | 26 / 24 | 52 / 48 |
  | 二号 / 小二 | 22 / 18 | 44 / 36 |
  | 三号 / 小三 | 16 / 15 | 32 / 30 |
  | 四号 / 小四 | 14 / 12 | 28 / 24 |
  | 五号 / 小五 | 10.5 / 9 | 21 / 18 |

- **首行缩进 2 字**：`indent: { firstLine: 磅值 × 2 × 20 }`（单位 DXA；三号 16pt → 640，小四 12pt → 480）。
- **固定行距**：`spacing: { line: 磅值 × 20, lineRule: LineRuleType.EXACT }`（例如 28.9 磅 → 578）。
- **中文编号**：自动编号要“一、二、三”时，`format` 直接写字符串 `"chineseCounting"`（docx-js 的 `LevelFormat` 枚举里没有这一项），并设 `suffix: LevelSuffix.NOTHING`，否则编号后面会多一个制表位。公文各级标题序号（一、（一）1.（1））直接写在标题文字里，不用自动编号。
- **标点与日期**：中文正文用全角标点；日期写“2026年12月3日”，公文成文日期的月、日不补零。

## 检查输出

写完 `.docx` 后，渲染成图片亲眼看：

```bash
zip -d output.docx '*/' >/dev/null || true   # 删除 ZIP 里的目录项：经云端协同服务打开时，Word 曾拒绝带目录项的文件
python scripts/office/soffice.py --headless --convert-to pdf output.docx
pdftoppm -jpeg -r 100 output.pdf page
ls page-*.jpg   # 然后用 read_file 逐页查看图片
```

`pdftoppm` 会按总页数给页码补零（`page-01.jpg` … `page-12.jpg`）。

再跑两项机器检查：

```bash
python scripts/office/validate.py output.docx      # XSD 等结构校验
python scripts/check_cjk_fonts.py output.docx      # 中文是否都落在明确的中文字体上
```

## 编辑已有文档

旧版 `.doc` 先转换：`python scripts/office/soffice.py --headless --convert-to docx file.doc`。WPS 的 `.wps` 文件也先试同一条命令；转换失败就请用户在 WPS 里另存为 `.docx`。

```bash
python3 -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall('unpacked')" doc.docx   # 不要用 unzip：它会还原符号链接，外来文件不可信
python scripts/merge_runs.py unpacked/   # 合并碎片化的 run，方便查找文字
# 直接编辑 unpacked/word/document.xml —— 不要重新格式化或美化缩进
(cd unpacked && rm -f ../out.docx && zip -XrDy ../out.docx .)
python scripts/office/validate.py out.docx --original doc.docx   # XSD 检查；--auto-repair 可修常见问题
# 修订模式？加 --author "<修订人名字>"，检查每处改动都带了修订标记
```

Word 会把一段文字拆成很多 `<w:r>`（修订编号、拼写检查标记等），文档里看到的一句话在 XML 里常常不是连续字符串。`merge_runs.py` 只合并格式相同的相邻 run，不改内容和显示效果；也可以直接处理 `.docx`：`python scripts/merge_runs.py doc.docx -o merged.docx`。

**修订（tracked changes）**：做修订时，用 `--author "<修订人名字>"` 校验（需要同时给 `--original`）。它会报出所有没包在 `<w:ins>` / `<w:del>` 里的改动——这种遗漏很容易发生，而且在“接受全部修订”的视图里看不出来。

- 把 run 包在 `<w:ins>` / `<w:del>` 里，带上 `w:id`、`w:author`、`w:date` 属性。
- `<w:del>` 里的文字元素是 `<w:delText>`，不是 `<w:t>`。
- 删除的段落标记（`<w:pPr><w:rPr><w:del w:id=".." w:author=".." w:date=".."/></w:rPr></w:pPr>`）表示“把本段并入下一段”。所以整段删除 = 这个标记 + 每个 run 外面包 `<w:del>`。
- `<w:del/>` 必须排在 rPr 其他子元素前面，顺序由 schema 强制。

生成接受全部修订后的干净版本：`python scripts/accept_changes.py in.docx out.docx`。

接受被删除的段落标记时，Word 会把这一段并到下一段，所以 run 全部被删的段落会消失。`accept_changes.py` 和 `pandoc --track-changes=accept` 不一定做到，两者的失败方式一样：删掉文字，但留下一个空段落；如果原段落有自动编号，就会显示成一个空项目符号。

- `pandoc --track-changes=accept` 从不合并段落。
- `accept_changes.py`（基于 LibreOffice）能正确合并，除非被删段落后面紧跟一个空的间隔段落。

任一视图里出现空项目符号，是该视图造成的，不是文档本身有问题。段落删除请直接检查 XML。

## 批注

批注需要六个互相关联的文件，用脚本处理。要同时编辑 `document.xml` 时用目录模式（少一次解包打包），否则直接处理 `.docx`：

```bash
# 针对已解包的目录（同时要放置锚点时优先用这个）
python scripts/comment.py unpacked/ "违约金上限偏低"
python scripts/comment.py unpacked/ "同意" --parent 0

# 直接针对 .docx
python scripts/comment.py contract.docx "违约金上限偏低" -o annotated.docx
```

批注作者默认是“Qwen”；用户希望以自己或单位的名义批注时，加 `--author "张三" --initials "张"`。

脚本会写入 `comments.xml`、`commentsExtended.xml`、`commentsIds.xml`、`commentsExtensible.xml`、关系文件和内容类型，批注 ID 自动分配。然后它会打印 `<w:commentRangeStart>` / `<w:commentRangeEnd>` / `<w:commentReference>` 片段，把它们加进 `word/document.xml`，批注才会锚定到具体文字上——放好锚点之前，批注存在但看不见。

## 依赖

`docx`（npm，已预装，require 失败才安装）· `pandoc` · LibreOffice（`soffice`）· `pdftoppm`（Poppler）· Python：`defusedxml`、`lxml`
