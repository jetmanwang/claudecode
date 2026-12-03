#!/usr/bin/env python3
"""End-to-end smoke tests for the official plugins.

Usage:
    python plugins/tests/smoke_test.py [--only NAME ...] [--keep] [--list]

Runs each skill's scripts the way the agent does, in a temporary directory,
and checks the files they produce. A test is skipped, not failed, when the
runtime lacks something it needs (LibreOffice, Poppler, an npm or Python
package, the qwen CLI); the reason is printed. Run it in the production
runtime image, where nothing should be skipped.

Environment:
    NODE_PATH  directories holding the docx and pptxgenjs npm packages
               (`npm root -g` is tried as well)
    QWEN_BIN   the qwen CLI used by the install test (default: qwen on PATH)

Exit code: 0 when every test passed or was skipped, 1 when one failed.
"""

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OFFICE = ROOT / "plugins" / "qwen-office" / "skills"
RESEARCH = ROOT / "plugins" / "qwen-deep-research" / "skills" / "deep-research"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
PY = sys.executable
TESTS = []


class Skip(Exception):
    pass


def test(name):
    def register(fn):
        TESTS.append((name, fn))
        return fn
    return register


def run(cmd, cwd=None, env=None, timeout=300, check=True):
    full_env = os.environ.copy()
    full_env["PYTHONDONTWRITEBYTECODE"] = "1"  # keep __pycache__ out of the skill folders
    full_env.update(env or {})
    result = subprocess.run([str(c) for c in cmd], cwd=cwd, env=full_env, capture_output=True,
                            text=True, timeout=timeout)
    if check and result.returncode != 0:
        raise AssertionError(f"{' '.join(str(c) for c in cmd)} exited {result.returncode}\n"
                             f"{result.stdout[-1500:]}\n{result.stderr[-1500:]}")
    return result


def need(*tools):
    for tool in tools:
        if not shutil.which(tool):
            raise Skip(f"{tool} is not installed")


def need_py(*modules):
    for module in modules:
        if importlib.util.find_spec(module) is None:
            raise Skip(f"Python package {module} is not installed")


_node_env = None


def node_env():
    global _node_env
    if _node_env is None:
        paths = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
        if shutil.which("npm"):
            root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
            if root:
                paths.append(root)
        _node_env = {"NODE_PATH": os.pathsep.join(paths)}
    return _node_env


def need_node(*packages):
    need("node")
    for package in packages:
        if run(["node", "-e", f"require('{package}')"], env=node_env(), check=False).returncode:
            raise Skip(f"npm package {package} not found (install it globally or set NODE_PATH)")


def pdf_text(path):
    need("pdftotext")
    return run(["pdftotext", "-layout", path, "-"]).stdout


def pdf_pages(path):
    need("pdfinfo")
    match = re.search(r"^Pages:\s+(\d+)", run(["pdfinfo", path]).stdout, re.M)
    return int(match.group(1)) if match else 0


def to_pdf(path, outdir):
    need("soffice")
    run([PY, OFFICE / "docx" / "scripts" / "office" / "soffice.py", "--headless", "--convert-to", "pdf",
         "--outdir", outdir, path], timeout=240)
    pdf = Path(outdir) / (Path(path).stem + ".pdf")
    assert pdf.is_file(), f"LibreOffice produced no PDF for {path}"
    return pdf


# ---------------------------------------------------------------- packaging

@test("validate")
def t_validate(tmp):
    run([PY, ROOT / "plugins" / "tools" / "validate.py", ROOT])


# ---------------------------------------------------------------- docx

