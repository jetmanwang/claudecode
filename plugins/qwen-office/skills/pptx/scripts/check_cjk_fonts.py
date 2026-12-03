#!/usr/bin/env python3
# Copyright 2026 Qwen Team. Licensed under the Apache License, Version 2.0.
"""检查 .docx / .pptx 里的中文是否落在明确的中文字体上。

Word 和 PowerPoint 给中文字符用“东亚字体”槽（docx 的 w:eastAsia，pptx 的 a:ea），
和西文字体分开设置。只设了西文字体、或者东亚槽是空的，中文会由系统随机回退，
不同电脑上显示不一样，没有中文字体的环境里还可能用日文字形。

用法：
    python check_cjk_fonts.py FILE.docx|FILE.pptx [--json]

退出码：0 没有错误；1 有错误（中文没有指定字体，或用了不含中文字形的西文字体）；2 文件读不了。
提醒（主题回退、日文 / 韩文 / 繁体字体）会列出来，但不影响退出码。
"""

import argparse
import json
import posixpath
import re
import sys
import zipfile
from collections import Counter

try:
    from defusedxml import ElementTree as ET
except ImportError:  # defusedxml 不在时退回标准库（Python 3.7.1+ 自带的 expat 已防实体膨胀攻击）
    import xml.etree.ElementTree as ET

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"


def w(tag):
    return f"{{{W}}}{tag}"


def a(tag):
    return f"{{{A}}}{tag}"


def p(tag):
    return f"{{{P}}}{tag}"


# 中日韩统一表意文字、扩展区、兼容区，CJK 标点（、。〔〕「」），全角符号（，：；！？（））
CJK_RE = re.compile("[　-〿㐀-䶿一-鿿豈-﫿＀-￯\U00020000-\U0003134f]")
KANA_HANGUL_RE = re.compile("[぀-ヿㇰ-ㇿ가-힯ᄀ-ᇿ]")

LATIN_ONLY = {
    "arial", "arial black", "arial narrow", "aptos", "aptos display", "avenir", "book antiqua",
    "bookman old style", "calibri", "calibri light", "cambria", "candara", "century", "century gothic",
    "consolas", "constantia", "corbel", "courier", "courier new", "dejavu sans", "dejavu serif",
    "franklin gothic", "franklin gothic medium", "futura", "garamond", "georgia", "gill sans", "helvetica",
    "helvetica neue", "impact", "inter", "lato", "liberation sans", "liberation serif", "lucida console",
    "lucida sans", "merriweather", "montserrat", "nunito", "open sans", "oswald", "palatino",
    "palatino linotype", "playfair display", "poppins", "raleway", "roboto", "segoe ui", "source sans pro",
    "tahoma", "times", "times new roman", "trebuchet ms", "ubuntu", "verdana",
}
# 日文、韩文、繁体中文字体：能显示汉字，但部分字形不符合简体中文规范
NON_SC_HINTS = (
    "ms mincho", "ms pmincho", "ms gothic", "ms pgothic", "yu gothic", "yu mincho", "meiryo",
    "hiragino kaku", "hiragino mincho", "malgun", "batang", "gulim", "dotum", "mingliu", "jhenghei",
    "dfkai", "新細明體", "細明體", "標楷體", "微軟正黑體",
)
CJK_HINTS = (
    "yahei", "simsun", "nsimsun", "simhei", "fangsong", "kaiti", "dengxian", "pingfang", "hiragino sans gb",
    "heiti", "songti", "stsong", "stheiti", "stkaiti", "stfangsong", "stxihei", "source han", "noto sans cjk",
    "noto serif cjk", "noto sans sc", "noto serif sc", "wenquanyi", "wqy", "harmonyos sans sc",
    "alibaba puhuiti", "droid sans fallback", "fzxiaobiaosong", "fzfangsong", "fzkai", "lisu", "youyuan",
)


def classify(font):
    """返回 cjk / latin / non-sc / unknown / missing。"""
    if not font:
        return "missing"
    f = font.strip().lower()
    if f in LATIN_ONLY:
        return "latin"
    if KANA_HANGUL_RE.search(font) or any(h in f for h in NON_SC_HINTS):
        return "non-sc"
    if CJK_RE.search(font) or any(h in f for h in CJK_HINTS):
        return "cjk"
    return "unknown"


