from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from lxml import etree
from PIL import Image


SOURCE = Path(r"C:\Users\tulle\Downloads\ai infra.docx")
OUT = Path(r"E:\codex代码\work\2026-07-10-ai-infra-architecture-optimization\source_review")
MEDIA = OUT / "media"
CONTENT = OUT / "source_content.md"
METADATA = OUT / "source_metadata.json"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "cp": "http://schemas.openxmlformats.org/package/2006/metadata/core-properties",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "ep": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def element_text(element) -> str:
    parts = []
    for node in element.xpath(".//w:t | .//w:delText"):
        if node.text:
            parts.append(node.text)
    return "".join(parts).strip()


def iter_blocks(document: Document):
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield "paragraph", Paragraph(child, document)
        elif isinstance(child, CT_Tbl):
            yield "table", Table(child, document)


def extract_media(archive: zipfile.ZipFile) -> list[dict]:
    MEDIA.mkdir(parents=True, exist_ok=True)
    items = []
    for name in sorted(archive.namelist()):
        if not name.startswith("word/media/") or name.endswith("/"):
            continue
        target = MEDIA / Path(name).name
        with archive.open(name) as source, target.open("wb") as destination:
            shutil.copyfileobj(source, destination)
        info = {"archive_path": name, "path": str(target), "bytes": target.stat().st_size}
        try:
            with Image.open(target) as image:
                info.update({"width": image.width, "height": image.height, "format": image.format})
        except Exception:
            info["format"] = target.suffix.lower().lstrip(".") or "unknown"
        items.append(info)
    return items


def xml_count(root, expression: str) -> int:
    return len(root.xpath(expression, namespaces=NS))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    document = Document(SOURCE)
    markdown = ["# Extracted Source Content", ""]
    paragraph_count = 0
    table_count = 0
    nonempty_count = 0

    for kind, block in iter_blocks(document):
        if kind == "paragraph":
            paragraph_count += 1
            text = element_text(block._p)
            if not text:
                continue
            nonempty_count += 1
            style = block.style.name if block.style is not None else ""
            if style.startswith("Heading"):
                try:
                    level = int(style.split()[-1])
                except ValueError:
                    level = 2
                markdown.append(f"{'#' * min(level + 1, 6)} {text}")
            else:
                markdown.append(f"[{style or 'Normal'}] {text}")
            markdown.append("")
        else:
            table_count += 1
            markdown.append(f"## Table {table_count}")
            markdown.append("")
            for row_index, row in enumerate(block.rows, start=1):
                values = [" ".join(cell.text.split()) for cell in row.cells]
                markdown.append(f"- Row {row_index}: " + " | ".join(values))
            markdown.append("")

    with zipfile.ZipFile(SOURCE) as archive:
        names = set(archive.namelist())
        document_root = etree.fromstring(archive.read("word/document.xml"))
        comments_count = 0
        if "word/comments.xml" in names:
            comments_root = etree.fromstring(archive.read("word/comments.xml"))
            comments_count = xml_count(comments_root, ".//w:comment")

        pages = None
        if "docProps/app.xml" in names:
            app_root = etree.fromstring(archive.read("docProps/app.xml"))
            page_values = app_root.xpath("string(.//ep:Pages)", namespaces=NS)
            if page_values:
                try:
                    pages = int(page_values)
                except ValueError:
                    pages = None

        media = extract_media(archive)
        metadata = {
            "source": str(SOURCE),
            "sha256": sha256(SOURCE),
            "bytes": SOURCE.stat().st_size,
            "paragraphs": paragraph_count,
            "nonempty_paragraphs": nonempty_count,
            "tables": table_count,
            "sections": len(document.sections),
            "reported_pages": pages,
            "comments": comments_count,
            "tracked_insertions": xml_count(document_root, ".//w:ins"),
            "tracked_deletions": xml_count(document_root, ".//w:del"),
            "drawings": xml_count(document_root, ".//w:drawing"),
            "inline_shapes": len(document.inline_shapes),
            "media": media,
            "core_properties": {
                "title": document.core_properties.title,
                "subject": document.core_properties.subject,
                "author": document.core_properties.author,
                "last_modified_by": document.core_properties.last_modified_by,
                "created": document.core_properties.created.isoformat() if document.core_properties.created else None,
                "modified": document.core_properties.modified.isoformat() if document.core_properties.modified else None,
            },
        }

    CONTENT.write_text("\n".join(markdown), encoding="utf-8")
    METADATA.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
