---
name: xlsx
description: "电子表格文件是主要输入或输出时使用：打开、读取、修改、修复 .xlsx / .xlsm / .xltx / .csv / .tsv（加列、写公式、调格式、做图表、清洗脏数据）；从零或从其他数据新建表格；表格格式互转。用户提到表格文件名或路径（哪怕随口一说，如“下载目录里那个 Excel”）、要做财务模型、预算表、报表、台账、统计表、数据透视或图表时都应触发。Use whenever a spreadsheet file is the primary input or output: create, edit, analyse, clean, chart, convert .xlsx/.xlsm/.csv/.tsv. 交付物必须是表格文件；主要交付物是 Word、HTML 报告、独立脚本、数据库流程或在线表格 API 时不要用。"
license: Apache-2.0. Complete terms in LICENSE.txt
metadata:
  version: "1.0.0"
  upstream: "anthropics/skills@6e83444 skills/xlsx (modified by Qwen Team)"
---

# Excel 表格（.xlsx）的创建、编辑与分析

| 任务 | 方法 |
|---|---|
| **新建**或**编辑**（公式、格式） | `openpyxl`，见“openpyxl 坑点” |
| **批量**读写数据 | `pandas`（`read_excel`、`to_excel`） |
| **快速浏览**某个表 | `markitdown file.xlsx`：每个工作表一个 `## 表名`，也能读 `.xlsm`。不带单元格坐标，不要据此规划修改 |
| **读取**模型（公式和值都要） | 用 `load_workbook` 加载两次，见坑点 |
| **财务报表、人民币大写** | 读 `references/cn-finance.md` |

> `openpyxl`、`pandas`、`markitdown` 已预装，直接 import，不要先 `pip install`；只有 import 失败（或没有 `markitdown` 命令）时才安装缺的包。
>
> 下文脚本路径都相对于本 skill 目录（加载 skill 时给出的 Base directory）。用 `run_shell_command` 执行时拼成绝对路径。

## 每份输出都要做到

- **字体统一**：中文内容整体用“等线”或“微软雅黑”，纯英文表格用 Arial；用户指定了就照用。不要让中文落在 Calibri、Arial 这类没有中文字形的字体上（各台电脑回退的字体不一样）。
- **零公式错误。** `recalc.py` 报 `errors_found` 时不要交付；唯一例外见下面的 `not_computed`。觉得某个错误原本就有，要拿出证据：用 `data_only=True` 加载**原文件**，看那个单元格。你引入的错误和原有的错误看起来一模一样。
- **用公式，不写死结果。** 写 `sheet['B10'] = '=SUM(B2:B9)'`，不要写 Python 算好的合计。输入变了，表格要能重算。
- **严格按用户的要求来。** 工作表名、列标题、用户写明的公式都照搬。换一种设计、算出别的东西，再漂亮也算失败。
- **每个假设和写死的数字都要注明来源**，写在读者看得到的地方：单元格批注，或表格末尾的相邻单元格。有真实来源就写出处（`来源：公司 2025 年年报，第 45 页，营业收入附注，[巨潮资讯网 URL]`）；数字是用户给的，就直接写明。
- **你新建、给别人填的表**：要有一段简短说明，指出哪些单元格可以填，并给一行符合实际的示例数据展示格式。被要求修改的已有文件里不要加这种示例行。
- **修改已有文件：完全沿用它的惯例**，这条优先于本文件的所有建议。先找出它指定的输入单元格（通常用特定字体颜色、填充或底纹标出），只往那里写，已有公式一个都不动。

## 重算（文件里有公式就必须做）

openpyxl 把公式当字符串写入，**不带缓存值**。重算之前，凡是读缓存值的东西（`pandas`、`load_workbook(data_only=True)`、大多数预览工具）读到的公式单元格都是 `None`。

```bash
python scripts/recalc.py output.xlsx [超时秒数]   # 默认 30
```

LibreOffice 会在**副本**上计算公式，只把算出的值写回你的文件，并输出 JSON：`status`（`success` | `errors_found`）、`total_formulas`、`total_errors`，以及 `error_summary`：每种错误最多列 100 个单元格，`locations_truncated` 说明还有多少没列出——以 `total_errors` 为准，不要数列表长度。按它列出的位置修改后再跑一次。**JSON 里出现 `error` 键而不是 `status`，说明什么都没算**，只有这种情况退出码非零；`errors_found` 的退出码是 0，所以退出码正常不代表表格没问题。

