"""
Converts uploaded plain-text or Markdown files into Tiptap/ProseMirror
JSON so an upload can be opened directly in the editor with no separate
"imported file" viewer.

Only the subset of Markdown that maps onto the editor's own toolbar is
parsed — headings, **bold**, *italic*, bullet lists, and numbered lists.
Anything fancier in a .md file (tables, code fences, links, etc.) just
degrades to plain paragraph text rather than erroring, since the goal is
"get the content into the editor," not a full CommonMark implementation.
"""
import re
from typing import Any

SUPPORTED_EXTENSIONS = {".txt", ".md"}

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET_RE = re.compile(r"^[-*]\s+(.*)$")
_ORDERED_RE = re.compile(r"^\d+\.\s+(.*)$")
_INLINE_RE = re.compile(r"(\*\*.+?\*\*|\*.+?\*)")


def _parse_inline(text: str) -> list[dict[str, Any]]:
    """Splits a line into Tiptap text nodes, applying bold/italic marks
    for **double** and *single* asterisk spans. Everything else is
    emitted as plain text."""
    nodes: list[dict[str, Any]] = []
    for chunk in _INLINE_RE.split(text):
        if not chunk:
            continue
        if chunk.startswith("**") and chunk.endswith("**") and len(chunk) > 4:
            nodes.append({"type": "text", "marks": [{"type": "bold"}], "text": chunk[2:-2]})
        elif chunk.startswith("*") and chunk.endswith("*") and len(chunk) > 2:
            nodes.append({"type": "text", "marks": [{"type": "italic"}], "text": chunk[1:-1]})
        else:
            nodes.append({"type": "text", "text": chunk})
    return nodes


def _paragraph(text: str) -> dict[str, Any]:
    content = _parse_inline(text)
    return {"type": "paragraph", "content": content} if content else {"type": "paragraph"}


def _plain_text_to_doc(raw: str) -> dict[str, Any]:
    """.txt import: blank lines separate paragraphs; single newlines
    within a paragraph collapse to a space, matching how plain text is
    normally read as prose rather than preserving every line break."""
    blocks = re.split(r"\n\s*\n", raw.strip())
    nodes = [
        _paragraph(" ".join(line.strip() for line in block.splitlines() if line.strip()))
        for block in blocks
        if block.strip()
    ]
    return {"type": "doc", "content": nodes or [{"type": "paragraph"}]}


def _markdown_to_doc(raw: str) -> dict[str, Any]:
    lines = raw.splitlines()
    nodes: list[dict[str, Any]] = []
    paragraph_buffer: list[str] = []
    i = 0

    def flush_paragraph() -> None:
        if paragraph_buffer:
            nodes.append(_paragraph(" ".join(paragraph_buffer)))
            paragraph_buffer.clear()

    while i < len(lines):
        stripped = lines[i].strip()

        if not stripped:
            flush_paragraph()
            i += 1
            continue

        heading_match = _HEADING_RE.match(stripped)
        if heading_match:
            flush_paragraph()
            level = len(heading_match.group(1))
            heading_node: dict[str, Any] = {"type": "heading", "attrs": {"level": level}}
            inline = _parse_inline(heading_match.group(2).strip())
            if inline:
                heading_node["content"] = inline
            nodes.append(heading_node)
            i += 1
            continue

        if _BULLET_RE.match(stripped):
            flush_paragraph()
            items = []
            while i < len(lines) and _BULLET_RE.match(lines[i].strip()):
                item_text = _BULLET_RE.match(lines[i].strip()).group(1)
                items.append({"type": "listItem", "content": [_paragraph(item_text)]})
                i += 1
            nodes.append({"type": "bulletList", "content": items})
            continue

        if _ORDERED_RE.match(stripped):
            flush_paragraph()
            items = []
            while i < len(lines) and _ORDERED_RE.match(lines[i].strip()):
                item_text = _ORDERED_RE.match(lines[i].strip()).group(1)
                items.append({"type": "listItem", "content": [_paragraph(item_text)]})
                i += 1
            nodes.append({"type": "orderedList", "content": items})
            continue

        paragraph_buffer.append(stripped)
        i += 1

    flush_paragraph()
    return {"type": "doc", "content": nodes or [{"type": "paragraph"}]}


def file_to_document_content(filename: str, raw_text: str) -> dict[str, Any]:
    """Dispatches to the right parser based on file extension. Caller is
    responsible for having already validated the extension is supported."""
    if filename.lower().endswith(".md"):
        return _markdown_to_doc(raw_text)
    return _plain_text_to_doc(raw_text)


def title_from_filename(filename: str) -> str:
    """Derives a starting document title from the uploaded filename,
    e.g. 'project-notes_v2.md' -> 'project notes v2'."""
    stem = filename.rsplit(".", 1)[0] if "." in filename else filename
    stem = stem.replace("_", " ").replace("-", " ").strip()
    return stem or "Untitled Document"
