from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from pathlib import Path

from docx import Document
from lxml import etree
from PIL import Image


ROOT = Path(r"E:\codex代码\work\2026-07-10-ai-infra-architecture-optimization")

DELIVERABLES = {
    "A": {
        "path": ROOT
        / "scheme-a-bounded-delta"
        / "MI308X-SGLang-PD-EP-Mooncake-Scheme-A.docx",
        "render_dir": ROOT / "renders" / "scheme-a-v3",
        "expected_pages": 12,
        "required_text": (
            "方案 A",
            "生产候选",
            "PD fail-closed",
            "L3 fail-open",
            "开发半径",
        ),
    },
    "C": {
        "path": ROOT
        / "scheme-c-aggressive-experiment"
        / "MI308X-SGLang-PD-EP-Mooncake-Scheme-C.docx",
        "render_dir": ROOT / "renders" / "scheme-c-v3",
        "expected_pages": 13,
        "required_text": (
            "方案 C",
            "高风险实验",
            "A-Control",
            "C1",
            "C6",
            "最终执行顺序",
        ),
    },
}

IMMUTABLE_FILES = {
    Path(r"E:\codex代码\outputs\2026-07-10-mi308x-sglang-pd-ep-mooncake-architecture.md"):
        ("658A855475F4CF41296605579EF01387308C0EB83940573DFF01153387A9AD02", 24808),
    Path(r"E:\codex代码\.planning\2026-07-10-mi308x-pd-ep-mooncake-design\task_plan.md"):
        ("A302830B1D9325A25B95A948AAFBC4B6E419FA1D275D8E733AC69573141848EB", 4793),
    Path(r"E:\codex代码\.planning\2026-07-10-mi308x-pd-ep-mooncake-design\findings.md"):
        ("2C6A6A0679634E6CA59F8451EB129DA9AABB47A2065205C1CAF9A256AA60842C", 17682),
    Path(r"E:\codex代码\.planning\2026-07-10-mi308x-pd-ep-mooncake-design\progress.md"):
        ("3695F5E776D9482C4457F05C60FC55CC7A33D47F597DF1D2E8322671B369E8E2", 3428),
}

SOURCE = (
    Path(r"C:\Users\tulle\Downloads\ai infra.docx"),
    "36C2527FD0AE3A09E12365ECA760B63FBB600B14F76E309F21DE592101ECC4FB",
)

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
}
W = f"{{{NS['w']}}}"
PLACEHOLDERS = re.compile(r"\b(?:TODO|TBD|PLACEHOLDER)\b|\{\{|\}\}|\?\?\?", re.IGNORECASE)


