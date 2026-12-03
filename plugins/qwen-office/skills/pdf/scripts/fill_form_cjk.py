#!/usr/bin/env python3
# Copyright 2026 Qwen Team. Licensed under the Apache License, Version 2.0.
"""用中文字体填写 PDF 表单（可填写表单和不可填写表单都支持）。

fill_fillable_fields.py 和 fill_pdf_form_with_annotations.py 用表单自带的西文字体或注释写字，
中文在多数阅读器里显示为空白。本脚本用可嵌入的中文字体把文字画到页面上，任何阅读器、打印都一致。

用法（输入文件格式与 FORMS.md 中的两种流程相同）：
    # 可填写表单：field_values.json = [{"field_id": ..., "page": 1, "value": ...}, ...]
    python fill_form_cjk.py input.pdf field_values.json output.pdf

    # 不可填写表单：fields.json = {"pages": [...], "form_fields": [... entry_bounding_box, entry_text ...]}
    python fill_form_cjk.py input.pdf fields.json output.pdf

可填写表单里，值含非西文字符的文本框会被“压平”：值仍写入表单数据，但该文本框的控件被移除，
文字直接画在页面上（之后不能再在阅读器里编辑这个框）。纯西文的文本框、复选框、单选框、下拉框按常规方式填写。
"""

import io
import json
import logging
import os
import sys

from pypdf import PdfReader, PdfWriter

# pypdf 会对中文值提示“字体编码不支持”，这些值本来就由本脚本用中文字体重新绘制，提示没有意义
logging.getLogger("pypdf").setLevel(logging.ERROR)
from pypdf.generic import ArrayObject, NameObject
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cjk_fonts import register_cjk_font  # noqa: E402


def needs_cjk(text):
    return any(ord(ch) > 0xFF for ch in str(text))


def draw_in_box(c, font, text, box, size=None, color="000000"):
    """在 PDF 坐标的矩形 (left, bottom, right, top) 内左对齐、垂直居中写一行字，放不下就缩小字号。"""
    left, bottom, right, top = box
    width, height = right - left, top - bottom
    size = float(size or min(12.0, height * 0.7))
    while size > 5 and stringWidth(text, font, size) > width - 2:
        size -= 0.5
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (0, 2, 4))
    c.setFillColorRGB(r, g, b)
    c.setFont(font, size)
    c.drawString(left + 1, bottom + (height - size) / 2 + size * 0.15, text)


def overlay_pages(reader, drawings, font):
    """drawings: {page_index: [(text, box, size, color)]} -> {page_index: overlay page}"""
    result = {}
    for index, items in drawings.items():
        page = reader.pages[index]
        w, h = float(page.mediabox.width), float(page.mediabox.height)
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(w, h))
        for text, box, size, color in items:
            draw_in_box(c, font, text, box, size, color)
        c.save()
        buf.seek(0)
        result[index] = PdfReader(buf).pages[0]
    return result


def fill_fillable(reader, values, font):
    writer = PdfWriter()
    writer.append(reader)
    by_page = {}
    for v in values:
        by_page.setdefault(int(v["page"]), {})[v["field_id"]] = v["value"]
    drawings = {}
    for page_no, field_values in by_page.items():
        page = writer.pages[page_no - 1]
        writer.update_page_form_field_values(page, field_values, auto_regenerate=False)
        cjk = {k: str(v) for k, v in field_values.items() if needs_cjk(v)}
        if not cjk:
            continue
        kept = []
        for ref in page.get("/Annots", []) or []:
            annot = ref.get_object()
            name = annot.get("/T")
            if name is None and "/Parent" in annot:
                name = annot["/Parent"].get_object().get("/T")
            if annot.get("/Subtype") == "/Widget" and name in cjk:
                rect = [float(x) for x in annot["/Rect"]]
                box = (min(rect[0], rect[2]), min(rect[1], rect[3]), max(rect[0], rect[2]), max(rect[1], rect[3]))
                drawings.setdefault(page_no - 1, []).append((cjk[name], box, None, "000000"))
                continue  # 移除这个控件，文字改为直接画在页面上
            kept.append(ref)
        page[NameObject("/Annots")] = ArrayObject(kept)
    for index, overlay in overlay_pages(writer, drawings, font).items():
        writer.pages[index].merge_page(overlay)
    return writer, sum(len(v) for v in drawings.values())


def fill_flat(reader, data, font):
    writer = PdfWriter()
    writer.append(reader)
    pages = {p["page_number"]: p for p in data["pages"]}
    drawings = {}
    for field in data["form_fields"]:
        entry = field.get("entry_text") or {}
        text = entry.get("text")
        if not text:
            continue
        page_no = field["page_number"]
        info = pages[page_no]
        page = reader.pages[page_no - 1]
        pw, ph = float(page.mediabox.width), float(page.mediabox.height)
        x0, y0, x1, y1 = field["entry_bounding_box"]  # 左上原点：图片像素或 PDF 坐标
        if "pdf_width" in info:
            sx = sy = 1.0
        else:
            sx, sy = pw / info["image_width"], ph / info["image_height"]
        box = (x0 * sx, ph - y1 * sy, x1 * sx, ph - y0 * sy)
        drawings.setdefault(page_no - 1, []).append(
            (str(text), box, entry.get("font_size"), str(entry.get("font_color", "000000")).lstrip("#")))
    for index, overlay in overlay_pages(reader, drawings, font).items():
        writer.pages[index].merge_page(overlay)
    return writer, sum(len(v) for v in drawings.values())


def main():
    if len(sys.argv) != 4:
        print("用法：fill_form_cjk.py input.pdf values.json output.pdf", file=sys.stderr)
        return 1
    src, values_path, out = sys.argv[1:]
    with open(values_path, encoding="utf-8") as f:
        data = json.load(f)
    reader = PdfReader(src)
    font = register_cjk_font()
    if isinstance(data, list):
        writer, drawn = fill_fillable(reader, data, font)
        mode = "可填写表单"
    else:
        writer, drawn = fill_flat(reader, data, font)
        mode = "不可填写表单"
    with open(out, "wb") as f:
        writer.write(f)
    print(f"已写入 {out}（{mode}，用中文字体绘制 {drawn} 处，字体 {font}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