@test("docx-gongwen")
def t_docx_gongwen(tmp):
    """GB/T 9704 example builds, passes the OOXML validator and the font check, and lays out on 2 pages."""
    need_node("docx")
    shutil.copy(OFFICE / "docx" / "references" / "gongwen-example.js", tmp)
    run(["node", "gongwen-example.js", "gw.docx"], cwd=tmp, env=node_env())
    run([PY, OFFICE / "docx" / "scripts" / "office" / "validate.py", tmp / "gw.docx"])
    run([PY, OFFICE / "docx" / "scripts" / "check_cjk_fonts.py", tmp / "gw.docx"])
    pdf = to_pdf(tmp / "gw.docx", tmp)
    pages = pdf_pages(pdf)
    assert pages == 2, f"expected 2 pages, got {pages}"
    lines = pdf_text(pdf).splitlines()
    text = "".join(lines).replace(" ", "")
    for needle in ("抄送：", "印发", "—1—", "—2—"):
        assert needle in text, f"{needle!r} missing from the rendered document"
    # Page numbers: odd pages on the right, even pages on the left (GB/T 9704 7.5).
    indent = {n: len(l) - len(l.lstrip()) for l in lines for n in ("1", "2") if l.replace(" ", "") == f"—{n}—"}
    assert indent.get("1", 0) > 20 and indent.get("2", 99) < 5, f"page number placement: {indent}"


@test("docx-font-check")
def t_docx_font_check(tmp):
    """check_cjk_fonts flags Chinese text set in a Latin-only font."""
    need_node("docx")
    (tmp / "bad.js").write_text(
        'const fs = require("fs"); const { Document, Packer, Paragraph, TextRun } = require("docx");\n'
        'const doc = new Document({ sections: [{ children: [new Paragraph({ children: [\n'
        '  new TextRun({ text: "这段中文用了西文字体", font: "Arial" })] })] }] });\n'
        'Packer.toBuffer(doc).then((b) => fs.writeFileSync("bad.docx", b));\n', encoding="utf-8")
    run(["node", "bad.js"], cwd=tmp, env=node_env())
    result = run([PY, OFFICE / "docx" / "scripts" / "check_cjk_fonts.py", tmp / "bad.docx", "--json"], check=False)
    assert result.returncode == 1, f"expected exit 1, got {result.returncode}: {result.stdout[-800:]}"
    assert "Arial" in result.stdout, "the report does not name the Latin font"


# ---------------------------------------------------------------- pptx

DECK_JS = r"""
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.argv[2]);
const THEME = { name: "千问 & 季度复盘", headFontFace: "Arial", bodyFontFace: "Arial",
  headEaFontFace: "微软雅黑", bodyEaFontFace: "微软雅黑",
  colors: { dk1: "1F2328", lt1: "FFFFFF", dk2: "3B2A6B", lt2: "F3F0FA", accent1: "C00000", accent2: "00A3A3",
    accent3: "F2994A", accent4: "EB5757", accent5: "2D9CDB", accent6: "27AE60", hlink: "C00000", folHlink: "8E7CC3" } };
(async () => {
  const pres = new pptxgen(); pres.layout = "LAYOUT_16x9";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const s = pres.addSlide();
  s.addText("2026 年三季度经营复盘", { x: 0.5, y: 0.4, w: 9, h: 0.8, fontSize: 32, bold: true, color: pres.SchemeColor.accent1 });
  s.addText("营收同比增长 23%，华东、华南贡献主要增量", { x: 0.5, y: 1.5, w: 9, h: 1, fontSize: 18 });
  s.addChart(pres.ChartType.bar, [{ name: "营收（亿元）", labels: ["一季度", "二季度", "三季度"], values: [12.1, 13.4, 15.2] }],
    { x: 0.5, y: 2.6, w: 6, h: 2.8, showValue: true, dataLabelFormatCode: "0.0" });
  await pres.writeFile({ fileName: "deck.pptx" });
  await applyTheme("deck.pptx", THEME);
})().catch((e) => { console.error(e); process.exit(1); });
"""