class VerificationError(AssertionError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def verify_docx(label: str, config: dict[str, object]) -> dict[str, object]:
    path = config["path"]
    require(isinstance(path, Path), f"{label}: invalid path config")
    require(path.is_file(), f"{label}: missing DOCX: {path}")
    require(path.stat().st_size > 100_000, f"{label}: DOCX is unexpectedly small")

    with zipfile.ZipFile(path) as package:
        require(package.testzip() is None, f"{label}: corrupt ZIP member")
        names = set(package.namelist())
        require("word/document.xml" in names, f"{label}: word/document.xml missing")
        root = etree.fromstring(package.read("word/document.xml"))
        media = [name for name in names if name.startswith("word/media/")]
        require(len(media) == 2, f"{label}: expected 2 embedded images, found {len(media)}")
        for name in media:
            require(len(package.read(name)) > 10_000, f"{label}: empty or tiny media asset {name}")

    doc = Document(path)
    require(len(doc.sections) == 1, f"{label}: expected one section")
    section = doc.sections[0]
    expected_twips = {
        "page_width": 12_240,
        "page_height": 15_840,
        "left_margin": 1_440,
        "right_margin": 1_440,
        "top_margin": 1_080,
        "bottom_margin": 1_080,
    }
    for field, expected in expected_twips.items():
        actual = int(getattr(section, field).twips)
        require(actual == expected, f"{label}: {field}={actual}, expected {expected}")

    text = "\n".join(paragraph.text for paragraph in doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                text += "\n" + cell.text
    require(not PLACEHOLDERS.search(text), f"{label}: unresolved placeholder found")
    for token in config["required_text"]:
        require(token in text, f"{label}: required text missing: {token}")
    require(len(doc.inline_shapes) == 2, f"{label}: expected 2 inline shapes")

    tables = root.xpath(".//w:tbl", namespaces=NS)
    require(len(tables) == len(doc.tables) and tables, f"{label}: table count mismatch or zero")
    for index, table in enumerate(tables, 1):
        table_width = table.find("./w:tblPr/w:tblW", NS)
        table_indent = table.find("./w:tblPr/w:tblInd", NS)
        require(table_width is not None, f"{label}: table {index} missing width")
        require(table_indent is not None, f"{label}: table {index} missing indent")
        require(int(table_width.get(W + "w")) == 9360, f"{label}: table {index} width mismatch")
        require(int(table_indent.get(W + "w")) == 120, f"{label}: table {index} indent mismatch")

        grid = table.findall("./w:tblGrid/w:gridCol", NS)
        require(grid, f"{label}: table {index} has no grid")
        require(
            sum(int(column.get(W + "w")) for column in grid) == 9360,
            f"{label}: table {index} grid does not total 9360 twips",
        )

        rows = table.findall("./w:tr", NS)
        require(rows, f"{label}: table {index} has no rows")
        if len(rows) > 1:
            require(
                rows[0].find("./w:trPr/w:tblHeader", NS) is not None,
                f"{label}: table {index} header is not repeatable",
            )
        for row_index, row in enumerate(rows, 1):
            if len(rows) > 1:
                require(
                    row.find("./w:trPr/w:cantSplit", NS) is not None,
                    f"{label}: table {index} row {row_index} can split across pages",
                )
            cell_widths = []
            for cell in row.findall("./w:tc", NS):
                width = cell.find("./w:tcPr/w:tcW", NS)
                require(width is not None, f"{label}: table {index} cell width missing")
                cell_widths.append(int(width.get(W + "w")))
            require(
                sum(cell_widths) == 9360,
                f"{label}: table {index} row {row_index} totals {sum(cell_widths)} twips",
            )

    numbered = root.xpath("count(.//w:pPr/w:numPr)", namespaces=NS)
    require(numbered >= 3, f"{label}: expected real Word numbering, found {numbered}")

    return {
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "paragraphs": len(doc.paragraphs),
        "tables": len(doc.tables),
        "images": len(doc.inline_shapes),
        "numbered_paragraphs": int(numbered),
    }


def verify_render(label: str, config: dict[str, object]) -> dict[str, object]:
    render_dir = config["render_dir"]
    expected_pages = config["expected_pages"]
    require(isinstance(render_dir, Path), f"{label}: invalid render path config")
    pages = sorted(render_dir.glob("page-*.png"))
    require(len(pages) == expected_pages, f"{label}: expected {expected_pages} pages, found {len(pages)}")

    dimensions = set()
    for page in pages:
        require(page.stat().st_size > 200_000, f"{label}: tiny render page {page.name}")
        with Image.open(page) as image:
            image.verify()
        with Image.open(page) as image:
            dimensions.add(image.size)
    require(len(dimensions) == 1, f"{label}: inconsistent render dimensions: {dimensions}")
    return {"pages": len(pages), "dimensions": sorted(dimensions)}


def verify_c_render_stability() -> None:
    previous = ROOT / "renders" / "scheme-c-v2"
    final = ROOT / "renders" / "scheme-c-v3"
    for page_number in range(1, 13):
        name = f"page-{page_number:02d}.png"
        require(
            sha256(previous / name) == sha256(final / name),
            f"C: final render changed previously inspected page {name}",
        )


def verify_immutable_files() -> None:
    for path, (expected_hash, expected_length) in IMMUTABLE_FILES.items():
        require(path.is_file(), f"immutable file missing: {path}")
        require(path.stat().st_size == expected_length, f"immutable file length changed: {path}")
        require(sha256(path) == expected_hash, f"immutable file hash changed: {path}")


def verify_source() -> None:
    path, expected_hash = SOURCE
    require(path.is_file(), f"source DOCX missing: {path}")
    require(sha256(path) == expected_hash, f"source DOCX hash changed: {path}")


def main() -> int:
    try:
        print("FINAL_DELIVERABLE_VERIFICATION")
        for label, config in DELIVERABLES.items():
            docx_result = verify_docx(label, config)
            render_result = verify_render(label, config)
            print(f"{label}_DOCX={docx_result}")
            print(f"{label}_RENDER={render_result}")
        verify_c_render_stability()
        print("C_PAGES_01_12_STABLE=PASS")
        verify_immutable_files()
        print(f"IMMUTABLE_FILES={len(IMMUTABLE_FILES)} PASS")
        verify_source()
        print("SOURCE_HASH=PASS")
        print("OVERALL=PASS")
        return 0
    except (VerificationError, OSError, ValueError, zipfile.BadZipFile) as error:
        print(f"OVERALL=FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
