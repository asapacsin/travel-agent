"""Local stand-in for the workflow's last step (md_to_docx on Dify): turn guide.md into a styled Word file.

Usage: ../v5.2/.venv/Scripts/python.exe -X utf8 preview_docx.py <case-dir> <output.docx>
Photos are downloaded from the URLs the workflow already checked.
"""
import re
import ssl
import sys
from io import BytesIO
from pathlib import Path

import httpx
import truststore
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

TEAL, CORAL, GREY = RGBColor(0x0E, 0x5E, 0x6F), RGBColor(0xD9, 0x6C, 0x4A), RGBColor(0x6B, 0x6B, 0x6B)
TOKEN = re.compile(r'\*\*(.+?)\*\*|\*(.+?)\*|\[([^\]]+)\]\(<?([^)>]+)>?\)')
SSL = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def unescape(t):
    return re.sub(r'\\([\\`*_{}\[\]()#!|>])', r'\1', t)


def shade(cell, hex_color):
    tc = cell._tc.get_or_add_tcPr(); s = OxmlElement('w:shd')
    s.set(qn('w:val'), 'clear'); s.set(qn('w:color'), 'auto'); s.set(qn('w:fill'), hex_color); tc.append(s)


def link(par, text, url):
    rid = par.part.relate_to(url, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', is_external=True)
    h = OxmlElement('w:hyperlink'); h.set(qn('r:id'), rid)
    r = OxmlElement('w:r'); rpr = OxmlElement('w:rPr')
    for tag, val in (('w:color', '1F5FAD'), ('w:u', 'single')):
        e = OxmlElement(tag); e.set(qn('w:val'), val); rpr.append(e)
    r.append(rpr); t = OxmlElement('w:t'); t.text = text; t.set(qn('xml:space'), 'preserve'); r.append(t)
    h.append(r); par._p.append(h)


def inline(par, text, size=None, color=None):
    pos = 0
    for m in TOKEN.finditer(text):
        if m.start() > pos:
            run = par.add_run(unescape(text[pos:m.start()]))
            run.font.size, run.font.color.rgb = size, color
        if m.group(1):
            run = par.add_run(unescape(m.group(1))); run.bold = True; run.font.size, run.font.color.rgb = size, color
        elif m.group(2):
            run = par.add_run(unescape(m.group(2))); run.italic = True; run.font.size, run.font.color.rgb = size, color or GREY
        else:
            link(par, unescape(m.group(3)), m.group(4))
        pos = m.end()
    if pos < len(text):
        run = par.add_run(unescape(text[pos:])); run.font.size, run.font.color.rgb = size, color


def photo(url):
    r = httpx.get(url, headers={'User-Agent': 'TripPlannerWorkflow/2.0 (local preview)'}, verify=SSL, timeout=30, follow_redirects=True)
    r.raise_for_status()
    img = Image.open(BytesIO(r.content)).convert('RGB')
    w, h = img.size
    target = 16 / 9   # crop to a cinematic band so every page looks alike
    if w / h < target:
        nh = int(w / target); top = (h - nh) // 2; img = img.crop((0, top, w, top + nh))
    buf = BytesIO(); img.save(buf, 'JPEG', quality=88); buf.seek(0)
    return buf


def build(md, out):
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Inches(0.9); sec.top_margin = sec.bottom_margin = Inches(0.8)
    st = doc.styles['Normal']; st.font.name = 'Calibri'; st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn('w:eastAsia'), 'Microsoft YaHei')
    for name, size, color in (('Title', 30, TEAL), ('Heading 1', 18, TEAL), ('Heading 2', 13, CORAL)):
        s = doc.styles[name]; s.font.size = Pt(size); s.font.color.rgb = color; s.font.name = 'Calibri'; s.font.bold = True
    lines = md.splitlines()
    i, first_h2, day_count = 0, True, 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line:
            i += 1; continue
        if line.startswith('# '):
            p = doc.add_paragraph(unescape(line[2:]), style='Title')
        elif line.startswith('## '):
            text = unescape(line[3:])
            if text.startswith('Day ') or text in ('Practical tips', 'Sources', 'Trip at a glance'):
                if not first_h2:
                    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            first_h2 = False
            doc.add_heading(text, level=1)
        elif line.startswith('### '):
            doc.add_heading(unescape(line[4:]), level=2)
        elif line.startswith('!['):
            m = re.match(r'!\[[^\]]*\]\((\S+)\)', line)
            try:
                doc.add_picture(photo(m.group(1)), width=Inches(6.7))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            except Exception as e:   # keep going without the picture
                print('photo skipped', m.group(1), e)
        elif line.startswith('*Photo:'):
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            inline(p, line, size=Pt(7.5), color=GREY)
        elif line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                cells = [unescape(c.strip()) for c in lines[i].strip().strip('|').split('|')]
                if not set(''.join(cells)) <= set('-: '):
                    rows.append(cells)
                i += 1
            t = doc.add_table(rows=len(rows), cols=len(rows[0])); t.style = 'Table Grid'; t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    cell = t.cell(r, c); cell.text = ''
                    run = cell.paragraphs[0].add_run(val); run.font.size = Pt(9)
                    if r == 0:
                        run.bold = True; run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF); shade(cell, '0E5E6F')
                    elif r % 2 == 0:
                        shade(cell, 'EEF5F6')
            continue
        elif line.startswith('- '):
            p = doc.add_paragraph(style='List Bullet'); inline(p, line[2:])
            while i + 1 < len(lines) and lines[i + 1].startswith('  '):
                i += 1; q = doc.add_paragraph(); q.paragraph_format.left_indent = Inches(0.25); inline(q, lines[i].strip(), size=Pt(9))
        elif re.match(r'\d+\. ', line):
            p = doc.add_paragraph(); inline(p, line, size=Pt(8.5))
            p.paragraph_format.space_after = Pt(1)
        else:
            p = doc.add_paragraph(); inline(p, line)
            if line.startswith('*') and not line.startswith('**'):
                p.runs and setattr(p.runs[0].font, 'size', Pt(12))
        i += 1
    doc.save(out)


if __name__ == '__main__':
    case = Path(sys.argv[1])
    build((case / 'guide.md').read_text(encoding='utf-8'), sys.argv[2])
    print('wrote', sys.argv[2])