@test("pptx-theme")
def t_pptx_theme(tmp):
    """apply_theme.js writes the palette and East Asian theme fonts; the deck validates and renders."""
    need_node("pptxgenjs")
    (tmp / "deck.js").write_text(DECK_JS, encoding="utf-8")
    run(["node", "deck.js", OFFICE / "pptx" / "scripts" / "apply_theme.js"], cwd=tmp, env=node_env())
    with zipfile.ZipFile(tmp / "deck.pptx") as zf:
        theme = zf.read("ppt/theme/theme1.xml").decode("utf-8")
    assert theme.count('<a:ea typeface="微软雅黑"/>') == 2, "East Asian theme fonts not set for both major and minor fonts"
    assert theme.count('script="Hans" typeface="微软雅黑"') == 2, "Hans script fonts not set"
    assert 'name="千问 &amp; 季度复盘"' in theme, "theme name not escaped or not set"
    assert '<a:srgbClr val="C00000"/>' in theme, "accent color not written"
    run([PY, OFFICE / "pptx" / "scripts" / "check_cjk_fonts.py", tmp / "deck.pptx"])
    run([PY, OFFICE / "pptx" / "scripts" / "office" / "validate.py", tmp / "deck.pptx"])
    assert "经营复盘" in pdf_text(to_pdf(tmp / "deck.pptx", tmp)).replace(" ", "")


# ---------------------------------------------------------------- xlsx

RMB_CASES = {
    1234: "壹仟贰佰叁拾肆元整", 1234.5: "壹仟贰佰叁拾肆元伍角整", 1234.05: "壹仟贰佰叁拾肆元零伍分",
    1234.56: "壹仟贰佰叁拾肆元伍角陆分", 0.5: "伍角整", 0.05: "伍分", 1001.05: "壹仟零壹元零伍分",
    10: "壹拾元整", 100000: "壹拾万元整", 0: "零元整", -56.78: "负伍拾陆元柒角捌分", 0.57: "伍角柒分",
    1.15: "壹元壹角伍分", 123456789.99: "壹亿贰仟叁佰肆拾伍万陆仟柒佰捌拾玖元玖角玖分", 20.3: "贰拾元叁角整",
}


def doc_function(markdown_path, name):
    """Take the function `name` from a Python code block of a reference document, so the
    documented code itself is what gets tested."""
    text = Path(markdown_path).read_text(encoding="utf-8")
    for block in re.findall(r"```python\n(.*?)```", text, re.S):
        lines = block.splitlines()
        starts = [i for i, l in enumerate(lines) if l.startswith(f"def {name}(")]
        if not starts:
            continue
        body = [lines[starts[0]]]
        for line in lines[starts[0] + 1:]:
            if line.strip() and not line[0].isspace():
                break  # first top-level line after the function: usage example
            body.append(line)
        scope = {}
        exec(compile("\n".join(body), str(markdown_path), "exec"), scope)  # trusted: our own documentation
        return scope[name]
    raise AssertionError(f"no python block defining {name} in {markdown_path}")


@test("xlsx-rmb-upper")
def t_xlsx_rmb(tmp):
    """The RMB-in-words formula from cn-finance.md recalculates to the right text in LibreOffice."""
    need_py("openpyxl")
    need("soffice")
    from openpyxl import Workbook, load_workbook
    rmb_upper = doc_function(OFFICE / "xlsx" / "references" / "cn-finance.md", "rmb_upper")
    wb = Workbook()
    ws = wb.active
    ws.title = "大写"
    for row, value in enumerate(RMB_CASES, start=1):
        ws.cell(row, 1, value)
        ws.cell(row, 2, rmb_upper(f"A{row}"))
    ws.cell(1, 3, '="人民币"&' + rmb_upper("A1")[1:])
    wb.save(tmp / "rmb.xlsx")
    result = json.loads(run([PY, OFFICE / "xlsx" / "scripts" / "recalc.py", tmp / "rmb.xlsx", "90"], timeout=300).stdout)
    assert result.get("status") == "success" and not result.get("total_errors"), result
    values = load_workbook(tmp / "rmb.xlsx", data_only=True)["大写"]
    wrong = [(v, values.cell(r, 2).value, want) for r, (v, want) in enumerate(RMB_CASES.items(), start=1)
             if values.cell(r, 2).value != want]
    assert not wrong, f"wrong amounts in words: {wrong}"
    assert values.cell(1, 3).value == "人民币壹仟贰佰叁拾肆元整", values.cell(1, 3).value


