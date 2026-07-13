from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Iterable

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
ARIAL = "Arial"
BLACK = "17212B"
BLUE = "2E74B5"
BLUE_DARK = "1F4D78"
MUTED = "5C6B73"
TEAL = "00796B"
AMBER = "B87500"
LIGHT_BLUE = "F2F4F7"
LIGHT_TEAL = "EAF4F2"
WHITE = "FFFFFF"
TABLE_WIDTH_DXA = 9360
TABLE_INDENT_DXA = 120
CELL_MARGIN_DXA = {"top": 80, "bottom": 80, "start": 120, "end": 120}


def set_run_font(run, size: float | None = None, bold: bool | None = None,
                 italic: bool | None = None, color: str = BLACK, name: str = ARIAL) -> None:
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def set_cell_margins(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for side, value in CELL_MARGIN_DXA.items():
        node = tc_mar.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def shade_cell(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    cant_split.set(qn("w:val"), "true")
    tr_pr.append(cant_split)


def create_decimal_abstract_numbering(doc: Document) -> int:
    numbering = doc.part.numbering_part.element
    existing = [
        int(node.get(qn("w:abstractNumId")))
        for node in numbering.findall(qn("w:abstractNum"))
        if node.get(qn("w:abstractNumId")) is not None
    ]
    abstract_id = max(existing, default=-1) + 1
    abstract = OxmlElement("w:abstractNum")
    abstract.set(qn("w:abstractNumId"), str(abstract_id))
    multi = OxmlElement("w:multiLevelType")
    multi.set(qn("w:val"), "singleLevel")
    abstract.append(multi)
    level = OxmlElement("w:lvl")
    level.set(qn("w:ilvl"), "0")
    start = OxmlElement("w:start")
    start.set(qn("w:val"), "1")
    level.append(start)
    num_fmt = OxmlElement("w:numFmt")
    num_fmt.set(qn("w:val"), "decimal")
    level.append(num_fmt)
    lvl_text = OxmlElement("w:lvlText")
    lvl_text.set(qn("w:val"), "%1.")
    level.append(lvl_text)
    lvl_jc = OxmlElement("w:lvlJc")
    lvl_jc.set(qn("w:val"), "left")
    level.append(lvl_jc)
    p_pr = OxmlElement("w:pPr")
    tabs = OxmlElement("w:tabs")
    tab = OxmlElement("w:tab")
    tab.set(qn("w:val"), "num")
    tab.set(qn("w:pos"), "720")
    tabs.append(tab)
    p_pr.append(tabs)
    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), "720")
    ind.set(qn("w:hanging"), "360")
    p_pr.append(ind)
    level.append(p_pr)
    abstract.append(level)
    numbering.append(abstract)
    return abstract_id


def create_numbering_instance(doc: Document, abstract_id: int) -> int:
    numbering = doc.part.numbering_part.element
    existing = [
        int(node.get(qn("w:numId")))
        for node in numbering.findall(qn("w:num"))
        if node.get(qn("w:numId")) is not None
    ]
    num_id = max(existing, default=0) + 1
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(num_id))
    abstract_ref = OxmlElement("w:abstractNumId")
    abstract_ref.set(qn("w:val"), str(abstract_id))
    num.append(abstract_ref)
    level_override = OxmlElement("w:lvlOverride")
    level_override.set(qn("w:ilvl"), "0")
    start_override = OxmlElement("w:startOverride")
    start_override.set(qn("w:val"), "1")
    level_override.append(start_override)
    num.append(level_override)
    numbering.append(num)
    return num_id


def apply_numbering(paragraph, num_id: int) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    old = p_pr.find(qn("w:numPr"))
    if old is not None:
        p_pr.remove(old)
    num_pr = OxmlElement("w:numPr")
    ilvl = OxmlElement("w:ilvl")
    ilvl.set(qn("w:val"), "0")
    num = OxmlElement("w:numId")
    num.set(qn("w:val"), str(num_id))
    num_pr.extend([ilvl, num])
    p_pr.append(num_pr)


