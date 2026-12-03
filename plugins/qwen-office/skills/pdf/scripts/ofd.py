#!/usr/bin/env python3
# Copyright 2026 Qwen Team. Licensed under the Apache License, Version 2.0.
"""读取 OFD（GB/T 33190，电子发票、电子公文常用的版式文件）。

用法：
    python ofd.py info FILE.ofd     # 文档信息、页数、页面尺寸、字体、签章、附件、自定义标引（JSON）
    python ofd.py text FILE.ofd     # 按页提取文字（含模板页上的文字，按阅读顺序排列）
    python ofd.py tags FILE.ofd     # 自定义标引（如电子发票的发票号码、金额、购买方）解析成文字（JSON）

说明：
- 只读，不修改文件，不解压到磁盘。
- 不验证电子签章的真伪：签章是否有效要用发票查验平台或专门的验签工具。
- 位置按 OFD 坐标（毫米）近似排序，复杂排版（旋转、多栏）的阅读顺序可能不完全准确。
退出码：0 成功；2 文件无法读取或不是 OFD。
"""

import argparse
import json
import posixpath
import re
import sys
import zipfile

try:
    from defusedxml import ElementTree as ET
except ImportError:  # Python 3.7.1+ 自带的 expat 已防实体膨胀攻击
    import xml.etree.ElementTree as ET

MAX_PART = 50 * 1024 * 1024  # 单个部件解压后上限，防压缩炸弹


class OFDError(Exception):
    pass


def local(tag):
    return tag.rsplit("}", 1)[-1]


def child(el, name):
    for c in el:
        if local(c.tag) == name:
            return c
    return None


def children(el, name):
    return [c for c in el if local(c.tag) == name]


def descendants(el, name):
    return [c for c in el.iter() if local(c.tag) == name]


def text_of(el, name, default=""):
    c = child(el, name) if el is not None else None
    return (c.text or "").strip() if c is not None and c.text else default


def nums(value):
    try:
        return [float(v) for v in (value or "").split()]
    except ValueError:
        return []


class Package:
    def __init__(self, path):
        try:
            self.zip = zipfile.ZipFile(path)
        except (OSError, zipfile.BadZipFile) as exc:
            raise OFDError(f"无法打开 {path}：{exc}")
        self.names = {n.replace("\\", "/").lstrip("/").lower(): n for n in self.zip.namelist()}

    def resolve(self, base_dir, loc):
        loc = (loc or "").strip().replace("\\", "/")
        if not loc:
            return None
        path = loc.lstrip("/") if loc.startswith("/") else posixpath.join(base_dir, loc)
        return posixpath.normpath(path).lstrip("/")

    def xml(self, part):
        if part is None:
            return None
        real = self.names.get(part.lower())
        if real is None:
            return None
        info = self.zip.getinfo(real)
        if info.file_size > MAX_PART:
            raise OFDError(f"{part} 解压后超过 {MAX_PART // 1024 // 1024} MB，拒绝读取")
        try:
            return ET.fromstring(self.zip.read(real))
        except ET.ParseError as exc:
            raise OFDError(f"{part} 不是合法的 XML：{exc}")


