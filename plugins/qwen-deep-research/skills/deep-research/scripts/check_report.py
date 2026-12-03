#!/usr/bin/env python3
# Copyright 2026 Qwen Team. Licensed under the Apache License, Version 2.0.
"""研究报告引用审计。

用法：
    python check_report.py REPORT.md [--json] [--fetch]

检查：
- 行内引用的编号在参考文献里都存在；参考文献都被引用过
- 同一编号的行内链接与参考文献链接一致；参考文献里没有重复链接
- 编号是否按首次出现顺序连续
- 有数字（金额、百分比、增长等）的句子是否带引用；有数字的表格是否注明来源
- 必要章节：核心结论 / 摘要、分歧与未决问题、参考文献（置信度为建议项）
- 占位文字、示例域名、二手来源占比
--fetch 逐个访问参考文献链接，报告打不开的（需要联网，较慢）。

退出码：0 没有错误；1 有错误；2 文件读不了。
"""

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

URL_RE = r"https?://[^\s)\]>）】\"']+"
REF_HEADING = re.compile(r"^#{1,6}\s*(参考文献|参考资料|参考来源|资料来源|引用来源|来源|references|sources|bibliography)\s*$", re.I)
SECTION_RULES = [
    ("summary", "错误", re.compile(r"核心结论|结论先行|摘要|要点|主要结论|执行摘要|summary|key findings|tl;dr", re.I),
     "缺少“核心结论”或“摘要”章节（报告开头要先给结论）"),
    ("unresolved", "错误", re.compile(r"分歧|未决|未解决|局限|不确定|待核实|待验证|缺口|争议|unresolved|limitations|open questions|caveats", re.I),
     "缺少“分歧与未决问题”章节（来源冲突、数据缺失要单列说明）"),
    ("confidence", "提醒", re.compile(r"置信度|可信度|确定性|confidence", re.I),
     "没有“置信度”说明（建议给核心结论标高 / 中 / 低）"),
]
PLACEHOLDERS = re.compile(r"TODO|TBD|待补充|待填写|此处插入|XXX|xxx|\{[^{}\n]{1,20}\}|lorem ipsum|【来源】|\[来源\]|（来源：\s*）", re.I)
FAKE_HOSTS = ("example.com", "example.org", "example.net", "localhost", "127.0.0.1", "your-domain", "domain.com")
SECONDARY = (
    "zhihu.com", "baike.baidu.com", "baijiahao.baidu.com", "tieba.baidu.com", "toutiao.com", "sohu.com/a/",
    "163.com/dy/", "mp.weixin.qq.com", "weibo.com", "csdn.net", "jianshu.com", "bilibili.com", "douyin.com",
    "xiaohongshu.com", "wikipedia.org", "medium.com", "reddit.com", "quora.com", "substack.com",
)
# 需要出处的数字：百分比、金额、带量词的数、倍数、增长……（不含单独的年份、日期、序号）
NUMBER_RE = re.compile(
    r"(?<![\w.])\d[\d,，]*(?:\.\d+)?\s*(?:%|％|‰|个百分点|倍|亿|万|千万|百万|元|美元|欧元|港元|日元|"
    r"人|家|台|辆|吨|千瓦|兆瓦|吉瓦|GW|MW|TWh|kWh|万亿|million|billion|trillion|bn|mn|bps|x\b)"
    r"|(?:同比|环比|增长|下降|增加|减少|提升|上涨|下跌|占比|份额|规模)[^。；;\n]{0,8}?\d+(?:\.\d+)?",
    re.I,
)
INLINE_PATTERNS = [
    re.compile(r"\[\[(\d+)\]\]\((" + URL_RE + r")\)"),            # [[1]](url)
    re.compile(r"(?<!\[)\[(\d+)\]\((" + URL_RE + r")\)"),          # [1](url)
    re.compile(r"\[\^(\d+)\](?!:)"),                               # [^1] 脚注
    re.compile(r"(?<![\[A-Za-z0-9_])\[(\d+(?:\s*[,，、\-–]\s*\d+)*)\](?![(\[:])"),  # [1] [1,2] [1-3]
]


