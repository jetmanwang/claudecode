// 党政机关公文（GB/T 9704-2012，下行文、文件格式）docx-js 示例。
// 用法：复制到工作目录，改“内容区”，然后 node gongwen-example.js 输出文件.docx
// 版式参数集中在 GW 里；用户或单位有自己的模板时，以模板为准。
// Copyright 2026 Qwen Team. Licensed under the Apache License, Version 2.0.

const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Footer, Table, TableRow, TableCell, Tab,
  AlignmentType, BorderStyle, LineRuleType, PageNumber, WidthType, TableLayoutType,
  TableAnchorType, RelativeVerticalPosition, RelativeHorizontalPosition, TabStopType,
} = require("docx");

const MM = 56.6929; // 1 mm = 56.6929 DXA（1 DXA = 1/20 磅）
const GW = {
  page: { width: 11906, height: 16838 },          // A4
  margin: {                                       // 版心 156 mm × 225 mm
    top: Math.round(37 * MM),                     // 天头 37 mm
    bottom: Math.round(35 * MM),                  // 297 - 37 - 225
    left: Math.round(28 * MM),                    // 订口 28 mm
    right: Math.round(26 * MM),                   // 210 - 28 - 156
    footer: Math.round(25 * MM),                  // 页码一字线约在版心下边缘之下 7 mm（渲染后核对）
  },
  line: 579,          // 固定行距 28.95 磅 = 225 mm / 22 行
  body: 32,           // 三号 16 磅（docx-js 的 size 是半磅）
  title: 44,          // 二号 22 磅
  small: 28,          // 四号 14 磅：页码、版记
};
const TEXT_W = GW.page.width - GW.margin.left - GW.margin.right; // 版心宽 ≈ 8845 DXA
// 每行 28 字：三号字宽 16 磅 × 28 = 448 磅，比版心宽（约 442 磅）多一点，所以每字压缩 0.25 磅。
// Word 模板常用“文档网格”达到同样效果，但 LibreOffice 预览不能正确显示文档网格，这里用字符间距。
const SPACING = -5;                                               // 字符间距，单位 1/20 磅
const CHAR = GW.body * 10 + SPACING;                              // 一个字占的宽度 = 315 DXA

// hint: "eastAsia" 让 Word 用中文字体显示引号、省略号等“中西文共用”的标点（LibreOffice 预览会忽略它，仍显示半角）
const font = (eastAsia) => ({ ascii: "Times New Roman", hAnsi: "Times New Roman", eastAsia, cs: "Times New Roman", hint: "eastAsia" });
const FS = font("仿宋_GB2312");    // 正文；电脑上没有仿宋_GB2312 时 Word 会替换为其他字体
const HT = font("黑体");           // 一级标题
const KT = font("楷体_GB2312");    // 二级标题
const XBS = font("方正小标宋简体"); // 发文机关标志、标题
const ST = font("宋体");           // 页码

const exact = { line: GW.line, lineRule: LineRuleType.EXACT, before: 0, after: 0 };
const run = (text, f = FS, size = GW.body, extra = {}) => new TextRun({ text, font: f, size, ...extra });

// 正文段落：首行缩进二字，两端对齐
const p = (text, opts = {}) => new Paragraph({
  spacing: exact,
  indent: opts.noIndent ? undefined : { firstLine: 2 * CHAR },
  alignment: opts.align || AlignmentType.JUSTIFIED,
  children: [run(text, opts.font || FS)],
});
const blank = () => new Paragraph({ spacing: exact, children: [run("")] });

// 估算文字宽度（DXA）：汉字、全角标点按一字，ASCII 数字和字母按半字，再加上字符间距
const textWidth = (s, size = GW.body) =>
  [...s].reduce((w, ch) => w + (ch.codePointAt(0) < 0x1100 ? 0.5 : 1) * size * 10 + SPACING, 0);

// 发文机关署名 + 成文日期（GB/T 9704 7.3.5）
//   stamped = true（加盖印章）：成文日期右空四字；署名以成文日期为准居中。
//   stamped = false（不加盖印章）：署名右空二字；日期首字比署名首字右移二字；
//                                  日期比署名长时，日期右空二字，署名相应右移。
function signature(org, date, stamped = true) {
  const wo = textWidth(org), wd = textWidth(date);
  let ro, rd;
  if (stamped) {
    rd = 4 * CHAR;
    ro = Math.max(0, rd + (wd - wo) / 2);
  } else if (wd <= wo) {
    ro = 2 * CHAR;
    rd = ro + wo - 2 * CHAR - wd;
  } else {
    rd = 2 * CHAR;
    ro = rd + wd + 2 * CHAR - wo;
  }
  const line = (text, right) => new Paragraph({
    alignment: AlignmentType.RIGHT, indent: { right: Math.round(right) }, spacing: exact, children: [run(text)],
  });
  return [line(org, ro), line(date, rd)];
}