# ---------------------------------------------------------------- pdf

PDF_SCRIPT = r"""
import sys
sys.path.insert(0, sys.argv[1])
from cjk_fonts import register_cjk_font
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate
font = register_cjk_font()
style = ParagraphStyle("cn", fontName=font, fontSize=12, leading=20, wordWrap="CJK")
text = "中文排版测试：标点“引号”、书名号《规范》和数字 2026 年。" * 6
SimpleDocTemplate(sys.argv[2], pagesize=A4).build([Paragraph(text, style)])
print(font)
"""


@test("pdf-cjk-font")
def t_pdf_cjk(tmp):
    """reportlab with cjk_fonts.py writes extractable Chinese text and embeds a TrueType CJK font when one exists."""
    need_py("reportlab")
    (tmp / "make.py").write_text(PDF_SCRIPT, encoding="utf-8")
    font = run([PY, tmp / "make.py", OFFICE / "pdf" / "scripts", tmp / "cn.pdf"]).stdout.strip()
    assert "中文排版测试" in pdf_text(tmp / "cn.pdf").replace(" ", "")
    if font == "STSong-Light":
        raise Skip("no TrueType CJK font installed; fell back to STSong-Light (not embedded)")
    need("pdffonts")
    rows = run(["pdffonts", tmp / "cn.pdf"]).stdout.splitlines()[2:]
    # reportlab always lists its initial Helvetica; the standard 14 fonts are never embedded.
    standard = re.compile(r"^(Helvetica|Times|Courier|Symbol|ZapfDingbats)")
    other = [row for row in rows if not standard.match(row)]
    assert other and all(re.search(r"\byes\s+yes\s+yes\b", row) for row in other), \
        "CJK font not embedded:\n" + "\n".join(rows)


FORM_SCRIPT = r"""
import sys
from reportlab.pdfgen import canvas
c = canvas.Canvas(sys.argv[1], pagesize=(595, 842))
c.drawString(72, 760, "Name"); c.acroForm.textfield(name="name", x=150, y=752, width=200, height=22)
c.drawString(72, 720, "Reason"); c.acroForm.textfield(name="reason", x=150, y=712, width=300, height=22)
c.drawString(72, 680, "Code"); c.acroForm.textfield(name="code", x=150, y=672, width=200, height=22)
c.save()
c = canvas.Canvas(sys.argv[2], pagesize=(595, 842))
c.drawString(72, 760, "Name: ____________________")
c.save()
"""


@test("pdf-form-cjk")
def t_pdf_form(tmp):
    """fill_form_cjk.py renders Chinese values in fillable and non-fillable forms."""
    need_py("pypdf", "reportlab")
    (tmp / "make.py").write_text(FORM_SCRIPT, encoding="utf-8")
    run([PY, tmp / "make.py", tmp / "fillable.pdf", tmp / "flat.pdf"])
    values = [{"field_id": "name", "page": 1, "value": "张三"},
              {"field_id": "reason", "page": 1, "value": "北京出差高铁票"},
              {"field_id": "code", "page": 1, "value": "ABC-123"}]
    (tmp / "values.json").write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
    script = OFFICE / "pdf" / "scripts" / "fill_form_cjk.py"
    run([PY, script, tmp / "fillable.pdf", tmp / "values.json", tmp / "filled.pdf"])
    text = pdf_text(tmp / "filled.pdf").replace(" ", "")
    assert "张三" in text and "北京出差高铁票" in text, text[:500]
    flat = {"pages": [{"page_number": 1, "pdf_width": 595, "pdf_height": 842}],
            "form_fields": [{"page_number": 1, "description": "姓名", "field_label": "Name",
                             "label_bounding_box": [72, 72, 110, 86], "entry_bounding_box": [112, 70, 260, 88],
                             "entry_text": {"text": "李四", "font_size": 12}}]}
    (tmp / "flat.json").write_text(json.dumps(flat, ensure_ascii=False), encoding="utf-8")
    run([PY, script, tmp / "flat.pdf", tmp / "flat.json", tmp / "flat-filled.pdf"])
    assert "李四" in pdf_text(tmp / "flat-filled.pdf")
    # FORMS.md checks the result by rendering pages to images.
    need_py("PIL")
    if not (importlib.util.find_spec("pdf2image") or importlib.util.find_spec("pypdfium2")):
        raise Skip("neither pdf2image nor pypdfium2 is installed")
    (tmp / "pages").mkdir()
    run([PY, OFFICE / "pdf" / "scripts" / "convert_pdf_to_images.py", tmp / "filled.pdf", tmp / "pages"])
    from PIL import Image
    with Image.open(tmp / "pages" / "page_1.png") as image:
        assert 990 <= max(image.size) <= 1000, image.size