def clean_url(url):
    return url.rstrip(".,;:，。；：、")


def expand(numbers):
    out = []
    for part in re.split(r"[,，、]", numbers):
        part = part.strip()
        m = re.fullmatch(r"(\d+)\s*[\-–]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            out += list(range(a, b + 1)) if 0 < b - a < 50 else [a, b]
        elif part.isdigit():
            out.append(int(part))
    return out


class Audit:
    def __init__(self):
        self.items = []

    def add(self, level, message, where=""):
        self.items.append({"level": level, "message": message, "where": where})

    def count(self, level):
        return sum(1 for i in self.items if i["level"] == level)


def split_report(lines):
    """返回 (正文行, 参考文献行, 参考文献标题行号)。参考文献节到下一个同级或更高级标题为止。"""
    start = None
    for i, line in enumerate(lines):
        if REF_HEADING.match(line.strip()):
            start = i
    if start is None:
        return lines, [], None
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    end = len(lines)
    for j in range(start + 1, len(lines)):
        m = re.match(r"^(#{1,6})\s", lines[j])
        if m and len(m.group(1)) <= level:
            end = j
            break
    return lines[:start] + lines[end:], lines[start + 1:end], start + 1


def parse_references(ref_lines):
    """{编号: {"url": ..., "text": ..., "line": ...}}，以及重复编号列表。"""
    refs, dup_numbers = {}, []
    current = None
    for offset, raw in enumerate(ref_lines):
        line = raw.strip()
        m = (re.match(r"^(?:[-*]\s*)?\[(\d+)\]\s*(.*)$", line)           # [1] ...
             or re.match(r"^\[\^(\d+)\]:\s*(.*)$", line)                 # [^1]: ...
             or re.match(r"^(\d+)[.、)]\s*(.*)$", line))                  # 1. ...
        if m:
            n = int(m.group(1))
            if n in refs:
                dup_numbers.append(n)
            current = refs[n] = {"text": m.group(2), "url": None, "line": offset}
        elif current is not None and line:
            current["text"] += " " + line
        else:
            continue
        if current is not None and current["url"] is None:
            u = re.search(URL_RE, current["text"])
            if u:
                current["url"] = clean_url(u.group(0))
    return refs, dup_numbers


def find_citations(body_lines):
    """[(编号, url 或 None, 行号)]，按出现顺序。"""
    found = []
    in_code = False
    for i, line in enumerate(body_lines, start=1):
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        spans = []
        for pattern in INLINE_PATTERNS:
            for m in pattern.finditer(line):
                if any(a <= m.start() < b for a, b in spans):
                    continue
                spans.append((m.start(), m.end()))
                url = clean_url(m.group(2)) if m.lastindex and m.lastindex >= 2 else None
                for n in expand(m.group(1)):
                    found.append((n, url, i, m.start()))
    found.sort(key=lambda x: (x[2], x[3]))
    return [(n, url, line) for n, url, line, _ in found]


def has_citation(text):
    return any(p.search(text) for p in INLINE_PATTERNS)


def mask_citations(text):
    """把行内引用换成占位符，避免链接里的 ? . 把句子切断。"""
    for pattern in INLINE_PATTERNS:
        text = pattern.sub("\u27e6C\u27e7", text)
    return text


def check_numbers(body_lines, audit):
    in_code, table, table_start = False, [], 0
    uncited = []

    def flush_table():
        rows = [r for r in table[2:] if not re.fullmatch(r"[|\s:\-]+", r)]  # 去掉表头和分隔行
        if rows and any(re.search(r"\d", r) for r in rows):
            following = body_lines[table_start + len(table) - 1: table_start + len(table) + 2]
            if not any(has_citation(r) for r in table + following):
                audit.add("提醒", "表格里有数据但没有标注来源（加“来源”列或在表下注明）", f"第 {table_start} 行")

    for i, line in enumerate(body_lines, start=1):
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if s.startswith("|"):
            if not table:
                table_start = i
            table.append(s)
            continue
        flush_table()
        table = []
        if not s or s.startswith("#") or s.startswith(">"):
            continue
        for sentence in re.split(r"(?<=[。！？；])|(?<=[.!?;])\s+", mask_citations(s)):
            if NUMBER_RE.search(sentence) and "\u27e6C\u27e7" not in sentence:
                uncited.append((i, sentence.strip()[:40]))
    flush_table()
    for line_no, text in uncited[:15]:
        audit.add("提醒", f"有数字但没有引用：“{text}”", f"第 {line_no} 行")
    if len(uncited) > 15:
        audit.add("提醒", f"另有 {len(uncited) - 15} 句带数字的句子没有引用", "")
    return len(uncited)


def fetch_status(url, timeout=12):
    headers = {"User-Agent": "Mozilla/5.0 (compatible; report-checker/1.0)"}
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405, 501):
                continue
            return exc.code
        except Exception as exc:  # 网络错误、超时、证书问题
            if method == "GET":
                return f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"[:100]
    return None