def load(z, name):
    if not name:
        return None
    try:
        return ET.fromstring(z.read(name))
    except KeyError:
        return None


def rel_targets(z, part, type_suffix):
    folder, fname = posixpath.split(part)
    rels = load(z, f"{folder}/_rels/{fname}.rels")
    out = []
    if rels is None:
        return out
    for r in rels:
        if r.get("Type", "").endswith(type_suffix) and r.get("TargetMode") != "External":
            out.append(posixpath.normpath(posixpath.join(folder, r.get("Target", ""))))
    return out


def theme_fonts(root):
    """{'major': {'ea':..., 'hans':..., 'latin':...}, 'minor': {...}}"""
    out = {}
    if root is None:
        return out
    for kind in ("major", "minor"):
        node = root.find(f".//{a(kind + 'Font')}")
        if node is None:
            continue
        entry = {"ea": "", "hans": "", "latin": ""}
        for slot in ("ea", "latin"):
            el = node.find(a(slot))
            if el is not None:
                entry[slot] = el.get("typeface", "")
        for el in node.findall(a("font")):
            if el.get("script") == "Hans":
                entry["hans"] = el.get("typeface", "")
        out[kind] = entry
    return out


def theme_east_asian(theme, kind):
    """主题东亚字体；ea 为空时回退到简体中文（Hans）脚本字体。返回 (字体, 是否回退)。"""
    entry = theme.get(kind, {})
    if entry.get("ea"):
        return entry["ea"], False
    if entry.get("hans"):
        return entry["hans"], True
    return "", False


def snippet(text, n=16):
    text = text.strip()
    return text if len(text) <= n else text[:n] + "…"


class Report:
    def __init__(self, path, kind):
        self.path, self.kind = path, kind
        self.runs = 0
        self.fonts = Counter()
        self.issues = []

    def add(self, where, text, font, source):
        self.runs += 1
        cls = classify(font)
        label = font or "（未指定）"
        if source == "fallback":
            label += "（主题回退）"
        self.fonts[label] += len(CJK_RE.findall(text))
        if cls == "missing":
            self.issue("错误", where, text, "中文没有指定字体，会由系统随机回退")
        elif cls == "latin":
            self.issue("错误", where, text, f"中文用了不含中文字形的西文字体 {font}")
        elif cls == "non-sc":
            self.issue("提醒", where, text, f"{font} 是日文 / 韩文 / 繁体字体，部分汉字字形不符合简体中文规范")
        elif source == "fallback":
            self.issue("提醒", where, text, f"东亚字体槽为空，中文会显示为主题的简体中文字体 {font}；"
                       "要统一字体就给中文显式设置字体")
        elif cls == "unknown":
            self.issue("信息", where, text, f"无法判断 {font} 是否含中文字形，请确认")

    def issue(self, level, where, text, message):
        self.issues.append({"level": level, "where": where, "text": snippet(text), "message": message})

    @property
    def errors(self):
        return sum(1 for i in self.issues if i["level"] == "错误")

    def as_dict(self):
        return {"file": self.path, "type": self.kind, "cjk_runs": self.runs,
                "fonts": dict(self.fonts.most_common()), "errors": self.errors, "issues": self.issues}

    def print(self, limit=30):
        print(f"文件：{self.path}（{self.kind}）")
        print(f"含中文的文字段：{self.runs}")
        if self.fonts:
            print("中文实际字体（按字数）：" + "，".join(f"{k} ×{v}" for k, v in self.fonts.most_common()))
        shown = 0
        for level in ("错误", "提醒", "信息"):
            items = [i for i in self.issues if i["level"] == level]
            # 同一条消息合并显示，避免刷屏
            grouped = {}
            for i in items:
                grouped.setdefault(i["message"], []).append(i)
            for message, group in grouped.items():
                if shown >= limit:
                    break
                where = "、".join(f"{g['where']}“{g['text']}”" for g in group[:3])
                more = f" 等 {len(group)} 处" if len(group) > 3 else ""
                print(f"  [{level}] {message}：{where}{more}")
                shown += 1
        if self.runs == 0:
            print("结论：没有找到中文。")
        elif self.errors:
            print(f"结论：{self.errors} 处错误，需要修正后再交付。")
        else:
            print("结论：没有错误。")


# ---------------------------------------------------------------- docx

