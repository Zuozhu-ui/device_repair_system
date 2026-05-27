"""Convert markdown docs to Word .docx with proper formatting"""
import re
import sys
from pathlib import Path
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

def add_code_run(paragraph, text):
    run = paragraph.add_run(text)
    run.font.name = 'Consolas'
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x1e, 0x29, 0x3b)
    run.element.rPr.rFonts.set(qn('w:eastAsia'), 'Consolas')
    run.font.bold = False

def add_formatted_text(paragraph, text, base_size=11, bold=False):
    """Add text with inline formatting support (**bold**)."""
    parts = re.split(r'(\*\*.+?\*\*)', text)
    for part in parts:
        if part.startswith('**') and part.endswith('**'):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
            run.font.size = Pt(base_size)
        else:
            run = paragraph.add_run(part)
            run.font.size = Pt(base_size)
            if bold:
                run.bold = True

def md_to_docx(md_path, docx_path):
    """Convert a markdown file to .docx"""
    doc = Document()

    # Set default font
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Microsoft YaHei'
    font.size = Pt(11)
    style.element.rPr.rFonts.set(qn('w:eastAsia'), 'Microsoft YaHei')

    md_content = Path(md_path).read_text(encoding='utf-8')
    lines = md_content.split('\n')

    table_rows = []
    in_table = False
    in_code_block = False
    code_buffer = []
    list_items = []
    in_list = False

    def flush_table():
        nonlocal in_table, table_rows
        if not table_rows:
            return
        rows_count = len(table_rows)
        cols_count = max(len(r) for r in table_rows)
        table = doc.add_table(rows=rows_count, cols=cols_count)
        table.style = 'Table Grid'
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, row_data in enumerate(table_rows):
            for j, cell_text in enumerate(row_data):
                cell = table.cell(i, j)
                cell.text = ''
                p = cell.paragraphs[0]
                run = p.add_run(cell_text.strip())
                run.font.size = Pt(10)
                if i == 0:
                    run.bold = True
                    # Header row shading
                    shading = cell._element.get_or_add_tcPr()
                    shd = shading.makeelement(qn('w:shd'), {
                        qn('w:fill'): 'e2e8f0',
                        qn('w:val'): 'clear'
                    })
                    shading.append(shd)
        doc.add_paragraph()  # spacing
        table_rows = []
        in_table = False

    def flush_code():
        nonlocal code_buffer
        if not code_buffer:
            return
        for code_line in code_buffer:
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.left_indent = Inches(0.3)
            # Add background shading via paragraph shading
            pPr = p._element.get_or_add_pPr()
            shd = pPr.makeelement(qn('w:shd'), {
                qn('w:fill'): 'f1f5f9',
                qn('w:val'): 'clear'
            })
            pPr.append(shd)
            add_code_run(p, code_line)
        doc.add_paragraph()
        code_buffer = []

    def flush_list():
        nonlocal in_list, list_items
        if not list_items:
            return
        for item in list_items:
            p = doc.add_paragraph(style='List Bullet')
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(2)
            # Remove leading "- " or "* " or digits.
            text = re.sub(r'^[\-\*\d]+\.?\s*', '', item)
            add_formatted_text(p, text, base_size=11)
        doc.add_paragraph()
        list_items = []
        in_list = False

    i = 0
    while i < len(lines):
        line = lines[i]

        # Code blocks
        if line.strip().startswith('```'):
            if in_code_block:
                flush_code()
                in_code_block = False
            else:
                flush_list()
                flush_table()
                in_code_block = True
            i += 1
            continue
        if in_code_block:
            code_buffer.append(line)
            i += 1
            continue

        # Tables
        if '|' in line and line.strip().startswith('|'):
            cells = [c.strip() for c in line.split('|') if c.strip() != '']
            # Skip separator lines (| --- | --- |)
            if re.match(r'^[\s\|:\-]+$', line):
                i += 1
                continue
            if not in_table:
                flush_list()
                in_table = True
                table_rows = []
            table_rows.append(cells)
            i += 1
            continue
        else:
            if in_table:
                flush_table()

        # Empty line
        if not line.strip():
            flush_list()
            i += 1
            continue

        # Headings
        h_match = re.match(r'^(#{1,6})\s+(.+)$', line)
        if h_match:
            flush_list()
            level = len(h_match.group(1))
            text = h_match.group(2)
            h = doc.add_heading(text, level=min(level, 4))
            for run in h.runs:
                run.font.color.rgb = RGBColor(0x1e, 0x29, 0x3b)
            i += 1
            continue

        # List items
        if re.match(r'^[\-\*]\s+', line) or re.match(r'^\d+[\.\)]\s+', line):
            in_list = True
            list_items.append(line)
            i += 1
            continue
        else:
            flush_list()

        # Regular paragraph
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        add_formatted_text(p, line, base_size=11)
        i += 1

    # Flush remaining
    flush_table()
    flush_code()
    flush_list()

    doc.save(docx_path)
    print(f"  OK {Path(docx_path).name}")


if __name__ == '__main__':
    docs_dir = Path(__file__).parent
    files = [
        "1_需求分析文档.md",
        "2_设计文档.md",
        "3_产品说明书.md",
        "4_测试报告.md",
    ]
    for fname in files:
        md_path = docs_dir / fname
        docx_name = fname.replace('.md', '.docx')
        docx_path = docs_dir / docx_name
        print(f"Converting {fname} ...")
        md_to_docx(str(md_path), str(docx_path))
    print("\nAll done! Files saved in docs/")