// 版记（7.4）：抄送、印发机关和印发日期，4 号仿宋；首末分隔线粗（0.35 mm），中间细（0.25 mm）。
// 做成浮动表格，锚定在版心下边缘，末条分隔线与版心下边缘重合。
function banji(cc, issuer, issueDate) {
  const thick = { style: BorderStyle.SINGLE, size: 8, color: "000000" };  // size 单位 1/8 磅：8 ≈ 0.35 mm
  const thin = { style: BorderStyle.SINGLE, size: 6, color: "000000" };   // 6 ≈ 0.25 mm
  const none = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
  const one = GW.small * 10 + SPACING;                                     // 四号一个字宽
  const lead = textWidth("抄送：", GW.small);
  const cell = (paragraph) => new TableRow({
    children: [new TableCell({ width: { size: TEXT_W, type: WidthType.DXA }, children: [paragraph] })],
  });
  const rows = [];
  if (cc) {
    rows.push(cell(new Paragraph({            // 左右各空一字，回行与冒号后首字对齐，末尾标句号
      spacing: exact, indent: { left: one + lead, hanging: lead, right: one },
      children: [run(`抄送：${cc}`, FS, GW.small)],
    })));
  }
  rows.push(cell(new Paragraph({              // 印发机关左空一字，印发日期右空一字
    spacing: exact, indent: { left: one },
    tabStops: [{ type: TabStopType.RIGHT, position: TEXT_W - one }],
    children: [run(issuer, FS, GW.small), new TextRun({ children: [new Tab()] }), run(`${issueDate}印发`, FS, GW.small)],
  })));
  return new Table({
    width: { size: TEXT_W, type: WidthType.DXA },
    columnWidths: [TEXT_W],
    layout: TableLayoutType.FIXED,
    margins: { top: 0, bottom: 0, left: 0, right: 0 },
    borders: { top: thick, bottom: thick, insideHorizontal: thin, left: none, right: none, insideVertical: none },
    float: {
      horizontalAnchor: TableAnchorType.MARGIN, relativeHorizontalPosition: RelativeHorizontalPosition.LEFT,
      verticalAnchor: TableAnchorType.MARGIN, relativeVerticalPosition: RelativeVerticalPosition.BOTTOM,
    },
    rows,
  });
}

// 页码（7.5）：“— 1 —”，4 号半角宋体；单页码居右空一字，双页码居左空一字
const pageNoFooter = (align) => new Footer({
  children: [new Paragraph({
    alignment: align,
    indent: align === AlignmentType.RIGHT ? { right: GW.small * 10 + SPACING } : { left: GW.small * 10 + SPACING },
    children: [
      run("— ", ST, GW.small),
      new TextRun({ children: [PageNumber.CURRENT], font: ST, size: GW.small }),
      run(" —", ST, GW.small),
    ],
  })],
});

// ---------------- 内容区：按实际公文修改 ----------------
const ORG = "某某市人民政府办公室";
const DOC_NO = "某政办发〔2026〕1号";        // 年份用六角括号〔〕，序号不加“第”、不补零
const TITLE = "关于加快推进数字政府建设的通知";
const RECIPIENT = "各区人民政府，市政府各部门：";
const DATE = "2026年12月3日";               // 月、日不补零
const STAMPED = true;                       // 将加盖印章

const body = [
  p("为贯彻落实数字中国建设部署，进一步提升政务服务效能，经市政府同意，现就有关事项通知如下。"),
  p("一、总体要求", { font: HT }),
  p("坚持统筹规划、集约建设、安全可控，到2027年底基本建成整体协同、高效运行的数字政府。"),
  p("二、重点任务", { font: HT }),
  p("（一）推进政务数据共享。", { font: KT }),
  p("依托市级数据共享交换平台，按需归集各部门政务数据，完善数据目录和共享机制。"),
  p("（二）优化“一网通办”服务。", { font: KT }),
  p("1.压减办理时限。高频事项办理时限压缩50%以上。"),
  p("2.推行免证办理。可通过数据共享获取的材料，不再要求群众提交。"),
  p("三、保障措施", { font: HT }),
  p("各单位要明确责任分工，加强经费保障，确保各项任务按期完成。"),
];
const ATTACHMENT = "数字政府建设重点任务分工表";   // 没有附件就设为 ""
const CC = "市委办公室，市人大常委会办公室，市政协办公室。"; // 没有抄送就设为 ""
// ---------------- 内容区结束 ----------------

const children = [
  // 发文机关标志：上边缘距版心上边缘 35 mm，红色小标宋，居中（字号无硬性规定，以醒目庄重为原则）
  new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: Math.round(35 * MM) - 300, after: 0, line: 1000, lineRule: LineRuleType.EXACT },
    children: [run(ORG, XBS, 60, { color: "FF0000" })],
  }),
  blank(), blank(),                            // 发文字号在发文机关标志下空二行
  // 发文字号居中，下方约 4 mm 处为与版心等宽的红色分隔线
  new Paragraph({
    alignment: AlignmentType.CENTER, spacing: exact,
    border: { bottom: { style: BorderStyle.SINGLE, size: 18, color: "FF0000", space: 7 } },
    children: [run(DOC_NO)],
  }),
  blank(), blank(),                            // 标题在红色分隔线下空二行
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: exact, children: [run(TITLE, XBS, GW.title)] }),
  blank(),                                     // 主送机关在标题下空一行，顶格
  p(RECIPIENT, { noIndent: true, align: AlignmentType.LEFT }),
  ...body,
  ...(ATTACHMENT ? [blank(), p(`附件：${ATTACHMENT}`)] : []),   // 正文下空一行、左空二字；附件名后不加标点
  blank(), blank(),                            // 给印章留位置：印章顶端距正文（或附件说明）一行之内
  ...signature(ORG, DATE, STAMPED),
  banji(CC, ORG, DATE),
  new Paragraph({ spacing: { line: 20, lineRule: LineRuleType.EXACT, before: 0, after: 0 }, children: [run("", FS, 2)] }),
];

const doc = new Document({
  evenAndOddHeaderAndFooters: true,
  styles: { default: { document: { run: { font: FS, size: GW.body, characterSpacing: SPACING } } } },
  sections: [{
    properties: { page: { size: GW.page, margin: GW.margin } },
    footers: { default: pageNoFooter(AlignmentType.RIGHT), even: pageNoFooter(AlignmentType.LEFT) },
    children,
  }],
});

const out = process.argv[2] || "gongwen.docx";
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(out, buf); console.log(`written ${out}`); });