def docx_fonts(rpr):
    if rpr is None:
        return {}
    rf = rpr.find(w("rFonts"))
    if rf is None:
        return {}
    return {k: rf.get(w(k)) for k in ("eastAsia", "eastAsiaTheme") if rf.get(w(k))}


def check_docx(z, report):
    styles_root = load(z, "word/styles.xml")
    theme_name = next((n for n in z.namelist() if re.fullmatch(r"word/theme/theme\d*\.xml", n)), None)
    theme = theme_fonts(load(z, theme_name))
    styles, default_para, defaults = {}, None, {}
    if styles_root is not None:
        defaults = docx_fonts(styles_root.find(f"{w('docDefaults')}/{w('rPrDefault')}/{w('rPr')}"))
        for s in styles_root.findall(w("style")):
            based = s.find(w("basedOn"))
            styles[s.get(w("styleId"))] = {
                "basedOn": based.get(w("val")) if based is not None else None,
                "fonts": docx_fonts(s.find(w("rPr"))),
            }
            if s.get(w("type")) == "paragraph" and s.get(w("default")) in ("1", "true", "on"):
                default_para = s.get(w("styleId"))

    def chain(sid):
        out, seen = [], set()
        while sid and sid in styles and sid not in seen:
            seen.add(sid)
            out.append(styles[sid]["fonts"])
            sid = styles[sid]["basedOn"]
        return out

    def resolve(levels):
        for fonts in levels:
            if "eastAsiaTheme" in fonts:  # 规范：有 eastAsiaTheme 时忽略 eastAsia
                kind = "major" if fonts["eastAsiaTheme"].startswith("major") else "minor"
                font, fell_back = theme_east_asian(theme, kind)
                return font, "fallback" if fell_back else "theme"
            if "eastAsia" in fonts:
                return fonts["eastAsia"], "explicit"
        return "", "missing"

    parts = [n for n in z.namelist() if re.fullmatch(
        r"word/(document|header\d*|footer\d*|footnotes|endnotes|comments)\.xml", n)]
    for part in sorted(parts):
        root = load(z, part)
        if root is None:
            continue
        counter = {"p": 0}

        def walk(el, para, pstyle):
            if el.tag == w("p"):
                counter["p"] += 1
                para = counter["p"]
                ps = el.find(f"{w('pPr')}/{w('pStyle')}")
                pstyle = ps.get(w("val")) if ps is not None else default_para
            elif el.tag == w("r"):
                text = "".join(t.text or "" for t in el.findall(w("t")))
                if CJK_RE.search(text):
                    rpr = el.find(w("rPr"))
                    rs = rpr.find(w("rStyle")) if rpr is not None else None
                    levels = [docx_fonts(rpr)] + chain(rs.get(w("val")) if rs is not None else None) \
                        + chain(pstyle) + [defaults]
                    font, source = resolve(levels)
                    report.add(f"{posixpath.basename(part)} 第{para}段", text, font, source)
                return
            elif el.tag == w("del"):
                return  # 已删除的修订内容不显示
            for child in el:
                walk(child, para, pstyle)

        walk(root, 0, default_para)


# ---------------------------------------------------------------- pptx

def lvl_ea(lst, level):
    """lstStyle / txStyles 中某一级的 defRPr/ea 字体。"""
    if lst is None:
        return ""
    node = lst.find(f"{a(f'lvl{level}pPr')}/{a('defRPr')}/{a('ea')}")
    return node.get("typeface", "") if node is not None else ""


def placeholder(sp):
    ph = sp.find(f"{p('nvSpPr')}/{p('nvPr')}/{p('ph')}")
    if ph is None:
        return None
    return {"type": ph.get("type", "body" if ph.get("idx") else "obj"), "idx": ph.get("idx")}


def find_placeholder(root, ph):
    if root is None or ph is None:
        return None
    for sp in root.iter(p("sp")):
        other = placeholder(sp)
        if other is None:
            continue
        if ph["idx"] is not None and other["idx"] == ph["idx"]:
            return sp
        if other["type"] == ph["type"]:
            return sp
    return None


def shape_lst(sp):
    return sp.find(f"{p('txBody')}/{a('lstStyle')}") if sp is not None else None


