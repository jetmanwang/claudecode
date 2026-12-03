#!/usr/bin/env python3
"""Check the official plugin packages before they are published.

Usage:
    python plugins/tools/validate.py [REPO_ROOT] [--json]

Checks the marketplace file, each plugin's manifests, every SKILL.md
(frontmatter rules of the Agent Skills spec, Qwen Code's parser and the
hosted Plugins marketplace), files referenced from skills, package hygiene,
Python and JavaScript syntax, and that shared helper copies have not drifted.

Exit code: 0 no errors (warnings allowed), 1 errors found, 2 cannot run.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("validate.py needs PyYAML: pip install pyyaml", file=sys.stderr)
    sys.exit(2)

SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
SKILL_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
EXTENSION_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# Same frontmatter rule as Qwen Code's skill parser.
FRONTMATTER = re.compile(r"^---\n([\s\S]*?)\n---(?:\n|$)([\s\S]*)$")

SPEC_FIELDS = {"name", "description", "license", "compatibility", "metadata"}
QWEN_FIELDS = {"argument-hint", "when_to_use", "disable-model-invocation", "user-invocable", "priority", "model"}
# Fields the hosted Plugins marketplace refuses in official skills.
FORBIDDEN_FIELDS = {"allowedTools", "allowed-tools", "hooks", "paths", "arguments", "args-file"}

MAX_SKILL_BYTES = 512 * 1024
MAX_SKILL_LINES = 500
MAX_FILE_BYTES = 5 * 1024 * 1024
JUNK_NAMES = {"__pycache__", ".DS_Store", "node_modules", ".git", ".pytest_cache", ".ipynb_checkpoints", "Thumbs.db"}
JUNK_SUFFIXES = {".pyc", ".pyo", ".swp", ".orig", ".rej"}
TEXT_SUFFIXES = {".md", ".py", ".js", ".mjs", ".cjs", ".json", ".txt", ".xml", ".xsd", ".sh", ".yaml", ".yml", ".html", ".css", ""}

# Paths a skill mentions, relative to the skill directory.
PATH_IN_TEXT = re.compile(r"(?<![\w./-])((?:scripts|references|assets|templates)/[\w./-]+|[A-Z][A-Z0-9_]*\.md)\b")
LOCALE_KEYS = {"en", "zh"}  # Qwen Code looks up "zh" for Simplified Chinese, never "zh-CN"


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, where, message):
        self.items.append({"level": level, "where": where, "message": message})

    def error(self, where, message):
        self.add("error", where, message)

    def warn(self, where, message):
        self.add("warning", where, message)

    def count(self, level):
        return sum(1 for i in self.items if i["level"] == level)


def rel(path, root):
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def load_json(path, report, root):
    try:
        raw = path.read_bytes()
    except OSError as exc:
        report.error(rel(path, root), f"cannot read: {exc}")
        return None
    if raw.startswith(b"\xef\xbb\xbf"):
        report.warn(rel(path, root), "starts with a UTF-8 BOM")
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        report.error(rel(path, root), f"invalid JSON: {exc}")
        return None


def check_localized(value, field, where, report):
    if isinstance(value, str):
        if not value.strip():
            report.error(where, f'"{field}" is empty')
        return value
    if isinstance(value, dict):
        if "zh-CN" in value and "zh" not in value:
            report.error(where, f'"{field}" has "zh-CN" but no "zh"; Qwen Code looks up "zh" for Simplified Chinese')
        for key in LOCALE_KEYS - value.keys():
            report.error(where, f'"{field}" has no "{key}" text')
        for key, text in value.items():
            if not isinstance(text, str) or not text.strip():
                report.error(where, f'"{field}.{key}" must be non-empty text')
        return value.get("en")
    report.error(where, f'"{field}" must be text or a {{locale: text}} object')
    return None


def check_plugin_manifests(plugin_dir, entry, report, root):
    name = plugin_dir.name
    where = rel(plugin_dir, root)
    qwen_path = plugin_dir / "qwen-extension.json"
    claude_path = plugin_dir / ".claude-plugin" / "plugin.json"

    if (plugin_dir / "plugin.json").exists():
        report.error(f"{where}/plugin.json", "remove the root plugin.json: Qwen Code reads a root plugin.json "
                     "with an Agent Plugins $schema as a different package format")

    qwen = load_json(qwen_path, report, root) if qwen_path.exists() else None
    if not qwen_path.exists():
        report.error(where, "missing qwen-extension.json")
    claude = load_json(claude_path, report, root) if claude_path.exists() else None
    if not claude_path.exists():
        report.error(where, "missing .claude-plugin/plugin.json (needed for marketplace installs)")

    version = None
    if isinstance(qwen, dict):
        w = rel(qwen_path, root)
        if qwen.get("name") != name:
            report.error(w, f'"name" is {qwen.get("name")!r}, expected the directory name {name!r}')
        if not EXTENSION_NAME.match(str(qwen.get("name", ""))):
            report.error(w, '"name" must be lowercase letters, digits and hyphens')
        version = qwen.get("version")
        if not isinstance(version, str) or not SEMVER.match(version):
            report.error(w, f'"version" {version!r} is not semantic versioning')
        check_localized(qwen.get("displayName"), "displayName", w, report)
        check_localized(qwen.get("description"), "description", w, report)
        extra = set(qwen) - {"name", "version", "displayName", "description"}
        if extra:
            report.warn(w, f"unexpected fields for a skills-only plugin: {', '.join(sorted(extra))}")

    if isinstance(claude, dict):
        w = rel(claude_path, root)
        if claude.get("name") != name:
            report.error(w, f'"name" is {claude.get("name")!r}, expected {name!r}')
        if version and claude.get("version") != version:
            report.error(w, f'"version" {claude.get("version")!r} differs from qwen-extension.json {version!r}')
        for field in ("description", "license", "author"):
            if not claude.get(field):
                report.error(w, f'missing "{field}"')
        for field in ("hooks", "mcpServers", "commands", "agents"):
            if field in claude:
                report.warn(w, f'"{field}" is set; official skills plugins are expected to ship skills only')

    if entry is not None:
        w = ".claude-plugin/marketplace.json"
        if version and entry.get("version") != version:
            report.error(w, f'{name}: version {entry.get("version")!r} differs from the plugin manifests {version!r}')
        for field in ("description", "license", "category"):
            if not entry.get(field):
                report.error(w, f'{name}: missing "{field}"')

    for license_name in ("LICENSE", "NOTICE"):
        if not (plugin_dir / license_name).is_file():
            report.error(where, f"missing {license_name}")
    if not (plugin_dir / "README.md").is_file():
        report.warn(where, "missing README.md")
    return version


def parse_skill(skill_md, report, root):
    w = rel(skill_md, root)
    raw = skill_md.read_bytes()
    if len(raw) > MAX_SKILL_BYTES:
        report.error(w, f"SKILL.md is {len(raw)} bytes; the hosted limit is {MAX_SKILL_BYTES}")
    if raw.startswith(b"\xef\xbb\xbf"):
        report.error(w, "remove the UTF-8 BOM")
    if b"\r\n" in raw:
        report.error(w, "use LF line endings")
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    match = FRONTMATTER.match(text)
    if not match:
        report.error(w, "missing YAML frontmatter between --- lines at the top")
        return None, ""
    try:
        meta = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        report.error(w, f"frontmatter is not valid YAML: {exc}")
        return None, ""
    if not isinstance(meta, dict):
        report.error(w, "frontmatter must be a mapping")
        return None, ""
    body = match.group(2)
    lines = text.count("\n") + 1
    if lines > MAX_SKILL_LINES:
        report.warn(w, f"{lines} lines; keep SKILL.md under {MAX_SKILL_LINES} lines and move detail to references/")
    if not body.strip():
        report.error(w, "body is empty")
    return meta, body


def check_skill(skill_dir, plugin_version, report, root):
    w = rel(skill_dir / "SKILL.md", root)
    meta, body = parse_skill(skill_dir / "SKILL.md", report, root)
    if meta is None:
        return None

    name = meta.get("name")
    if not isinstance(name, str) or not name:
        report.error(w, 'missing "name"')
    else:
        if name != skill_dir.name:
            report.error(w, f'"name" {name!r} must match the directory name {skill_dir.name!r}')
        if not SKILL_NAME.match(name) or len(name) > 64:
            report.error(w, '"name" must be 1-64 lowercase letters, digits and single hyphens')

    desc = meta.get("description")
    if not isinstance(desc, str) or not desc.strip():
        report.error(w, 'missing "description"')
    else:
        if len(desc) > 1024:
            report.error(w, f'"description" is {len(desc)} characters; the limit is 1024')
        if len(desc) < 80:
            report.warn(w, '"description" is short; say what the skill does and when to use it')
        if "<" in desc or ">" in desc:
            report.error(w, '"description" must not contain angle brackets')

    for field in sorted(FORBIDDEN_FIELDS & meta.keys()):
        report.error(w, f'"{field}" is not allowed in official marketplace skills')
    if "model" in meta and meta["model"] != "inherit":
        report.error(w, '"model" may only be "inherit"')
    unknown = set(meta) - SPEC_FIELDS - QWEN_FIELDS - FORBIDDEN_FIELDS
    if unknown:
        report.warn(w, f"unknown frontmatter fields: {', '.join(sorted(unknown))}")

    lic = meta.get("license")
    if lic is not None and not isinstance(lic, str):
        report.error(w, '"license" must be text')
    elif not lic:
        report.warn(w, 'no "license"')
    elif "LICENSE.txt" in lic and not (skill_dir / "LICENSE.txt").is_file():
        report.error(w, '"license" points to LICENSE.txt, which is missing')

    comp = meta.get("compatibility")
    if comp is not None and (not isinstance(comp, str) or not 1 <= len(comp) <= 500):
        report.error(w, '"compatibility" must be 1-500 characters of text')

    md = meta.get("metadata")
    if md is not None:
        if not isinstance(md, dict) or any(not isinstance(v, str) for v in md.values()):
            report.error(w, '"metadata" must map keys to text values (quote versions: "1.0.0")')
        elif plugin_version and md.get("version") and md["version"] != plugin_version:
            report.warn(w, f'metadata.version {md["version"]!r} differs from the plugin version {plugin_version!r}')

    # Files the skill tells the model to open or run must exist.
    texts = [(skill_dir / "SKILL.md", body)]
    for ref in sorted(skill_dir.glob("*.md")) + sorted((skill_dir / "references").glob("*.md")):
        if ref.name != "SKILL.md":
            texts.append((ref, ref.read_text(encoding="utf-8")))
    for path, content in texts:
        for m in PATH_IN_TEXT.finditer(content):
            target = m.group(1).rstrip(".")
            if target.endswith("/"):
                target = target[:-1]
            if any(ch in target for ch in "*{}<>"):
                continue
            if (skill_dir / target).exists() or (path.parent / target).exists():
                continue
            if target in {"SKILL.md", "README.md", "LICENSE.md"}:
                continue
            report.error(rel(path, root), f"mentions {target}, which is not in the skill")
    return name


def check_files(plugin_dir, report, root):
    total = 0
    node = shutil.which("node")
    for path in sorted(plugin_dir.rglob("*")):
        w = rel(path, root)
        inside = path.relative_to(plugin_dir).parts[:-1]
        if any(part in JUNK_NAMES for part in inside):
            continue  # reported once, at the junk directory itself
        if path.is_symlink():
            report.error(w, "symlinks are not allowed in packages")
            continue
        if path.name in JUNK_NAMES or path.suffix in JUNK_SUFFIXES:
            report.error(w, "remove build or editor leftovers before publishing")
            continue
        if not path.is_file():
            continue
        size = path.stat().st_size
        total += size
        if size > MAX_FILE_BYTES:
            report.warn(w, f"large file ({size // 1024} KB)")
        if path.suffix.lower() in TEXT_SUFFIXES:
            raw = path.read_bytes()
            try:
                source = raw.decode("utf-8")
            except UnicodeDecodeError:
                report.error(w, "text file is not UTF-8")
                continue
            if path.suffix == ".py":
                try:
                    compile(source, str(path), "exec")
                except SyntaxError as exc:
                    report.error(w, f"Python syntax error: {exc.msg} (line {exc.lineno})")
            elif path.suffix in {".js", ".mjs", ".cjs"} and node:
                result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
                if result.returncode:
                    report.error(w, "JavaScript syntax error: " + (result.stderr.strip().splitlines() or ["?"])[-1])
    return total


def check_shared_copies(plugin_dir, report, root):
    """Helper files copied into several skills must stay identical."""
    copies = defaultdict(dict)
    for skill_dir in sorted(p for p in (plugin_dir / "skills").iterdir() if p.is_dir()):
        scripts = skill_dir / "scripts"
        if not scripts.is_dir():
            continue
        for path in scripts.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                data = path.read_bytes()
                if not data.strip():
                    continue  # empty package markers such as __init__.py
                copies[str(path.relative_to(skill_dir))][skill_dir.name] = hashlib.sha256(data).hexdigest()
    for relpath, by_skill in sorted(copies.items()):
        if len(by_skill) > 1 and len(set(by_skill.values())) > 1:
            groups = defaultdict(list)
            for skill, digest in by_skill.items():
                groups[digest].append(skill)
            detail = " vs ".join("/".join(sorted(v)) for v in groups.values())
            report.error(f"{rel(plugin_dir, root)}/skills/*/{relpath}", f"copies differ ({detail}); keep them identical")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--json", action="store_true", help="print the findings as JSON")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    report = Report()
    market_path = root / ".claude-plugin" / "marketplace.json"
    if not market_path.is_file():
        print(f"no marketplace file at {market_path}", file=sys.stderr)
        return 2
    market = load_json(market_path, report, root) or {}
    for field in ("name", "owner", "plugins"):
        if not market.get(field):
            report.error(".claude-plugin/marketplace.json", f'missing "{field}"')

    entries = {}
    for entry in market.get("plugins", []):
        name = entry.get("name")
        source = entry.get("source")
        if not name or not isinstance(source, str):
            report.error(".claude-plugin/marketplace.json", f"plugin entry needs name and source: {entry}")
            continue
        if name in entries:
            report.error(".claude-plugin/marketplace.json", f"duplicate plugin {name}")
        plugin_dir = (root / source).resolve()
        if not plugin_dir.is_dir() or root not in plugin_dir.parents:
            report.error(".claude-plugin/marketplace.json", f"{name}: source {source} is not a directory in the repository")
            continue
        if plugin_dir.name != name:
            report.error(".claude-plugin/marketplace.json", f"{name}: source directory is named {plugin_dir.name}")
        entries[name] = (plugin_dir, entry)

    plugins_root = root / "plugins"
    for manifest in sorted(plugins_root.glob("*/qwen-extension.json")):
        if manifest.parent.name not in entries:
            report.warn(rel(manifest.parent, root), "plugin is not listed in the marketplace file")

    summary = []
    for name, (plugin_dir, entry) in sorted(entries.items()):
        version = check_plugin_manifests(plugin_dir, entry, report, root)
        skills_dir = plugin_dir / "skills"
        skills = []
        if not skills_dir.is_dir():
            report.error(rel(plugin_dir, root), "no skills/ directory")
        else:
            for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
                if not (skill_dir / "SKILL.md").is_file():
                    report.error(rel(skill_dir, root), "directory has no SKILL.md")
                    continue
                skill = check_skill(skill_dir, version, report, root)
                if skill:
                    skills.append(f"{name}:{skill}")
            check_shared_copies(plugin_dir, report, root)
        size = check_files(plugin_dir, report, root)
        summary.append({"plugin": name, "version": version, "skills": skills, "bytes": size})

    errors, warnings = report.count("error"), report.count("warning")
    if args.json:
        print(json.dumps({"plugins": summary, "findings": report.items, "errors": errors, "warnings": warnings},
                         ensure_ascii=False, indent=2))
    else:
        for item in summary:
            print(f"{item['plugin']} {item['version']}: {', '.join(item['skills']) or 'no skills'} "
                  f"({item['bytes'] / 1024 / 1024:.1f} MB)")
        for item in report.items:
            print(f"  [{item['level']}] {item['where']}: {item['message']}")
        print(f"{errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