**重算通过只证明公式能*算出值*，不证明它们*算得对*。** 区域差一行、引用错行，照样得到一份没有错误、数字却是错的文件。先写 2～3 个公式，确认它们取到了预期的值，再铺满整张表。

**`not_computed` 列出 LibreOffice 算不了的公式，即使 `success` 也可能有**：它没有的函数（`_xlfn.XLOOKUP`、`_xlfn.LET`…）或链接到其他工作簿的公式（`='[1]Returns Analysis'!$B$2`）。这些单元格保留原来的值：openpyxl 保存后，在 Excel 打开之前都是空的。想早点拿到它们的数字，用 `data_only=True` 读原文件，公式保持不动。直接或间接依赖它们的正确公式也会报 `#NAME?`：不要改，告诉用户。检测它们的单元格（`IFERROR(B1,0)`）会拿到 LibreOffice 的兜底值，保留下来的值也可能过期：要说明。直接编辑工作表 XML 后，删掉每个改过的公式的 `<v>`：保留旧值的错误公式只会被列出，不会被报错。

## 选用能通过校验的函数

LibreOffice 实现的函数比 Excel 少，它算不了的公式在 Excel 打开前都没有值。

- **优先用 Excel 2007 时代的函数**：`SUMIFS`、`INDEX`、`MATCH`、`IFERROR`、`SUMPRODUCT`，不需要前缀。
- **6 个 2007 年以后的函数可以用，但必须加 `_xlfn.` 前缀**：openpyxl 把公式原样写进 XML，而 Excel 存储新函数时带前缀（界面上不显示）：`_xlfn.TEXTJOIN`、`_xlfn.CONCAT`、`_xlfn.IFS`、`_xlfn.SWITCH`、`_xlfn.MAXIFS`、`_xlfn.MINIFS`。不加前缀都会得到 `#NAME?`。
- **不要用 `XLOOKUP`、`XMATCH`、`SORT`、`FILTER`、`UNIQUE`、`SEQUENCE`。** 运行环境里的 LibreOffice 算不了它们；即使能算，openpyxl 写的文件没有溢出（spill）元数据，也只会填左上角一个单元格。查找用 `INDEX`/`MATCH`；排序、筛选、去重在 Python 里做完再写入。
- 少了 `)` 会报 `unbalanced brackets`。参数太少（`=ROUND(A1)`）不会报：LibreOffice 照样返回值，Excel 可能提示修复文件。

## 中文表格

- **单位写进表头**：“营业收入（万元）”“金额（元）”。源数据是元、要展示万元，用公式换算（`=假设!B1/10000`），不要用数字格式技巧：`0!.0,"万"` 只有 Excel 认，LibreOffice 会显示成“123456!.8万”。
- **常用数字格式**（openpyxl 的 `number_format`，均已在 LibreOffice 中验证）：

  | 用途 | 格式 | 显示 |
  |---|---|---|
  | 人民币 | `'"¥"#,##0.00;"¥"-#,##0.00'` | ¥1,234,567.89 |
  | 金额（单位在表头） | `'#,##0.00'` 或 `'#,##0'` | 12,345.68 |
  | 百分比（存小数） | `'0.0%'` | 15.0% |
  | 中文日期 | `'yyyy"年"m"月"d"日"'` | 2026年12月3日 |
  | 中文大写数字 | `'[DBNum2][$-804]General'` | 壹仟贰佰叁拾肆 |
  | 中文小写数字 | `'[DBNum1][$-804]General'` | 一千二百三十四 |

  `[DBNum2]` 只把数字写成大写，不处理元角分；报销单、发票上的“人民币大写金额”用 `references/cn-finance.md` 里的公式。
- **负数**：国内财务报表一般用负号（`#,##0.00;-#,##0.00`），投行或外资风格的模型用括号。跟随用户或原文件。
- **列宽**：汉字大约是西文字符的两倍宽，openpyxl 不会自动调整，中文表头经常被截断。写完数据后按内容设置列宽：

  ```python
  def autofit(ws, min_w=8, max_w=50):
      widths = {}
      for row in ws.iter_rows():
          for c in row:
              if c.value is None or (isinstance(c.value, str) and c.value.startswith("=")):
                  continue
              text = f"{c.value:,.2f}" if isinstance(c.value, float) else str(c.value)
              w = sum(2 if ord(ch) > 0x2E80 else 1.1 for ch in text) + 2
              widths[c.column_letter] = max(widths.get(c.column_letter, 0), w)
      for col, w in widths.items():
          ws.column_dimensions[col].width = max(min_w, min(max_w, w))
  ```

  公式列不在内容里，按结果的大致长度单独设置（例如 `14`）。