def audit_report(text, fetch=False):
    audit = Audit()
    lines = text.splitlines()
    body, ref_lines, ref_line_no = split_report(lines)
    refs, dup_numbers = parse_references(ref_lines)
    cites = find_citations(body)
    cited_numbers = [n for n, _, _ in cites]

    # 章节
    headings = [l.strip("# ").strip() for l in lines if re.match(r"^#{1,6}\s", l)]
    head_text = "\n".join(headings[:4]) + "\n" + "\n".join(lines[:30])
    for key, level, pattern, message in SECTION_RULES:
        scope = head_text if key == "summary" else "\n".join(headings)
        if not pattern.search(scope):
            audit.add(level, message)
    if ref_line_no is None:
        audit.add("错误", "没有找到“参考文献”章节（标题写成“## 参考文献”或“## References”）")
    if not cites:
        audit.add("错误", "正文里没有任何行内引用（每个事实和数字后面要有 [[n]](URL)）")

    # 引用与参考文献对应
    for n in sorted(set(cited_numbers)):
        if n not in refs:
            first = next(line for m, _, line in cites if m == n)
            audit.add("错误", f"引用 [{n}] 在参考文献里不存在", f"正文第 {first} 行")
    for n in sorted(refs):
        if n not in cited_numbers:
            audit.add("提醒", f"参考文献 [{n}] 在正文中没有被引用")
    for n in sorted(set(dup_numbers)):
        audit.add("错误", f"参考文献编号 [{n}] 重复")
    for n, url, line in cites:
        if url and n in refs and refs[n]["url"] and url != refs[n]["url"]:
            audit.add("错误", f"引用 [{n}] 的链接与参考文献不一致：{url} ≠ {refs[n]['url']}", f"正文第 {line} 行")
    inline_urls = defaultdict(set)
    for n, url, _ in cites:
        if url:
            inline_urls[n].add(url)
    for n, urls in inline_urls.items():
        if len(urls) > 1:
            audit.add("错误", f"同一个编号 [{n}] 在正文中指向了不同链接：{'、'.join(sorted(urls))}")

    # 参考文献本身
    url_numbers = defaultdict(list)
    for n, ref in sorted(refs.items()):
        url = ref["url"]
        if not url:
            if not re.search(r"doi|ISBN|\[(M|J|D|S|P|C|N|R|G)\]", ref["text"], re.I):
                audit.add("提醒", f"参考文献 [{n}] 没有链接或 DOI，读者无法核对")
            continue
        url_numbers[url.lower().rstrip("/")].append(n)
        host = urllib.parse.urlparse(url).netloc.lower()
        if any(f in host for f in FAKE_HOSTS):
            audit.add("错误", f"参考文献 [{n}] 是示例或本地链接：{url}")
        if urllib.parse.urlparse(url).path in ("", "/") and not urllib.parse.urlparse(url).query:
            audit.add("提醒", f"参考文献 [{n}] 只给了网站首页，应链接到具体页面：{url}")
        if re.search(r"[?&]utm_", url):
            audit.add("提醒", f"参考文献 [{n}] 的链接带追踪参数，建议去掉：{url}")
    for url, numbers in url_numbers.items():
        if len(numbers) > 1:
            audit.add("提醒", f"参考文献 {'、'.join(f'[{n}]' for n in numbers)} 是同一个链接，应合并为一个编号")

    # 编号顺序
    order = []
    for n in cited_numbers:
        if n not in order:
            order.append(n)
    if order and order != sorted(order):
        audit.add("信息", "引用编号没有按首次出现的顺序排列（顺序编码制要求按首次出现编号）")
    if refs and sorted(refs) != list(range(1, len(refs) + 1)):
        audit.add("信息", f"参考文献编号不连续：{sorted(refs)}")

    # 二手来源
    secondary = [n for n, r in refs.items() if r["url"] and any(d in r["url"].lower() for d in SECONDARY)]
    if refs and secondary:
        share = len(secondary) / len(refs)
        level = "提醒" if share > 0.3 else "信息"
        audit.add(level, f"{len(secondary)}/{len(refs)} 个来源是百科、社区或自媒体（{'、'.join(f'[{n}]' for n in secondary[:10])}），"
                         "关键结论要追到一手来源")

    # 占位文字
    for i, line in enumerate(lines, start=1):
        if PLACEHOLDERS.search(line) and not line.strip().startswith("```"):
            audit.add("错误", f"疑似占位文字：“{line.strip()[:40]}”", f"第 {i} 行")

    uncited = check_numbers(body, audit)

    broken = []
    if fetch:
        for n, ref in sorted(refs.items()):
            if ref["url"]:
                status = fetch_status(ref["url"])
                if not (isinstance(status, int) and status < 400):
                    broken.append(n)
                    audit.add("提醒", f"参考文献 [{n}] 打不开（{status}）：{ref['url']}")

    stats = {
        "citations": len(cites),
        "cited_sources": len(set(cited_numbers)),
        "references": len(refs),
        "secondary_sources": len(secondary),
        "uncited_number_sentences": uncited,
        "unreachable": broken if fetch else None,
    }
    return audit, stats