def set_table_geometry(table, widths_dxa: list[int]) -> None:
    if sum(widths_dxa) != TABLE_WIDTH_DXA:
        raise ValueError(f"table widths sum to {sum(widths_dxa)}, expected {TABLE_WIDTH_DXA}")
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(TABLE_WIDTH_DXA))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.first_child_found_in("w:tblInd")
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(TABLE_INDENT_DXA))
    tbl_ind.set(qn("w:type"), "dxa")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(width))
        grid.append(grid_col)

    for row in table.rows:
        for idx, (cell, width) in enumerate(zip(row.cells, widths_dxa)):
            cell.width = Inches(width / 1440)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.first_child_found_in("w:tcW")
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def column_widths(column_count: int) -> list[int]:
    ratios = {
        2: [0.28, 0.72],
        3: [0.20, 0.40, 0.40],
        4: [0.18, 0.36, 0.23, 0.23],
        5: [0.16, 0.25, 0.22, 0.18, 0.19],
    }
    selected = ratios.get(column_count, [1 / column_count] * column_count)
    widths = [round(TABLE_WIDTH_DXA * ratio) for ratio in selected[:-1]]
    widths.append(TABLE_WIDTH_DXA - sum(widths))
    return widths


def add_page_field(paragraph) -> None:
    run = paragraph.add_run()
    fld_char1 = OxmlElement("w:fldChar")
    fld_char1.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = " PAGE "
    fld_char2 = OxmlElement("w:fldChar")
    fld_char2.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char1, instr_text, fld_char2])
    set_run_font(run, size=9, color=MUTED)


def ensure_styles(doc: Document) -> None:
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = ARIAL
    normal._element.rPr.rFonts.set(qn("w:ascii"), ARIAL)
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), ARIAL)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor.from_string(BLACK)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.1

    heading_tokens = {
        "Heading 1": (16, BLUE, 12, 6),
        "Heading 2": (13, BLUE, 10, 5),
        "Heading 3": (12, BLUE_DARK, 8, 4),
    }
    for name, (size, color, before, after) in heading_tokens.items():
        style = styles[name]
        style.font.name = ARIAL
        style._element.rPr.rFonts.set(qn("w:ascii"), ARIAL)
        style._element.rPr.rFonts.set(qn("w:hAnsi"), ARIAL)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.keep_together = True

    for name in ("List Bullet", "List Number"):
        style = styles[name]
        style.font.name = ARIAL
        style._element.rPr.rFonts.set(qn("w:ascii"), ARIAL)
        style._element.rPr.rFonts.set(qn("w:hAnsi"), ARIAL)
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(11)
        style.paragraph_format.left_indent = Inches(0.5)
        style.paragraph_format.first_line_indent = Inches(-0.25)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.167

    if "Caption Custom" not in styles:
        caption = styles.add_style("Caption Custom", WD_STYLE_TYPE.PARAGRAPH)
    else:
        caption = styles["Caption Custom"]
    caption.font.name = ARIAL
    caption._element.rPr.rFonts.set(qn("w:ascii"), ARIAL)
    caption._element.rPr.rFonts.set(qn("w:hAnsi"), ARIAL)
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    caption.font.size = Pt(9)
    caption.font.italic = True
    caption.font.color.rgb = RGBColor.from_string(MUTED)
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.space_after = Pt(8)


def configure_page(doc: Document, running_title: str, status: str) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.35)

    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(f"AI INFRA ARCHITECTURE  |  {running_title}")
    set_run_font(r, size=8.5, bold=True, color=MUTED)

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(0)
    prefix = fp.add_run(f"{status}  ·  ")
    set_run_font(prefix, size=8.5, color=MUTED)
    add_page_field(fp)


def add_title_block(doc: Document, title: str, subtitle: str, metadata: list[tuple[str, str]],
                    status_fill: str = LIGHT_TEAL, status_color: str = TEAL,
                    recommendation: str | None = None) -> None:
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(10)

    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_after = Pt(4)
    title_p.paragraph_format.keep_with_next = True
    r = title_p.add_run(title)
    set_run_font(r, size=23, bold=True, color=BLACK)

    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_after = Pt(14)
    sub_p.paragraph_format.keep_with_next = True
    r = sub_p.add_run(subtitle)
    set_run_font(r, size=13.5, color=MUTED)

    for label, value in metadata:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        lr = p.add_run(f"{label}：")
        set_run_font(lr, size=10.5, bold=True, color=BLACK)
        vr = p.add_run(value)
        set_run_font(vr, size=10.5, color=BLACK)

    status_table = doc.add_table(rows=1, cols=1)
    set_table_geometry(status_table, [TABLE_WIDTH_DXA])
    status_table.style = "Table Grid"
    cell = status_table.cell(0, 0)
    shade_cell(cell, status_fill)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    message = recommendation or "建议：以方案 A 作为生产候选；方案 C 仅用于独立实验，不与首版上线耦合。"
    r = p.add_run(message)
    set_run_font(r, size=10.5, bold=True, color=status_color)
    after = doc.add_paragraph()
    after.paragraph_format.space_after = Pt(4)


