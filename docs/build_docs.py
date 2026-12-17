"""Builds the five Markdown deliverables from docs/src/*.md.

Markers inside the sources:
    {{include:path/to/file.py}}   -> the real file, in a fenced code block (so docs never drift from tested code)
    {{output:docs/outputs/x.txt}} -> a captured real command output, in a fenced block
    {{raw:docs/outputs/x.md}}     -> a captured file inserted as-is (tables)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANG = {".py": "python", ".json": "json", ".jsx": "jsx", ".js": "javascript", ".css": "css", ".toml": "toml",
        ".txt": "text", ".md": "markdown", ".html": "html"}
NAMES = {
    "00_master": "Eco AI - ChangeGuard - Master Project Guide and Complete Project Reference.md",
    "01_dev1": "Eco AI - ChangeGuard - Developer 1 Guide.md",
    "02_dev2": "Eco AI - ChangeGuard - Developer 2 Guide.md",
    "03_integration": "Eco AI - ChangeGuard - Shared Integration Guide.md",
    "04_roadmap": "Eco AI - ChangeGuard - Six-Week Development Roadmap.md",
}


def fence(text: str, lang: str) -> str:
    ticks = "````" if "```" in text else "```"
    return f"{ticks}{lang}\n{text.rstrip()}\n{ticks}"


def expand(src: str) -> str:
    def inc(m):
        p = ROOT / m.group(1)
        return f"**`{m.group(1)}`**\n\n" + fence(p.read_text(encoding="utf-8"), LANG.get(p.suffix, ""))
    def out(m):
        return fence((ROOT / m.group(1)).read_text(encoding="utf-8"), "text")
    def raw(m):
        return (ROOT / m.group(1)).read_text(encoding="utf-8").rstrip()
    src = re.sub(r"\{\{include:([^}]+)\}\}", inc, src)
    src = re.sub(r"\{\{output:([^}]+)\}\}", out, src)
    return re.sub(r"\{\{raw:([^}]+)\}\}", raw, src)


def main() -> None:
    out_dir = ROOT / "dist_docs"
    out_dir.mkdir(exist_ok=True)
    for stem, name in NAMES.items():
        text = expand((ROOT / "docs" / "src" / f"{stem}.md").read_text(encoding="utf-8"))
        assert not re.search(r"\{\{(include|output|raw):", text), f"unresolved marker in {stem}"
        (out_dir / name).write_text(text, encoding="utf-8")
        print(f"{name}: {len(text.splitlines())} lines")


if __name__ == "__main__":
    sys.exit(main())