def main():
    parser = argparse.ArgumentParser(description="研究报告引用审计")
    parser.add_argument("report")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--fetch", action="store_true", help="逐个访问参考文献链接")
    args = parser.parse_args()
    try:
        with open(args.report, encoding="utf-8") as f:
            text = f.read()
    except OSError as exc:
        print(f"无法读取 {args.report}：{exc}", file=sys.stderr)
        return 2
    audit, stats = audit_report(text, fetch=args.fetch)
    if args.json:
        print(json.dumps({"file": args.report, "stats": stats, "errors": audit.count("错误"),
                          "warnings": audit.count("提醒"), "issues": audit.items}, ensure_ascii=False, indent=2))
    else:
        print(f"报告：{args.report}")
        print(f"行内引用 {stats['citations']} 处，引用来源 {stats['cited_sources']} 个，参考文献 {stats['references']} 条，"
              f"其中二手来源 {stats['secondary_sources']} 条")
        for level in ("错误", "提醒", "信息"):
            for item in audit.items:
                if item["level"] == level:
                    where = f"（{item['where']}）" if item["where"] else ""
                    print(f"  [{level}] {item['message']}{where}")
        errors = audit.count("错误")
        print(f"结论：{errors} 个错误，{audit.count('提醒')} 个提醒。" + ("修正错误后再交付。" if errors else ""))
    return 1 if audit.count("错误") else 0


if __name__ == "__main__":
    sys.exit(main())