INLINE_TOKEN = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")


def add_inline(paragraph, text: str, size: float | None = None, color: str = BLACK,
               bold: bool = False, italic: bool = False) -> None:
    for token in INLINE_TOKEN.split(text):
        if not token:
            continue
        if token.startswith("**") and token.endswith("**"):
            run = paragraph.add_run(token[2:-2])
            set_run_font(run, size=size, bold=True, italic=italic, color=color)
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            set_run_font(run, name="Consolas", size=(size or 10.5) - 0.3, color=BLUE_DARK)
            run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        else:
            run = paragraph.add_run(token)
            set_run_font(run, size=size, bold=bold, italic=italic, color=color)


def add_callout(doc: Document, text: str, fill: str = LIGHT_TEAL, color: str = TEAL) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    set_table_geometry(table, [TABLE_WIDTH_DXA])
    cell = table.cell(0, 0)
    shade_cell(cell, fill)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    add_inline(p, text, size=10.5, color=color, bold=True)
    after = doc.add_paragraph()
    after.paragraph_format.space_after = Pt(2)


def add_markdown_table(doc: Document, rows: list[list[str]]) -> None:
    if len(rows) < 2:
        return
    header = rows[0]
    body = rows[2:] if all(re.fullmatch(r"\s*:?-{3,}:?\s*", item) for item in rows[1]) else rows[1:]
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    widths = column_widths(len(header))
    for index, value in enumerate(header):
        cell = table.rows[0].cells[index]
        shade_cell(cell, LIGHT_BLUE)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        add_inline(p, value.strip(), size=9, bold=True)
    set_repeat_table_header(table.rows[0])
    prevent_row_split(table.rows[0])
    for row_values in body:
        if len(row_values) != len(header):
            continue
        row = table.add_row()
        prevent_row_split(row)
        for index, value in enumerate(row_values):
            p = row.cells[index].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_inline(p, value.strip(), size=8.6)
    set_table_geometry(table, widths)
    after = doc.add_paragraph()
    after.paragraph_format.space_after = Pt(2)


def parse_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def render_markdown(doc: Document, source_path: Path, skip_title: bool = True) -> None:
    lines = source_path.read_text(encoding="utf-8").splitlines()
    index = 0
    skipped_first_heading = False
    decimal_abstract_id = create_decimal_abstract_numbering(doc)
    active_number_id: int | None = None
    while index < len(lines):
        raw = lines[index]
        line = raw.strip()
        if not line:
            index += 1
            continue
        number_match = re.match(r"^\d+\.\s+(.+)$", line)
        if number_match is None:
            active_number_id = None
        if line.startswith("# ") and skip_title and not skipped_first_heading:
            skipped_first_heading = True
            index += 1
            continue
        if line.startswith("> "):
            add_callout(doc, line[2:].strip())
            index += 1
            continue
        image_match = re.fullmatch(r"!\[(.+?)\]\((.+?)\)", line)
        if image_match:
            image_path = (source_path.parent / image_match.group(2)).resolve()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            p.add_run().add_picture(str(image_path), width=Inches(6.45))
            index += 1
            continue
        if line.startswith("|") and line.endswith("|"):
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|") and lines[index].strip().endswith("|"):
                rows.append(parse_table_row(lines[index]))
                index += 1
            add_markdown_table(doc, rows)
            continue
        heading_match = re.match(r"^(#{2,4})\s+(.+)$", line)
        if heading_match:
            level = min(len(heading_match.group(1)) - 1, 3)
            p = doc.add_paragraph(style=f"Heading {level}")
            add_inline(p, heading_match.group(2), bold=True)
            index += 1
            continue
        bullet_match = re.match(r"^-\s+(.+)$", line)
        if bullet_match:
            p = doc.add_paragraph(style="List Bullet")
            add_inline(p, bullet_match.group(1))
            index += 1
            continue
        if number_match:
            if active_number_id is None:
                active_number_id = create_numbering_instance(doc, decimal_abstract_id)
            p = doc.add_paragraph(style="List Number")
            apply_numbering(p, active_number_id)
            add_inline(p, number_match.group(1))
            index += 1
            continue
        if line.startswith("图 "):
            p = doc.add_paragraph(style="Caption Custom")
            add_inline(p, line, size=9, color=MUTED, italic=True)
            index += 1
            continue

        paragraph_parts = [line]
        index += 1
        while index < len(lines):
            candidate = lines[index].strip()
            if not candidate:
                index += 1
                break
            if candidate.startswith(("#", ">", "-", "|", "![")) or re.match(r"^\d+\.\s", candidate):
                break
            paragraph_parts.append(candidate)
            index += 1
        p = doc.add_paragraph()
        add_inline(p, " ".join(paragraph_parts))