- **字体**：openpyxl 的 `Font(name=...)` 只有一个字体名，中文表格直接设 `Font(name="等线")` 或 `"微软雅黑"`，加粗等属性照常写。
- **工作表名**：中文表名在公式里加不加单引号都能用；名字里有空格或符号时必须加：`='利润表 2026'!B5`。

## openpyxl 坑点

- **读模型要加载两次。** `data_only=True` 得到缓存值、没有公式；默认方式得到公式字符串、没有值。一次加载拿不到两样。
- **`data_only=True` 加载后保存会毁掉公式。** 那个工作簿里已经没有公式，保存后每个公式都被替换成固定值，无法恢复。
- **对 openpyxl 刚写出的文件用 `data_only=True`，读到的全是 `None`**，先跑 `recalc.py`。（结果为 `""` 的公式读回来也是 `None`。）
- **合并单元格只写左上角。** 区域里其他单元格是 `MergedCell`，`.value` 只读。
- **`.xlsm` 不加 `keep_vba=True` 就会丢宏**（`load_workbook` 的参数）。
- **跨表引用的表名含空格必须加引号**：`='Assumptions Inputs'!$B$5`，否则得到 `#VALUE!`。
- **保存用户上传的文件会丢掉文本框、形状和切片器。** 先在 `xl/drawings/` 里搜 `<xdr:sp `（带空格），再看有没有 `xl/slicers/`；有就告诉用户，或者直接编辑工作表 XML。
- **格式错误不会被修复**：数字格式里没闭合的引号（`'0.00 "USD'`）、以 `=` 开头的定义名称、重复或空的表格标题都会原样保存，Excel 可能提示修复文件。
- **单元格里部分加粗或斜体的文字会被拍平**，除非 `load_workbook(rich_text=True)`；这时 `.value` 是 `CellRichText`，不是 `str`。
- **每个新公式都要设 `number_format`**（日期、百分比、货币）：不会自动推断，日期会显示成 `45337`，30% 显示成 `0.3`。
- **每个新图表都要设 `chart.roundedCorners = False`；图例和你设置的每个标题（`chart.legend`、`chart.title`、`chart.x_axis.title`…）设 `.overlay = False`；有坐标轴的（饼图、圆环图除外）设 `chart.x_axis.delete = False` 和 `chart.y_axis.delete = False`**，否则 Excel 可能把标题或图例盖在绘图区上、给边框加圆角，或者不画坐标轴。
- **用了 `DateAxis` 要设 `chart.y_axis.crossAx = 500`**，否则 Excel 可能提示修复文件。
- **图表里的中文**：标题、坐标轴标题、图例用中文时，渲染检查一遍是否显示正常（见下面“检查输出”）。

## 财务模型

用户没有另行要求、原文件也没有别的做法时：

**颜色**：蓝色文字（`0,0,255`）表示写死的输入和情景参数 · 黑色表示公式 · 绿色（`0,128,0`）表示链接到其他工作表 · 红色（`255,0,0`）表示链接到其他文件 · 黄色填充（`255,255,0`）表示关键假设和需要用户填写的单元格。

**数字**：货币带单位写在表头（`营业收入（万元）`、`Revenue ($mm)`）· 零显示为 `-`，百分比也一样（`#,##0;-#,##0;"-"`）· 百分比用 `0.0%`，**存成小数**（`0.15` 显示 `15.0%`；存 `15` 会显示 `1500.0%`）· 估值倍数用 `0.0x` · 年份存成文本（`"2026"`，不要显示成 `2,026`）。

**结构**：每个假设单独放在有标签的单元格里，用到它的公式去引用（`=B5*(1+$B$6)`，不要写 `=B5*1.05`）· 所有预测期的公式保持一致，某一行中间单独改过的单元格是最常见的隐蔽错误 · 可能为零的分母要加保护。

中国会计准则下的三大报表科目和勾稽关系见 `references/cn-finance.md`。

## 检查输出

表格的版式问题（列宽不够显示 `####`、图表错位、中文显示异常）要看图才能发现。需要时渲染成图片查看：

```bash
python scripts/office/soffice.py --headless --convert-to pdf output.xlsx
pdftoppm -png -r 80 output.pdf sheet
ls sheet-*.png   # 用 read_file 查看
```

## 依赖

`openpyxl`、`pandas`、`markitdown`（pip，已预装，import 失败或缺命令时才安装）· LibreOffice（`soffice`，通过 `scripts/office/soffice.py` 自动适配沙箱环境）· `pdftoppm`（Poppler，仅渲染检查时用）