def make_ofd(path):
    ns = 'xmlns:ofd="http://www.ofdspec.org/2016"'
    parts = {
        "OFD.xml": f'<ofd:OFD {ns} Version="1.1" DocType="OFD"><ofd:DocBody><ofd:DocInfo>'
                   '<ofd:DocID>a1b2c3</ofd:DocID><ofd:Title>电子发票</ofd:Title><ofd:Creator>测试</ofd:Creator>'
                   '<ofd:CustomDatas><ofd:CustomData Name="发票号码">26110000000012345678</ofd:CustomData></ofd:CustomDatas>'
                   '</ofd:DocInfo><ofd:DocRoot>Doc_0/Document.xml</ofd:DocRoot>'
                   '<ofd:Signatures>Doc_0/Signs/Signatures.xml</ofd:Signatures></ofd:DocBody></ofd:OFD>',
        "Doc_0/Document.xml": f'<ofd:Document {ns}><ofd:CommonData><ofd:MaxUnitID>20</ofd:MaxUnitID>'
                              '<ofd:PageArea><ofd:PhysicalBox>0 0 210 140</ofd:PhysicalBox></ofd:PageArea>'
                              '<ofd:PublicRes>PublicRes.xml</ofd:PublicRes>'
                              '<ofd:TemplatePage ID="2" BaseLoc="Tpls/Tpl_0/Content.xml"/></ofd:CommonData>'
                              '<ofd:Pages><ofd:Page ID="1" BaseLoc="Pages/Page_0/Content.xml"/></ofd:Pages>'
                              '<ofd:CustomTags>Tags/CustomTags.xml</ofd:CustomTags></ofd:Document>',
        "Doc_0/PublicRes.xml": f'<ofd:Res {ns} BaseLoc="Res"><ofd:Fonts>'
                               '<ofd:Font ID="3" FontName="宋体" FamilyName="宋体"/></ofd:Fonts></ofd:Res>',
        "Doc_0/Tpls/Tpl_0/Content.xml": f'<ofd:Page {ns}><ofd:Content><ofd:Layer ID="4">'
                                        '<ofd:TextObject ID="5" Boundary="80 8 60 8" Font="3" Size="6">'
                                        '<ofd:TextCode X="0" Y="6">电子发票（普通发票）</ofd:TextCode></ofd:TextObject>'
                                        '<ofd:TextObject ID="6" Boundary="140 20 20 5" Font="3" Size="3.5">'
                                        '<ofd:TextCode X="0" Y="3.5">发票号码：</ofd:TextCode></ofd:TextObject>'
                                        '</ofd:Layer></ofd:Content></ofd:Page>',
        "Doc_0/Pages/Page_0/Content.xml": f'<ofd:Page {ns}><ofd:Template TemplateID="2"/><ofd:Content><ofd:Layer ID="7">'
                                          '<ofd:TextObject ID="10" Boundary="160 20 45 5" Font="3" Size="3.5">'
                                          '<ofd:TextCode X="0" Y="3.5">26110000000012345678</ofd:TextCode></ofd:TextObject>'
                                          '<ofd:TextObject ID="11" Boundary="150 100 40 5" Font="3" Size="3.5">'
                                          '<ofd:TextCode X="0" Y="3.5">¥1130.00</ofd:TextCode></ofd:TextObject>'
                                          '</ofd:Layer></ofd:Content></ofd:Page>',
        "Doc_0/Tags/CustomTags.xml": f'<ofd:CustomTags {ns}><ofd:CustomTag TypeID="invoice" NameSpace="urn:test">'
                                     '<ofd:FileLoc>CustomTag.xml</ofd:FileLoc></ofd:CustomTag></ofd:CustomTags>',
        "Doc_0/Tags/CustomTag.xml": '<fp:eInvoice xmlns:fp="urn:test">'
                                    '<fp:InvoiceNo><fp:ObjectRef PageRef="1">10</fp:ObjectRef></fp:InvoiceNo>'
                                    '<fp:TotalAmount><fp:ObjectRef PageRef="1">11</fp:ObjectRef></fp:TotalAmount>'
                                    '<fp:IssueDate>2026-11-30</fp:IssueDate></fp:eInvoice>',
        "Doc_0/Signs/Signatures.xml": f'<ofd:Signatures {ns}><ofd:Signature ID="1" BaseLoc="Sign_0/Signature.xml"/>'
                                      '</ofd:Signatures>',
    }
    with zipfile.ZipFile(path, "w") as zf:
        for name, xml in parts.items():
            zf.writestr(name, '<?xml version="1.0" encoding="UTF-8"?>' + xml)