def check_pptx(z, report):
    pres = load(z, "ppt/presentation.xml")
    default_style = pres.find(p("defaultTextStyle")) if pres is not None else None
    cache = {}

    def master_info(master_part):
        if master_part not in cache:
            master = load(z, master_part)
            themes = rel_targets(z, master_part, "/theme")
            tx = master.find(p("txStyles")) if master is not None else None
            cache[master_part] = {
                "root": master,
                "theme": theme_fonts(load(z, themes[0] if themes else None)),
                "title": tx.find(p("titleStyle")) if tx is not None else None,
                "body": tx.find(p("bodyStyle")) if tx is not None else None,
                "other": tx.find(p("otherStyle")) if tx is not None else None,
            }
        return cache[master_part]

    def resolve_typeface(face, theme):
        if face.startswith("+"):
            kind = "major" if face.startswith("+mj") else "minor"
            if face.endswith("-ea"):
                font, fell_back = theme_east_asian(theme, kind)
                return font, "fallback" if fell_back else "theme"
            return theme.get(kind, {}).get("latin", ""), "theme"
        return face, "explicit"

    slides = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                    key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
    for slide_part in slides:
        slide = load(z, slide_part)
        if slide is None:
            continue
        layouts = rel_targets(z, slide_part, "/slideLayout")
        layout_part = layouts[0] if layouts else None
        layout = load(z, layout_part)
        masters = rel_targets(z, layout_part, "/slideMaster") if layout_part else []
        info = master_info(masters[0]) if masters else {"root": None, "theme": {}, "title": None,
                                                         "body": None, "other": None}
        name = posixpath.basename(slide_part)

        bodies = []  # (txBody, [lstStyle...], txStyle)
        for sp in slide.iter(p("sp")):
            body = sp.find(p("txBody"))
            if body is None:
                continue
            ph = placeholder(sp)
            if ph is None:
                bodies.append((body, [shape_lst(sp)], [info["other"], default_style]))
            else:
                kind = "title" if ph["type"] in ("title", "ctrTitle") else "body"
                if ph["type"] in ("dt", "ftr", "sldNum"):
                    kind = "other"
                lsts = [shape_lst(sp), shape_lst(find_placeholder(layout, ph)),
                        shape_lst(find_placeholder(info["root"], ph))]
                bodies.append((body, lsts, [info[kind]]))
        for tc in slide.iter(a("tc")):
            body = tc.find(a("txBody"))
            if body is not None:
                bodies.append((body, [], [info["other"], default_style]))

        para_no = 0
        for body, lsts, tx_styles in bodies:
            for para in body.findall(a("p")):
                para_no += 1
                ppr = para.find(a("pPr"))
                level = int(ppr.get("lvl", "0")) + 1 if ppr is not None else 1
                for run in list(para.findall(a("r"))) + list(para.findall(a("fld"))):
                    text = "".join(t.text or "" for t in run.findall(a("t")))
                    if not CJK_RE.search(text):
                        continue
                    face = ""
                    ea = run.find(f"{a('rPr')}/{a('ea')}")
                    if ea is not None:
                        face = ea.get("typeface", "")
                    for lst in lsts + tx_styles:
                        if face:
                            break
                        face = lvl_ea(lst, level)
                    if face:
                        font, source = resolve_typeface(face, info["theme"])
                    else:  # 什么都没设：PowerPoint 用主题正文字体的东亚槽
                        font, fell_back = theme_east_asian(info["theme"], "minor")
                        source = "fallback" if fell_back else ("theme" if font else "missing")
                    report.add(f"{name} 第{para_no}段", text, font, source)


def main():
    parser = argparse.ArgumentParser(description="检查 docx / pptx 中文字体设置")
    parser.add_argument("file")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args()
    try:
        z = zipfile.ZipFile(args.file)
        names = set(z.namelist())
    except (OSError, zipfile.BadZipFile) as exc:
        print(f"无法读取 {args.file}：{exc}", file=sys.stderr)
        return 2
    if "word/document.xml" in names:
        report = Report(args.file, "docx")
        check_docx(z, report)
    elif "ppt/presentation.xml" in names:
        report = Report(args.file, "pptx")
        check_pptx(z, report)
    else:
        print(f"{args.file} 不是 .docx 或 .pptx", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
    else:
        report.print()
    return 1 if report.errors else 0


if __name__ == "__main__":
    sys.exit(main())