class Document:
    def __init__(self, path):
        self.pkg = Package(path)
        root = self.pkg.xml("ofd.xml")
        if root is None or local(root.tag) != "OFD":
            raise OFDError(f"{path} 不是 OFD 文件（缺少 OFD.xml）")
        body = child(root, "DocBody")
        if body is None:
            raise OFDError("OFD.xml 缺少 DocBody")
        self.doc_info = child(body, "DocInfo")
        self.doc_part = self.pkg.resolve("", text_of(body, "DocRoot"))
        self.doc = self.pkg.xml(self.doc_part)
        if self.doc is None:
            raise OFDError(f"找不到 DocRoot 指向的 {self.doc_part}")
        self.doc_dir = posixpath.dirname(self.doc_part)
        self.signatures_part = self.pkg.resolve("", text_of(body, "Signatures"))
        common = child(self.doc, "CommonData")
        self.common = common
        self.templates = {}
        for tpl in children(common, "TemplatePage") if common is not None else []:
            self.templates[tpl.get("ID")] = self.pkg.resolve(self.doc_dir, tpl.get("BaseLoc"))
        pages = child(self.doc, "Pages")
        self.pages = []  # (page_id, part)
        for page in children(pages, "Page") if pages is not None else []:
            self.pages.append((page.get("ID"), self.pkg.resolve(self.doc_dir, page.get("BaseLoc"))))
        self._objects = None

    # ---------------------------------------------------------------- 文字

    @staticmethod
    def _text_items(content_root):
        """页面或模板里的文字：[(id, x, y, size, text)]，坐标单位毫米。"""
        items = []
        if content_root is None:
            return items
        for obj in descendants(content_root, "TextObject"):
            box = nums(obj.get("Boundary"))
            bx, by = (box[0], box[1]) if len(box) >= 2 else (0.0, 0.0)
            ctm = nums(obj.get("CTM"))
            size = nums(obj.get("Size"))
            size = size[0] if size else 3.5
            for code in children(obj, "TextCode"):
                text = code.text or ""
                if not text.strip():
                    continue
                x, y = float(code.get("X", 0) or 0), float(code.get("Y", 0) or 0)
                if len(ctm) == 6:
                    a, b, c, d, e, f = ctm
                    x, y = a * x + c * y + e, b * x + d * y + f
                items.append((obj.get("ID"), bx + x, by + y, size, text))
        return items

    def _page_items(self, part):
        root = self.pkg.xml(part)
        items = []
        if root is None:
            return items
        for tpl in children(root, "Template"):  # 模板页（背景层）先于页面内容
            items += self._text_items(self.pkg.xml(self.templates.get(tpl.get("TemplateID"))))
        items += self._text_items(child(root, "Content"))
        return items

    @staticmethod
    def _lines(items):
        """按 y 聚成行、行内按 x 排序后拼接。"""
        rows = []
        for item in sorted(items, key=lambda i: (i[2], i[1])):
            if rows and abs(item[2] - rows[-1][0]) <= max(1.0, item[3] * 0.4):
                rows[-1][1].append(item)
            else:
                rows.append([item[2], [item]])
        lines = []
        for _, row in rows:
            row.sort(key=lambda i: i[1])
            out, end = "", None
            for _, x, _, size, text in row:
                if end is not None and x - end > size * 1.2:
                    out += "  "
                out += text
                end = x + size * sum(0.5 if ord(ch) < 0x1100 else 1 for ch in text)
            lines.append(out)
        return lines

    def page_texts(self):
        return ["\n".join(self._lines(self._page_items(part))) for _, part in self.pages]

    def objects(self):
        """所有文字对象：{(page_id, object_id): text} 和 {object_id: text}。"""
        if self._objects is None:
            by_page, by_id = {}, {}
            for page_id, part in self.pages:
                for oid, _, _, _, text in self._page_items(part):
                    by_page[(page_id, oid)] = by_page.get((page_id, oid), "") + text
                    by_id[oid] = by_id.get(oid, "") + text
            self._objects = (by_page, by_id)
        return self._objects

    # ---------------------------------------------------------------- 标引

    def custom_tags(self):
        """[{type, namespace, fields: {路径: 文字}}]"""
        tags_part = self.pkg.resolve(self.doc_dir, text_of(self.doc, "CustomTags"))
        root = self.pkg.xml(tags_part)
        if root is None:
            return []
        by_page, by_id = self.objects()
        result = []
        for tag in children(root, "CustomTag"):
            file_part = self.pkg.resolve(posixpath.dirname(tags_part), text_of(tag, "FileLoc"))
            data = self.pkg.xml(file_part)
            fields = {}
            if data is not None:
                self._collect(data, [], fields, by_page, by_id)
            result.append({"type": tag.get("TypeID", ""), "namespace": tag.get("NameSpace", ""),
                           "file": file_part, "fields": fields})
        return result

    def _collect(self, el, path, fields, by_page, by_id):
        refs = children(el, "ObjectRef")
        if refs:
            parts = []
            for ref in refs:
                oid = (ref.text or "").strip()
                text = by_page.get((ref.get("PageRef"), oid), by_id.get(oid, ""))
                parts.append(text)
            fields["/".join(path) or local(el.tag)] = "".join(parts)
        elif len(el) == 0 and (el.text or "").strip() and path:
            fields["/".join(path)] = el.text.strip()  # 直接写在标引文件里的值
        for c in el:
            if local(c.tag) != "ObjectRef":
                self._collect(c, path + [local(c.tag)], fields, by_page, by_id)

    # ---------------------------------------------------------------- 信息

    def info(self):
        meta = {}
        if self.doc_info is not None:
            for key in ("DocID", "Title", "Author", "Subject", "Abstract", "CreationDate", "ModDate",
                        "Creator", "CreatorVersion", "DocUsage"):
                value = text_of(self.doc_info, key)
                if value:
                    meta[key] = value
            custom = child(self.doc_info, "CustomDatas")
            if custom is not None:
                meta["CustomDatas"] = {c.get("Name", ""): (c.text or "").strip() for c in children(custom, "CustomData")}
        area = child(self.common, "PageArea") if self.common is not None else None
        box = nums(text_of(area, "PhysicalBox")) if area is not None else []
        fonts = []
        for res_name in ("PublicRes", "DocumentRes"):
            for res in children(self.common, res_name) if self.common is not None else []:
                root = self.pkg.xml(self.pkg.resolve(self.doc_dir, (res.text or "").strip()))
                for font in descendants(root, "Font") if root is not None else []:
                    name = font.get("FontName") or font.get("FamilyName")
                    if name and name not in fonts:
                        fonts.append(name)
        signatures = 0
        sig_root = self.pkg.xml(self.signatures_part)
        if sig_root is not None:
            signatures = len(descendants(sig_root, "Signature"))
        attachments = []
        att_part = self.pkg.resolve(self.doc_dir, text_of(self.doc, "Attachments"))
        att_root = self.pkg.xml(att_part)
        for att in descendants(att_root, "Attachment") if att_root is not None else []:
            attachments.append({"name": att.get("Name", ""), "format": att.get("Format", ""),
                                "file": self.pkg.resolve(posixpath.dirname(att_part), text_of(att, "FileLoc"))})
        return {
            "metadata": meta,
            "pages": len(self.pages),
            "page_size_mm": box[2:4] if len(box) >= 4 else None,
            "fonts": fonts,
            "signatures": signatures,
            "signature_note": "本工具不验证签章真伪" if signatures else "",
            "attachments": attachments,
            "custom_tags": [t["type"] or t["namespace"] for t in self.custom_tags()],
        }


def main():
    parser = argparse.ArgumentParser(description="读取 OFD 文件")
    parser.add_argument("command", choices=["info", "text", "tags"])
    parser.add_argument("file")
    args = parser.parse_args()
    try:
        doc = Document(args.file)
        if args.command == "info":
            print(json.dumps(doc.info(), ensure_ascii=False, indent=2))
        elif args.command == "tags":
            print(json.dumps(doc.custom_tags(), ensure_ascii=False, indent=2))
        else:
            for i, text in enumerate(doc.page_texts(), start=1):
                print(f"=== 第 {i} 页 ===")
                print(text)
    except OFDError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