@test("pdf-ofd")
def t_ofd(tmp):
    """ofd.py reads metadata, page text (template first) and custom tags, and rejects non-OFD files."""
    make_ofd(tmp / "invoice.ofd")
    script = OFFICE / "pdf" / "scripts" / "ofd.py"
    info = json.loads(run([PY, script, "info", tmp / "invoice.ofd"]).stdout)
    assert info["pages"] == 1 and info["page_size_mm"] == [210.0, 140.0], info
    assert info["fonts"] == ["宋体"] and info["signatures"] == 1 and info["signature_note"], info
    assert info["metadata"]["CustomDatas"]["发票号码"] == "26110000000012345678", info
    text = run([PY, script, "text", tmp / "invoice.ofd"]).stdout
    lines = [l for l in text.splitlines() if l and not l.startswith("===")]
    assert lines[0] == "电子发票（普通发票）", lines
    assert "发票号码：" in lines[1] and "26110000000012345678" in lines[1], lines
    tags = json.loads(run([PY, script, "tags", tmp / "invoice.ofd"]).stdout)
    fields = tags[0]["fields"]
    assert fields == {"InvoiceNo": "26110000000012345678", "TotalAmount": "¥1130.00", "IssueDate": "2026-11-30"}, fields
    with zipfile.ZipFile(tmp / "not.ofd", "w") as zf:
        zf.writestr("hello.txt", "hi")
    assert run([PY, script, "info", tmp / "not.ofd"], check=False).returncode == 2
    (tmp / "junk.ofd").write_bytes(b"not a zip")
    assert run([PY, script, "text", tmp / "junk.ofd"], check=False).returncode == 2


# ---------------------------------------------------------------- deep research

@test("research-audit")
def t_research(tmp):
    """check_report.py passes a sound report and catches broken citations, placeholders and missing sections."""
    script = RESEARCH / "scripts" / "check_report.py"
    for name in ("report-good.md", "report-footnotes.md"):
        result = run([PY, script, FIXTURES / name, "--json"], check=False)
        data = json.loads(result.stdout)
        assert result.returncode == 0 and data["errors"] == 0, f"{name}: {data['issues']}"
    result = run([PY, script, FIXTURES / "report-bad.md", "--json"], check=False)
    data = json.loads(result.stdout)
    assert result.returncode == 1 and data["errors"] == 9, data
    messages = "\n".join(i["message"] for i in data["issues"])
    for needle in ("引用 [5] 在参考文献里不存在", "疑似占位文字", "示例或本地链接", "缺少“分歧与未决问题”章节",
                   "同一个编号 [1] 在正文中指向了不同链接", "追踪参数", "有数字但没有引用"):
        assert needle in messages, f"missing finding: {needle}"
    template = run([PY, script, RESEARCH / "references" / "report-template.md"], check=False)
    assert template.returncode == 1, "the unfilled template must not pass"


