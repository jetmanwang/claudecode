#!/usr/bin/env python3
# Copyright 2026 Qwen Team. Licensed under the Apache License, Version 2.0.
"""给 reportlab 注册一个能显示中文的字体。

reportlab 自带的 Helvetica、Times 没有中文字形，中文会显示成黑块或空白。用法：

    import sys; sys.path.insert(0, "<本 skill 目录>/scripts")
    from cjk_fonts import register_cjk_font
    FONT = register_cjk_font()          # 返回注册后的字体名，例如 "CJK"
    c.setFont(FONT, 12)                 # canvas
    ParagraphStyle("body", fontName=FONT, wordWrap="CJK")   # platypus：中文换行必须设 wordWrap="CJK"

查找顺序：调用方指定的字体文件 → 系统里能嵌入的中文 TrueType 字体（经 fc-list 查找）
→ reportlab 内置的 STSong-Light（CID 字体，不嵌入，由阅读器替换显示）。
reportlab 只能嵌入 TrueType 轮廓的 .ttf / .ttc；思源 / Noto CJK 这类 CFF 轮廓的 .otf / .ttc 会被跳过。

命令行自检：python cjk_fonts.py   # 打印会使用哪个字体
"""

import os
import subprocess
import sys

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFError, TTFont

# 优先级：宋体类适合正文，黑体类适合标题和屏幕阅读；都找不到时用任意支持简体中文的字体
PREFERRED = (
    "SimSun", "NSimSun", "宋体", "FangSong", "仿宋", "SimHei", "黑体", "Microsoft YaHei", "微软雅黑",
    "DengXian", "等线", "WenQuanYi Zen Hei", "文泉驿正黑", "WenQuanYi Micro Hei", "Droid Sans Fallback",
    "AR PL UMing CN", "AR PL UKai CN",
)

_registered = {}


def _candidates():
    """fc-list 中支持简体中文的字体：[(family, path, index)]，按 PREFERRED 排序。"""
    try:
        out = subprocess.run(
            ["fc-list", ":lang=zh-cn", "family", "file", "index"],
            capture_output=True, text=True, timeout=20, check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in out.splitlines():
        # 格式：/path/font.ttc: Family,别名:index=0
        path, _, rest = line.partition(": ")
        families, _, index = rest.rpartition(":index=")
        if not path or not path.lower().endswith((".ttf", ".ttc")):
            continue
        names = [f.strip() for f in families.split(",") if f.strip()]
        try:
            idx = int(index)
        except ValueError:
            idx = 0
        found.append((names, path, idx))

    def rank(item):
        names = item[0]
        for i, want in enumerate(PREFERRED):
            if any(want.lower() == n.lower() for n in names):
                return i
        return len(PREFERRED)

    return [(names[0] if names else os.path.basename(path), path, idx)
            for names, path, idx in sorted(found, key=rank)]


def register_cjk_font(name="CJK", path=None, subfont_index=0, verbose=False):
    """注册中文字体并返回可用于 setFont / fontName 的名字。

    path：指定 .ttf / .ttc 文件（用户提供的字体）；不指定时自动查找。
    同一个 name 只注册一次，重复调用直接返回。
    同时注册同名字体族（粗体、斜体都映射到同一个字体），避免 Paragraph 里的 <b>、<i> 报错；
    中文字体通常没有独立的粗体，<b> 不会变粗，强调请用字号或颜色。
    """
    if name in _registered:
        return _registered[name]
    tried = [(os.path.basename(path), path, subfont_index)] if path else _candidates()
    for family, font_path, index in tried:
        try:
            pdfmetrics.registerFont(TTFont(name, font_path, subfontIndex=index))
        except (TTFError, OSError, ValueError) as exc:  # CFF 轮廓、损坏文件等
            if verbose:
                print(f"跳过 {family}（{font_path}）：{exc}", file=sys.stderr)
            continue
        pdfmetrics.registerFontFamily(name, normal=name, bold=name, italic=name, boldItalic=name)
        _registered[name] = name
        if verbose:
            print(f"使用 {family}（{font_path}，index={index}），字体会嵌入 PDF", file=sys.stderr)
        return name
    # 兜底：Adobe 的 STSong-Light CID 字体，不嵌入，阅读器用本机中文字体替换显示
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    _registered[name] = "STSong-Light"
    if verbose:
        print("没有找到可嵌入的中文 TrueType 字体，使用 STSong-Light（不嵌入）", file=sys.stderr)
    return "STSong-Light"


if __name__ == "__main__":
    print(register_cjk_font(verbose=True))
