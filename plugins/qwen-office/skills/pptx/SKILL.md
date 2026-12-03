---
name: pptx
description: "只要涉及 .pptx / .potx 文件就使用，无论作为输入、输出还是两者：做汇报 PPT、路演 / 融资 BP、培训课件、述职报告、项目方案演示；读取、解析、提取任意 .pptx 的文字（哪怕之后用在邮件或摘要里）；修改、更新已有演示文稿；合并或拆分幻灯片；处理模板（.potx）、版式、演讲者备注、批注。用户提到“PPT”“幻灯片”“演示文稿”“deck”“slides”或给出 .pptx 文件名时都应触发。Use whenever a .pptx/.potx file is created, read, edited or touched in any way."
license: Apache-2.0. Complete terms in LICENSE.txt
metadata:
  version: "1.0.0"
  upstream: "anthropics/skills@6e83444 skills/pptx (modified by Qwen Team)"
---

# PowerPoint 演示文稿（.pptx）的创建、编辑与分析

`.pptx` 是由 XML 文件组成的 ZIP 包。按任务选方法：

| 任务 | 方法 |
|---|---|
| **新建** | 写 `pptxgenjs` 脚本（见“坑点”），除非用户只要一份随手用的草稿，否则按[结构化演示文稿](#结构化演示文稿)来做 |
| **编辑**已有文稿或套用模板 | 解包 → 编辑 `ppt/slides/slideN.xml` → 打包 |
| **读取**内容 | `python scripts/slide_text.py deck.pptx`（每页一块，以 `<!-- Slide number: N -->` 分隔）；看版面缩略图：`python scripts/thumbnail.py deck.pptx` |

## 脚本

路径都相对于本 skill 目录（加载 skill 时给出的 Base directory），用 `run_shell_command` 执行时拼成绝对路径。

| 脚本 | 作用 |
|---|---|
| `scripts/slide_text.py deck.pptx` | 以 markdown 输出每页的标题、文字、表格、图表数据（散点图和气泡图只有系列名）、图片替代文字和演讲者备注。也能读 `.potx` |
| `scripts/thumbnail.py deck.pptx [前缀]` | 生成带页码标注的缩略图网格，用来挑模板版式。只接受 `.pptx`。务必传前缀：默认是 `thumbnails`，同一目录里处理别的文稿会被覆盖 |
| `scripts/add_slide.py unpacked/ slide2.xml [--after slideN.xml]` | 复制一页（或一个 `slideLayoutN.xml`），并完成包内所有登记。也可直接处理 `.pptx`：加 `-o out.pptx` |
| `scripts/clean.py unpacked/` | 删除不再被引用的幻灯片、媒体和关系文件。**在 `<p:sldIdLst>` 定稿之后**再运行 |
| `scripts/apply_theme.js` | Node 模块：`const { applyTheme } = require("<本 skill 目录>/scripts/apply_theme.js")`。在 `pres.writeFile()` 之后 `await applyTheme("deck.pptx", THEME)`，把 `THEME` 的颜色、名称和**中文字体**写进主题，用于[结构化演示文稿](#结构化演示文稿)。也能命令行运行：`node scripts/apply_theme.js deck.pptx theme.json` |
| `scripts/check_cjk_fonts.py deck.pptx` | 检查每段中文实际用的字体：没设中文字体、用了不含中文字形的西文字体会报错 |
| `scripts/office/validate.py deck.pptx [--original src.pptx]` | 结构、关系、内容类型、图表和幻灯片检查，每个失败都给出修法。基于模板做的文稿一定加 `--original`，以模板为基线，模板自身的 XSD 错误不会算到你头上 |
| `scripts/office/soffice.py --headless --convert-to pdf deck.pptx` | LibreOffice 包装脚本（沙箱里直接调 `soffice` 会卡住） |

## 用 pptxgenjs 新建：坑点

`pptxgenjs` 已预装，直接 `require('pptxgenjs')`；require 失败才 `npm install pptxgenjs`。`apply_theme.js` 从它自己的目录向上、再从 `NODE_PATH` 和全局目录找 pptxgenjs；pptxgenjs 装在你脚本旁边时，运行 node 前把 `NODE_PATH` 设成那个 `node_modules`。模型熟悉它的 API，这里只列容易出错的地方：

- **先设 `pres.layout` 再加页。** 默认画布 `LAYOUT_16x9` 是 **10 × 5.625 英寸**，不是 13.3 英寸宽。超出边界的坐标会照写，不会被截断，形状只是不在页面上。（`LAYOUT_WIDE` 是 13.3 × 7.5 英寸。）
- **颜色写 6 位十六进制，不带 `#`，不写 8 位。** `color: "FF0000"`。`"#FF0000"` 和把透明度写进十六进制（`"00000020"`）都会**损坏文件**。要半透明：填充和图片用 `transparency: 0-100`，阴影用 `opacity: 0.0-1.0`，用错地方会被静默忽略。
- **pptxgenjs 会原地修改选项对象**（第一次使用时换算成 EMU）。不要在两次 `add*` 调用之间共用同一个 `shadow` 或选项对象，每次新建。
- **阴影 `offset` 必须 ≥ 0**，负值会损坏文件。要向上投影，用 `angle: 270` 加正的 offset。
- **`letterSpacing` 会被静默忽略**，正确的选项是 `charSpacing`。
- **列表**：每项设 `bullet: true`，不要直接写“•”（会出现两个项目符号）。数组里除最后一项外都设 `breakLine: true`。列表段落间距用 `paraSpaceAfter`，不要用 `lineSpacing`（间距会大得离谱）。
- **每个输出文件一个 `new pptxgen()`**，不要复用实例。
- **`rectRadius` 只对 `ROUNDED_RECTANGLE` 生效**，对 `RECTANGLE` 无效。
- **不支持渐变填充**，用渐变图片做背景代替。
- **不用 `placeholder` 的 `addText` 都要加 `isTextBox: true`**，否则形状缺少 `txBox="1"`，读屏软件会把文字当成“图形”。视觉上没有变化。
- **文本框自带内边距**：文字要和同一 x 坐标的形状、线条或图标对齐时，设 `margin: 0`。
- **演讲者备注用 `slide.addNotes("...")`**（纯文本，每页一次），不要放在页面上的文本框里。
- **图表保持原生。** PowerPoint 能画的都用 `addChart()`（组合图传 `{type, data, options}` 数组）。库没暴露的原生功能（趋势线、误差线），自己算出额外的系列或对生成的 OOXML 做后处理，不要退回成图片。只有 PowerPoint 没有原生形式的图（桑基图、网络图、弦图）才用图片。
- **默认图表很简陋**：没有标题、没有数据标签、配色过时。设 `showTitle` + `title`、`showValue: true` + `dataLabelPosition`、按配色设 `chartColors: [...]`，再把框架调安静（`catAxisLabelColor` / `valAxisLabelColor`、`valGridLine: { color, size }`、`catGridLine: { style: "none" }`，单系列设 `showLegend: false`）。
- **数据标签默认格式是 `#,##0`，会把小数四舍五入**（12.1 显示成 12）。有小数时设 `dataLabelFormatCode: "0.0"`，坐标轴同理设 `valAxisLabelFormatCode`。
- **堆积柱形图 / 条形图的 `dataLabelPosition` 只能是 `ctr`、`inEnd` 或 `inBase`。** `outEnd` 会**损坏文件**。
- **组合图里用了 `secondaryValAxis` / `secondaryCatAxis` 的系列，图表选项里必须同时给 `valAxes` 和 `catAxes`，各两项。** 否则 pptxgenjs 会写入从未声明的坐标轴 id，PowerPoint **会丢掉这个图表**并报文件损坏。只给 `valAxes` 不够。
- **`writeFile()` 之后运行 `python scripts/office/validate.py deck.pptx`。** 它能报出很多 PowerPoint 会拒绝或修复的图表和幻灯片 XML 问题（包括上面两条），并给出修法。在生成脚本里改，不要手工改打包后的 XML。
- **不要调整 `<p:presentation>` 子元素的顺序。** pptxgenjs 把 `<p:notesMasterIdLst>` 写在 `<p:sldIdLst>` 后面，并让两个母版指向同一个主题。PowerPoint 能正常读取；挪动这个元素，同一份文稿就打不开了。
- **图标**：用 `react-icons` 渲染成 SVG（`ReactDOMServer.renderToStaticMarkup`），再用 `sharp` 栅格化到 ≥256px，通过 `addImage({ data: "image/png;base64," + buf.toString("base64") })` 插入，`image/png;base64,` 前缀不能少（`react-icons`、`react`、`react-dom`、`sharp` 已预装，require 失败才 `npm install`）。
- **`defineSlideMaster()` 创建的是版式（layout），不是母版**：每调用一次生成一个 `slideLayoutN.xml`，都挂在同一个无法修改的母版下。跟用户说的时候叫“版式”。
- **`pres.company` 和 `defineSlideMaster()` 的 `title` 不会被转义**：其中有 `&`（如 `"张三 & 李四"`）会让 `docProps/app.xml` 或版式无法解析，`validate.py` 报错。这两处写 `&amp;`，对应的 `masterName` 也一样。`title`、`subject`、`author`、节标题、`objectName`、备注和幻灯片文字会自动转义。

## 中文演示文稿

- **中文字体放在主题的东亚字体里。** pptxgenjs 的 `pres.theme` 只能设西文字体，主题的东亚字体是空的，中文会落到主题的简体中文回退字体（通常是等线），和设计不一致；图表文字也只写西文字体，同样受影响。在 `THEME` 里加 `headEaFontFace` / `bodyEaFontFace`，`applyTheme` 会写进主题：

  ```js
  const THEME = { name: "季度经营复盘", headFontFace: "Arial", bodyFontFace: "Arial",
                  headEaFontFace: "微软雅黑", bodyEaFontFace: "微软雅黑", colors: { … } };
  ```

  西文用 Arial、中文用微软雅黑，是兼顾美观和预览可靠性的默认组合。用户指定了字体就照用。
- **不要在单个文字上写 `fontFace`。** pptxgenjs 会把它同时写进西文、东亚、复杂文种三个槽：写 `fontFace: "Arial"` 会让中文落到不含中文字形的 Arial 上；写 `fontFace: "微软雅黑"` 会让英文和数字也变成微软雅黑。字体交给主题。
- **常用中文字体**：微软雅黑（Windows 和 Office 自带，商务汇报首选）、等线（Office 2016 起自带）、思源黑体 / 思源宋体（开源，用户电脑上不一定有）。方正、汉仪等商业字体只在用户明确要求、且确认自己有授权时使用。
- **字号**：中文笔画密，同字号看起来比英文大。标题 28–36 磅，正文 14–18 磅，注释不小于 10 磅。
- **不要用斜体**：中文没有真正的斜体，软件只是把字形机械倾斜。强调用加粗、颜色或字号。
- **标点**：中文正文用全角标点；标题末尾不加句号。
- **汇报结构**：国内汇报常见封面、目录、过渡页、结束页。用户或模板里有就保留；没有要求时，短文稿不必硬加目录和“谢谢”页。
- **交付前**运行 `python scripts/check_cjk_fonts.py deck.pptx`，有错误就修。

### 结构化演示文稿

基于主题、版式、占位符和节搭建的文稿，可以在一处统一改样式，用户在 PowerPoint 里编辑也顺手。除非用户只要随手用的草稿，新建文稿都这样做。

1. **先定主题**：`const THEME = { name, headFontFace, bodyFontFace, headEaFontFace, bodyEaFontFace, colors: { dk1, lt1, dk2, lt2, accent1 … accent6, hlink, folHlink } }`，颜色用十六进制。`pres.theme` 只接受两个西文字体。之后不再写任何字体名：标题用标题字体，其余文字用正文字体。例外是图表文字，它被写死成 Arial：给图表的 `*FontFace` 选项传 `"+mn-lt"`（主题正文字体；`"+mj-lt"` 是标题字体）。
2. **所有颜色用 `const C = pres.SchemeColor`**：`C.text1` / `C.text2` 对应 `dk1` / `dk2`，`C.background1` / `C.background2` 对应 `lt1` / `lt2`。以下选项只接受十六进制，从 `THEME` 读取：`valGridLine.color`、`catGridLine.color`、`shadow.color`，以及单系列条形图的 `invertedColors` 或多于一个的 `chartColors`。在这些地方用主题色会被写成 `<a:srgbClr val="bg2"/>` 而不报错；它们是十六进制，之后换主题也不会跟着变。
3. **节**：在每节第一页之前 `pres.addSection({ title })`，之后每次 `addSlide` 都带 `sectionTitle`。没带的页——或者所有节都预先声明时，表格自动分页生成的续页——会落进多出来的“Default-N”节。
4. **每种页面框架一个版式**（`defineSlideMaster()`）：标题页、节标题页、仅标题、图表加解读、表格；设计上深浅交替时，各做深色和浅色版本。文字区域是命名占位符，带位置、大小、字重和 `color`；图表、图片、表格占位符也要设 `color`，否则提示文字和多段文字会被写死成 `000000`。页脚文字、标志和 `slideNumber` 放在版式上，不要放在单页上。
5. **按名称填充**：`addSlide({ masterName, sectionTitle })`，然后 `addText("…", { placeholder: "title" })`，不写位置、大小和颜色——占位符自己的设置优先，它没设的（`align` 等）照样生效；单独设置某段文字用 `[{ text, options }]`。`placeholder` 或 `masterName` 拼错会静默失败（文本框跑到 0,0；用了空白版式）。只有 `title`、`body`、`chart` 占位符能只靠名称填充：`addImage({ placeholder })` 只取占位符的 x、y，不取大小（得到 1 × 1 英寸的图），要同时传 `w` / `h`。`addTable({ placeholder })` 也只取 x、y，一定要传 `w`；表格自动分页时会忽略占位符、跑出页面，所以还要传 `x`、`y` 和 `autoPageSlideStartY`（等于 `y`，否则续页从上边距开始排），给版式设一个底部避开页脚的 `margin`，并通过 `slide.newAutoPagedSlides` 填续页的标题。
6. **版式是框架，不是下面“设计建议”里说的布局。** 卡片、图标、数据标注和图片仍然逐页叠加在版式上，使用主题色，每个都设 `objectName`——所有设计建议都适用，多数内容页用“仅标题”版式。
7. **先写文件，再应用主题**：`await pres.writeFile({ fileName: "deck.pptx" })`，然后 `await applyTheme("deck.pptx", THEME)`。pptxgenjs 写不了主题颜色：这一步之前，主题色都解析成 Office 的默认配色。如果只接受十六进制的选项里用了主题色，它会报错并且不改任何东西——按提示改完重新生成。

## 编辑已有文稿和模板

先挑版式：`python scripts/thumbnail.py template.pptx template-thumbs` 生成带标注的缩略图网格，并打印生成的文件（`template-thumbs.jpg`，超过 12 页拆成 `template-thumbs-N.jpg`）。**一定要传第二个参数，用文稿名命名。** 默认是 `thumbnails`，同一目录里两份文稿的网格会互相覆盖（缩略图只用于分析模板；视觉检查要用[转成图片](#转成图片)的全分辨率渲染；它只接受 `.pptx`，`.potx` 先复制成 `.pptx` 文件名）。结合 `slide_text.py` 把每部分内容对应到模板的某一页，并变换版式——不要每部分都用同一种“标题加要点”页。

```bash
python3 -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall('unpacked')" deck.pptx   # 不要用 unzip：外来文件不可信
python scripts/add_slide.py unpacked/ slide2.xml --after slide2.xml   # 复制一页（或 slideLayoutN.xml），打印新页路径
# 调整顺序 / 删除页 = 编辑 ppt/presentation.xml 里的 <p:sldIdLst>
python scripts/clean.py unpacked/                                     # 删除后：清理孤立的幻灯片、媒体、关系
# 编辑 ppt/slides/slideN.xml 里的内容
(cd unpacked && rm -f ../out.pptx && zip -XrDy ../out.pptx .)         # 在目录内部打包；先 rm，否则删掉的部件还在
python scripts/office/validate.py out.pptx --original deck.pptx
```

- **增、删、调序这些结构操作，全部在编辑内容之前做完。** `add_slide.py` 原样复制页面文件，编辑后再复制会连内容一起复制；`clean.py` 会删掉不在 `<p:sldIdLst>` 里的页，包括你刚写的。
- **不要手工复制页面文件**：`add_slide.py` 会完成新页需要的全部登记并报告结果（`Created ppt/slides/slide17.xml from slide2.xml`）。它也能直接处理文件：`add_slide.py deck.pptx slide2.xml -o out.pptx`——**一定要加 `-o`，否则会原地改写输入文件。** 复制出的页仍然*引用*源页的图表、SmartArt、嵌入对象部件，而不是复制一份，所以改其中一页的图表，另一页也会变。
- **如果用 `python-pptx`**，有三件事它做不到：复制幻灯片（唯一入口是 `add_slide(layout)`）；`text_frame.text = "..."` 时保留格式（会把段落压成一个无样式的 run，改用 `run.text`）；读取多数模板素材用的 SVG / EMF（`add_picture` 抛 `UnidentifiedImageError`）。
- 旧版 `.ppt` 先转换：`python scripts/office/soffice.py --headless --convert-to pptx file.ppt`；WPS 的 `.dps` 也先试同一条命令，失败就请用户另存为 `.pptx`。`.potx` 模板的解包、打包方法相同，输出保留 `.potx` 扩展名。
- 要复用模板里的图标或图片，复制已经包含它的页或版式。

填充模板时：

- 用脚本做 XML 变换时，用 `defusedxml.minidom` 解析——`xml.etree.ElementTree` 往返会改写命名空间前缀，损坏文稿。
- **模板的位置数 ≠ 内容条数。** 模板有 4 个团队成员位、你只有 3 个人，就把第 4 个人的整组（图片 + 文本框）删掉，而不只是删文字；之后在检查中看有没有孤立的图形。
- 每个列表项一个 `<a:p>`，不要把多项拼进一段。复制同级的 `<a:pPr>` 保持间距；标题、小节标题和行内标签（`状态：`、`负责人：`）的 `<a:rPr>` 加 `b="1"`。
- 项目符号从版式继承；只有需要覆盖时才加 `<a:buChar>`、`<a:buAutoNum>`（编号）或 `<a:buNone>`——不要在文字里直接写“•”。
- 前后带空格的文字，`<a:t>` 要加 `xml:space="preserve"`。
- 新写入的中文文字如果 `<a:rPr>` 里带了西文字体（`<a:latin>`）而没有 `<a:ea>`，补上 `<a:ea typeface="…"/>`，或者删掉整组字体让它继承模板。

## 内容与结构

- **一页一个观点。** 文稿按主题推进，一个观点接一个观点。
- **常用金字塔结构**：开头先给核心结论，接着是预告各部分的摘要，然后是各部分，最后是结论，通常附带基于结论的下一步行动。
- **结构匹配篇幅。** 短文稿可以不要引言和结论；长文稿可能需要在主题之间加过渡页。
- **围绕文稿的目的来组织**：做决策、达成共识、庆祝、解决分歧，或者开启讨论。
- **按使用方式设计。** 现场讲的文稿有讲解，可能还有讨论；会前阅读的文稿要自己讲完整个故事。面向高层的现场汇报要字少、图多。写得很满的页面有时适合领域专家或离线阅读。分析报告以图表和表格为主。
- **现场汇报按时长定页数**：每页大约 1.5 到 2 分钟，有问答就留出时间。

## 设计建议

**不要做无聊的幻灯片。** 白底加纯文字要点打动不了任何人。每页都从下面挑一些想法。

### 开始之前

- **选一套大胆、贴合内容的配色**：配色应该像是专门为这个主题设计的。把你的颜色换到一份完全不同的文稿里照样“合适”，说明选得还不够具体。
- **主次分明**：一种颜色占主导（60–70% 的视觉比重），加 1–2 种辅助色和一种鲜明的强调色。不要让所有颜色平分秋色。
- **深浅对比**：标题页和结尾页用深色背景，内容页用浅色（“三明治”结构）；或者全程深色，显得高级。
- **确定一个视觉母题**：选一个有辨识度的元素并贯穿每一页，比如圆角图片框、彩色圆形里的图标。**不要用色条或强调条当母题**（见“避免”）。

### 配色参考

按主题选色，不要默认用蓝色。下面的配色可以作为灵感：

| 主题 | 主色 | 辅助色 | 强调色 |
|-------|---------|-----------|--------|
| **午夜高管** | `1E2761`（藏青） | `CADCFC`（冰蓝） | `FFFFFF`（白） |
| **森林苔藓** | `2C5F2D`（森林绿） | `97BC62`（苔绿） | `F5F5F5`（米白） |
| **珊瑚活力** | `F96167`（珊瑚） | `F9E795`（金） | `2F3C7E`（藏青） |
| **暖陶土** | `B85042`（陶土） | `E7E8D1`（沙色） | `A7BEAE`（鼠尾草） |
| **海洋渐变** | `065A82`（深蓝） | `1C7293`（青） | `21295C`（午夜蓝） |
| **炭灰极简** | `36454F`（炭灰） | `F2F2F2`（灰白） | `212121`（黑） |
| **青绿信赖** | `028090`（青） | `00A896`（海沫绿） | `02C39A`（薄荷） |
| **莓果奶油** | `6D2E46`（莓果） | `A26769`（灰玫瑰） | `ECE2D0`（奶油） |
| **鼠尾草静谧** | `84B59F`（鼠尾草） | `69A297`（桉树绿） | `50808E`（石板蓝） |
| **樱桃醒目** | `990011`（樱桃红） | `FCF6F5`（灰白） | `2F3C7E`（藏青） |
| **中国红** | `B7202E`（中国红） | `F6F1EA`（宣纸白） | `C9A063`（金） |

### 每一页

**每页都要有视觉元素**：图片、图表、图标或形状。纯文字页过目即忘。

**布局选择：**
- 两栏（左文右图）
- 图标加文字行（彩色圆形里的图标、加粗标题、下面一行说明）
- 2×2 或 2×3 网格（一侧图片，另一侧内容块网格）
- 半出血图片（占满左侧或右侧）叠加内容

**数据展示：**
- 大数字标注（数字 60–72 磅，下面配小标签）
- 对比栏（前后对比、优劣对比、方案并列）
- 时间线或流程（编号步骤、箭头）

**视觉润色：**
- 小节标题旁放彩色小圆形里的图标
- 关键数据或标语用强调色或加粗突出（英文文稿可以用斜体，中文不要）

### 字体

**你写进 .pptx 的字体名由用户的 PowerPoint 渲染，不是由本环境渲染。** 视觉检查用 LibreOffice 渲染，它会替换没有的字体——有些替换字体宽度不同，预览里看到的溢出（或刚好放下）在真实文稿里不一定存在。为了让检查可信：

- **中文字符在所有中文字体里都是 1 个字宽**，所以纯中文文字的换行和溢出判断在预览里是可靠的，即使预览用的是替代字体。中英混排时，西文部分按西文字体的规则判断。
- **安全的西文字体**（检查时宽度准确，且随 Office 提供）：**Arial、Calibri、Cambria、Times New Roman、Courier New、Bookman Old Style、Century Schoolbook**。正文和任何需要严格排版的地方用这些。
- **有个性又零风险的标题**：安全列表里的衬线体做标题（Cambria、Bookman Old Style、Century Schoolbook），配安全列表里的无衬线体做正文（Calibri 或 Arial）。
- **用户要求安全列表以外的字体**（如 Georgia、Trebuchet MS）：在用户要求的地方用，但容器留 10% 左右的余量，不要相信预览里这些元素的排版——预览只是近似。用户没指定时，正文优先用安全字体。
- **检查不可靠的字体**（替换字体宽度不同，溢出判断可能错）：Georgia、Trebuchet MS、Impact、Arial Black、Garamond、Consolas、Palatino Linotype。Calibri Light 的替换因环境而异，也算不可靠。可以用在留了余量的标题和点缀上，不要相信预览里的排版。
- **不要默认用 Aptos**：Office 2023 年后的默认字体，这里没有宽度兼容的替代，旧版 Office 也没有，两头都不可靠。

| 元素 | 英文文稿 | 中文文稿 |
|---------|------|------|
| 页面标题 | 36–44 磅加粗 | 28–36 磅加粗 |
| 小节标题 | 20–24 磅加粗 | 20–24 磅加粗 |
| 正文 | 14–16 磅 | 14–18 磅 |
| 注释 | 10–12 磅，弱化颜色 | 10–12 磅，弱化颜色 |

### 间距

- 页边距至少 0.5 英寸
- 内容块之间 0.3–0.5 英寸
- 留白，不要填满每一寸

### 避免（常见错误）

- **不要重复同一种布局**：在栏、卡片和数据标注之间变换
- **标题末尾不加句号**
- **同类页面的标题不要漂移**：标题在顶部的内容页，每页标题的位置、字体、字号、对齐都一样；不同类型的页（标题在中间的过渡页）可以不同
- **图表标签的样式不要每张图都不一样**：整份文稿里坐标轴和数据标签用同样的颜色、字体和字号；只在某张图确实需要时调整（第二坐标轴、突出某个系列、深色柱子上的标签）
- **正文不要居中**：段落和列表左对齐，只有标题居中
- **字号对比要够**：标题要明显大于正文
- **不要默认用蓝色**：选能反映具体主题的颜色
- **间距不要随意**：选 0.3 或 0.5 英寸，全篇一致
- **不要只精心设计一页、其余放着不管**：要么全篇用心，要么全篇简洁
- **不要做纯文字页**：加图片、图标、图表或其他视觉元素；避免“标题加要点”
- **别忘了文本框内边距**：线条或形状要和文字边缘对齐时，文本框设 `margin: 0`，或者给形状加上偏移
- **不要用低对比度元素**：图标和文字都要和背景有足够对比；避免浅底浅字、深底深字
- **绝不在标题下加强调线**：这是 AI 生成幻灯片的典型特征；用留白或背景色代替
- **绝不加装饰性色条或强调条**：包括横跨页面的页眉 / 页脚色条、沿页面一侧的竖条、卡片或内容块一侧的细强调条、只有一侧边框的矩形。这些看起来像 AI 生成的填充物。要区分卡片，用浅色底、阴影或图标，不要用边条
- **不要默认用米色 / 奶油色背景**：没有指定背景时用白色（`FFFFFF`）或用户的品牌配色；避免 `F5F5DC`、`FAF0E6`、`FAEBD7`、`FFF8E1` 这类暖中性色
- **不要交付文字溢出形状的文稿**：放不下就减小字号、拆页或放大容器，不能让内容被截断或溢出边界。**在你新建的文稿里，字号不要低于上表的下限**（正文 14 磅，注释 10 磅）——到了下限就删字、放大容器或拆页；编辑已有文稿或模板时，跟随它的字号

## 检查（必做）

第一次渲染通常有几处真问题：重叠、溢出、没对齐。找出并修好，只重新渲染改过的页，然后停止。

### 内容检查（必做）

```bash
python scripts/slide_text.py output.pptx
```

检查缺漏、错别字、顺序错误。

**用模板时，检查残留的占位文字：**

```bash
python scripts/slide_text.py output.pptx | grep -iE "\bx{3,}\b|lorem|ipsum|\bTODO|\[insert|this.*(page|slide).*layout|单击此处|点击添加|请输入|此处添加"
```

grep 有结果就先修好，再宣布完成。

### 文件检查（必做）

```bash
python scripts/office/validate.py output.pptx                      # 从零新建
python scripts/office/validate.py output.pptx --original src.pptx  # 基于模板
python scripts/check_cjk_fonts.py output.pptx                      # 有中文时
```

**基于模板做的文稿，一定加 `--original`。** 模板本身可能有 XSD 不接受的部件，不加的话会报出不是你造成的错误，真正的问题反而可能混在里面。`--original` 以模板为基线，屏蔽模板原有的错误。关系、内容类型、图表这些结构检查不看 `--original`，模板继承来的问题照样报，要单独判断。

pptxgenjs 会生成 PowerPoint 拒绝打开、而其他工具都接受的图表 XML：python-pptx 能打开，LibreOffice 能渲染，XSD 也通过。每个失败都给出了修法，在生成脚本里改，然后重新生成。

**通过不代表文件一定没问题**：`validate.py` 不能发现 PowerPoint 会修复的所有问题（某个图表元素重复超过上限也能通过）；从模板页删除带动画的形状时，同时删掉该页的 `<p:timing>` 元素（动画一起删），否则 PowerPoint 会提示修复。

### 视觉检查（必做）

把幻灯片转成图片（见[转成图片](#转成图片)），逐页用 `read_file` 查看。盯着生成代码看久了，容易看到自己预期的样子而不是实际渲染的样子，所以要用新鲜的眼光看图（有子 Agent 的话，交给子 Agent 看效果很好）。要找的用户可见缺陷：

- **文字溢出或在框、页面边界被截断——先查这个。** 这是最常见的缺陷，用户一定看得到。（对于预览不可靠的字体，预览只是近似：相信你留的约 10% 余量，而不是看起来是否放得下。）
- 元素重叠（文字压在形状上、线条穿过文字、元素堆叠）
- 来源引用或页脚和上方内容相撞
- 元素太近（间距 < 0.3 英寸）或卡片、区块几乎贴在一起
- 间距不均（一处大片空白，另一处很挤）
- 离页面边缘太近（< 0.5 英寸）
- 栏或同类元素没有对齐
- 低对比度文字（例如米色背景上的浅灰字）
- 替换文字后模板装饰错位，例如标题下划线按一行设计，替换后的标题却折成了两行
- 低对比度图标（例如深色背景上的深色图标，没有对比色圆形衬底）
- 文本框太窄导致频繁折行
- 同类页面之间标题高度不一致、图表标签样式不一致——要页与页对比，而不只是每页自己看
- 词或数字被拆到两行：英文单词从中间断开、数字和单位分家（“26”在一行，“万”在下一行）
- 残留的占位内容
- 中文标点出现在行首（句号、逗号、右括号等）

## 转成图片

把演示文稿转成单页图片用于视觉检查：

```bash
python scripts/office/soffice.py --headless --convert-to pdf output.pptx
rm -f slide-*.jpg
pdftoppm -jpeg -r 150 output.pdf slide
ls -1 "$PWD"/slide-*.jpg
```

**把上面打印的绝对路径直接交给 `read_file` 查看。** `rm` 用来清掉之前运行留下的旧图。`pdftoppm` 按页数补零：10 页以下是 `slide-1.jpg`，10–99 页是 `slide-01.jpg`，100 页以上是 `slide-001.jpg`。

**修改之后，上面四条命令全部重跑**——必须先从改过的 `.pptx` 重新生成 PDF，`pdftoppm` 才能反映你的修改。

## 依赖

`pptxgenjs`（npm，已预装，`require('pptxgenjs')` 失败才安装）· `python-pptx`、`Pillow`、`defusedxml`、`lxml`（pip，供 slide_text、thumbnail、clean、validate 使用）· LibreOffice（`soffice`，通过 `scripts/office/soffice.py` 自动适配沙箱环境）· `pdftoppm`（Poppler）