# ---------------------------------------------------------------- install

@test("qwen-install")
def t_install(tmp):
    """The packaged archives and the marketplace entry install into Qwen Code with every skill listed."""
    run([PY, ROOT / "plugins" / "tools" / "package.py", "--out", tmp / "dist", "--skip-validate"])
    for name in ("qwen-office-1.0.0.zip", "qwen-deep-research-1.0.0.zip"):
        with zipfile.ZipFile(tmp / "dist" / name) as zf:
            names = zf.namelist()
        assert "qwen-extension.json" in names and not any("__pycache__" in n for n in names), name
    qwen = os.environ.get("QWEN_BIN") or shutil.which("qwen")
    if not qwen:
        raise Skip("qwen CLI not found (set QWEN_BIN)")
    zh = {"LANG": "zh_CN.UTF-8", "LC_ALL": "zh_CN.UTF-8"}
    home = tmp / "home-zip"
    home.mkdir()
    for name in ("qwen-office-1.0.0.zip", "qwen-deep-research-1.0.0.zip"):
        run([qwen, "extensions", "install", tmp / "dist" / name, "--consent"], env={"HOME": str(home)}, timeout=180)
    listing = run([qwen, "extensions", "list"], env={"HOME": str(home), **zh}, timeout=120).stdout
    for needle in ("千问 Office 套件", "千问深度研究", "docx", "pdf", "pptx", "xlsx", "deep-research"):
        assert needle in listing, f"{needle!r} missing from:\n{listing}"
    # Install from a copy of the marketplace: Qwen Code 0.29 leaves a plugin<hash> staging
    # directory inside a local marketplace source, which must not land in the repository.
    market = tmp / "market"
    shutil.copytree(ROOT / ".claude-plugin", market / ".claude-plugin")
    for plugin in ("qwen-office", "qwen-deep-research"):
        shutil.copytree(ROOT / "plugins" / plugin, market / "plugins" / plugin)
    home = tmp / "home-market"
    home.mkdir()
    for plugin in ("qwen-office", "qwen-deep-research"):
        run([qwen, "extensions", "install", f"{market}:{plugin}", "--consent"], env={"HOME": str(home)}, timeout=180)
    listing = run([qwen, "extensions", "list"], env={"HOME": str(home)}, timeout=120).stdout
    assert all(s in listing for s in ("docx", "pdf", "pptx", "xlsx", "deep-research")), listing


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="+", metavar="NAME", help="run only these tests")
    parser.add_argument("--keep", action="store_true", help="keep the temporary files")
    parser.add_argument("--list", action="store_true", help="list the tests and exit")
    args = parser.parse_args()
    if args.list:
        for name, fn in TESTS:
            print(f"{name:16} {(fn.__doc__ or '').strip()}")
        return 0
    selected = [(n, f) for n, f in TESTS if not args.only or n in args.only]
    base = Path(tempfile.mkdtemp(prefix="qwen-plugins-smoke-"))
    counts = {"PASS": 0, "SKIP": 0, "FAIL": 0}
    for name, fn in selected:
        tmp = base / name
        tmp.mkdir()
        start = time.time()
        try:
            fn(tmp)
            status, note = "PASS", ""
        except Skip as exc:
            status, note = "SKIP", str(exc)
        except Exception as exc:  # noqa: BLE001 - report every failure and keep going
            status = "FAIL"
            note = f"{exc}" if isinstance(exc, AssertionError) else traceback.format_exc(limit=3)
        counts[status] += 1
        print(f"{status}  {name:16} {time.time() - start:5.1f}s  {note}".rstrip(), flush=True)
    if args.keep:
        print(f"files kept in {base}")
    else:
        shutil.rmtree(base, ignore_errors=True)
    print(f"{counts['PASS']} passed, {counts['SKIP']} skipped, {counts['FAIL']} failed")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
