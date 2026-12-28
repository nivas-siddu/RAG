"""Turn raw files (Hugo markdown, PDF, plain text) into documents made of titled sections."""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Section:
    text: str
    path: str = ""  # heading breadcrumb, e.g. "Secrets > Types of Secret"
    anchor: str = ""
    page: int | None = None  # PDFs only


@dataclass
class Document:
    doc_id: str
    title: str
    filename: str
    url: str = ""
    sections: list[Section] = field(default_factory=list)


_SHORTCODE = re.compile(r"\{\{[<%]\s*(/?)\s*([\w/-]+)(.*?)\s*/?[%>]\}\}", re.DOTALL)
_ATTR = re.compile(r'([\w-]+)\s*=\s*"([^"]*)"')
_HEADING_NAMES = {"whatsnext": "What's next", "prerequisites": "Before you begin",
                  "objectives": "Objectives"}


def _replace_shortcode(match: re.Match) -> str:
    closing, name, raw = match.groups()
    if closing:
        return ""
    attrs = dict(_ATTR.findall(raw))
    positional = re.findall(r'"([^"]*)"', raw)
    if name in ("glossary_tooltip", "glossary_definition"):
        return attrs.get("text") or attrs.get("term_id", "").replace("-", " ")
    if name == "heading" and positional:
        return _HEADING_NAMES.get(positional[0], positional[0])
    if name == "feature-state":
        detail = " ".join(f"{k}={v}" for k, v in attrs.items())
        return f"Feature state: {detail}"
    if name == "code_sample":
        return f"(Example manifest: {attrs.get('file', 'see online docs')})"
    if name == "skew":
        return "(current version)"
    if name == "param":
        return "(current version)" if positional else ""
    return attrs.get("title", "")  # note, caution, tabs, ...: keep the body, drop the wrapper


def clean_markdown(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = _SHORTCODE.sub(_replace_shortcode, text)
    # Microsoft Learn extensions: image/zone directives, includes, callout markers
    text = re.sub(r"^[ \t]*:::.*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\[!(?:INCLUDE|div)[^\]]*\](?:\([^)]*\))?", "", text)
    text = re.sub(r"\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]", lambda m: m[1].title() + ":", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)  # images
    text = re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", text)  # keep link text only
    text = re.sub(r"</?(?:div|span|a|br|table|thead|tbody|tr|td|th|caption)\b[^>]*>", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-")


def split_sections(markdown: str, title: str) -> list[Section]:
    """Split on headings, ignoring '#' lines inside fenced code blocks."""
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    buffer: list[str] = []
    anchor = ""
    in_fence = False

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            path = " > ".join([title, *(h for _, h in stack)])
            sections.append(Section(text=body, path=path, anchor=anchor))
        buffer.clear()

    for line in markdown.split("\n"):
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        match = None if in_fence else re.match(r"^(#{1,6})\s+(.*)$", line)
        if match:
            flush()
            level = len(match.group(1))
            heading = match.group(2)
            explicit = re.search(r"\s*\{#([\w.-]+)\}\s*$", heading)
            heading = re.sub(r"\s*\{#[\w.-]+\}\s*$", "", heading).strip()
            anchor = explicit.group(1) if explicit else _slug(heading)
            stack[:] = [(lvl, h) for lvl, h in stack if lvl < level]
            stack.append((level, heading))
            buffer.append(line.split("{#")[0].rstrip())  # keep the heading in the text
        else:
            buffer.append(line)
    flush()
    return sections


def load_markdown(path: Path, url: str = "") -> Document:
    raw = path.read_text(encoding="utf-8")
    title = path.stem.replace("-", " ").title()
    front_matter = re.match(r"^---\n(.*?)\n---\n", raw, flags=re.DOTALL)
    if front_matter:
        found = re.search(r"^title:\s*(.+)$", front_matter.group(1), flags=re.MULTILINE)
        if found:
            title = found.group(1).strip().strip("\"'")
        raw = raw[front_matter.end():]
    return Document(path.stem, title, path.name, url, split_sections(clean_markdown(raw), title))


def load_pdf(path: Path, url: str = "") -> Document:
    from pypdf import PdfReader

    title = path.stem.replace("-", " ").replace("_", " ")
    sections = []
    for number, page in enumerate(PdfReader(path).pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            sections.append(Section(text=text, path=title, page=number))
    return Document(path.stem, title, path.name, url, sections)


def load_text(path: Path, url: str = "") -> Document:
    title = path.stem.replace("-", " ").replace("_", " ")
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    return Document(path.stem, title, path.name, url, [Section(text, title)] if text else [])


_LOADERS = {".md": load_markdown, ".pdf": load_pdf, ".txt": load_text}


def load_directory(data_dir: Path) -> list[Document]:
    """Load every supported file. One unreadable file is logged and skipped, not fatal."""
    manifest_path = data_dir / "manifest.json"
    urls = {}
    if manifest_path.exists():
        urls = {d["file"]: d["url"] for d in json.loads(manifest_path.read_text())["documents"]}

    documents = []
    for path in sorted(data_dir.glob("*")):
        loader = _LOADERS.get(path.suffix.lower())
        if loader is None:
            continue
        try:
            document = loader(path, urls.get(path.name, ""))
        except Exception:
            logger.exception("Skipping unreadable document %s", path.name)
            continue
        if document.sections:
            documents.append(document)
        else:
            logger.warning("Skipping %s: no extractable text", path.name)
    return documents