def build_scheme_a() -> Path:
    source = ROOT / "scheme-a-bounded-delta" / "architecture.md"
    output = ROOT / "scheme-a-bounded-delta" / "MI308X-SGLang-PD-EP-Mooncake-Scheme-A.docx"
    doc = Document()
    ensure_styles(doc)
    configure_page(doc, "SCHEME A · BOUNDED DELTA", "生产候选")
    add_title_block(
        doc,
        "方案 A：MI308X 有界增量架构",
        "SGLang PD 分离、单机 TP8/EP8 与 Mooncake 分层缓存",
        [
            ("硬件边界", "2 台 8×AMD Instinct MI308X 计算节点 + 1 台存储节点"),
            ("设计状态", "生产候选；需按阶段通过性能、正确性与故障注入门槛"),
            ("核心变化", "请求分类、长 Prompt cache bypass、增量 PD、fenced Coordinator"),
            ("日期", "2026-07-13"),
        ],
    )
    render_markdown(doc, source)
    doc.core_properties.title = "方案 A：MI308X 有界增量架构"
    doc.core_properties.subject = "SGLang PD/EP 与 Mooncake L3 架构优化"
    doc.core_properties.author = "AI Infra Architecture Review"
    doc.core_properties.keywords = "MI308X, SGLang, PD, EP, Mooncake, RDMA, KV cache"
    doc.save(output)
    return output


def build_scheme_c() -> Path:
    source = ROOT / "scheme-c-aggressive-experiment" / "architecture.md"
    output = ROOT / "scheme-c-aggressive-experiment" / "MI308X-SGLang-PD-EP-Mooncake-Scheme-C.docx"
    doc = Document()
    ensure_styles(doc)
    configure_page(doc, "SCHEME C · AGGRESSIVE EXPERIMENT", "高风险实验")
    add_title_block(
        doc,
        "方案 C：MI308X 激进实验栈",
        "Coordinator 元数据主备、TP+CP、Sparse/FP8、MTP/EAGLE 与强化完整性",
        [
            ("硬件边界", "2 台 8×AMD Instinct MI308X 计算节点 + 1 台存储节点"),
            ("设计状态", "高风险实验；不得作为生产默认或主机级 HA 声明"),
            ("安全底座", "方案 A 控制组、单变量 cohort、feature flag、独立回滚"),
            ("日期", "2026-07-13"),
        ],
        status_fill="F7E8ED",
        status_color="8E3557",
        recommendation="实验约束：未单项通过的能力不得叠加；C6 组合只能在全部前置闸门完成后启动。",
    )
    render_markdown(doc, source)
    doc.core_properties.title = "方案 C：MI308X 激进实验栈"
    doc.core_properties.subject = "SGLang PD/EP、Mooncake 与高风险并行/推测实验架构"
    doc.core_properties.author = "AI Infra Architecture Review"
    doc.core_properties.keywords = "MI308X, SGLang, PD, EP, Mooncake, TP, CP, MTP, EAGLE, RDMA"
    doc.save(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scheme", choices=["a", "c", "all"], required=True)
    args = parser.parse_args()
    if args.scheme in {"a", "all"}:
        print(build_scheme_a())
    if args.scheme in {"c", "all"}:
        print(build_scheme_c())


if __name__ == "__main__":
    main()
