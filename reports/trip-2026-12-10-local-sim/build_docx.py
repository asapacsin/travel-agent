"""Turn the workflow's guide (workflow-itinerary.md) into the Word file, as the Dify md_to_docx step does.

Local simulation run (run_recorded.py): no photos passed the workflow's own URL check, so photo lines stay links.
"""
import re
from io import BytesIO
from pathlib import Path

from PIL import Image

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'workflow-itinerary.md'
OUT = ROOT / 'Zhuhai-Macau-10-16-Dec-2026-local-sim.docx'
PHOTOS = {'fisher girl': 'fishergirl.jpg', 'senado': 'senado.jpg', "st. paul": 'stpauls.jpg',
          'a-ma': 'ama.jpg', 'museum': 'museum.jpg'}
TOKEN = re.compile(r'\*\*(.+?)\*\*|\*(.+?)\*|\[([^\]]+)\]\(<?([^)>]+)>?\)')


def unescape(text):
    return re.sub(r'\\([\\`*_{}\[\]()#!|>])', r'\1', text)


def link(paragraph, text, url):
    rel = paragraph.part.relate_to(url, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', is_external=True)
    h = OxmlElement('w:hyperlink'); h.set(qn('r:id'), rel)
    r = OxmlElement('w:r'); rpr = OxmlElement('w:rPr')
    for tag, val in (('w:color', '1F5FAD'), ('w:u', 'single')):
        e = OxmlElement(tag); e.set(qn('w:val'), val); rpr.append(e)
    r.append(rpr); t = OxmlElement('w:t'); t.text = text; t.set(qn('xml:space'), 'preserve'); r.append(t)
    h.append(r); paragraph._p.append(h)


def inline(paragraph, text):
    pos = 0
    for m in TOKEN.finditer(text):
        if m.start() > pos:
            paragraph.add_run(unescape(text[pos:m.start()]))
        if m.group(1) is not None:
            paragraph.add_run(unescape(m.group(1))).bold = True
        elif m.group(2) is not None:
            paragraph.add_run(unescape(m.group(2))).italic = True
        else:
            link(paragraph, unescape(m.group(3)), m.group(4))
        pos = m.end()
    if pos < len(text):
        paragraph.add_run(unescape(text[pos:]))


def photo_for(alt):
    low = alt.casefold()
    return next((ROOT / 'photos' / f for k, f in PHOTOS.items() if k in low and (ROOT / 'photos' / f).exists()), None)


doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
doc.styles['Normal'].font.name = 'Calibri'
doc.styles['Normal'].font.size = Pt(11)

note = doc.add_paragraph()
note.add_run('Local simulation of the workflow, run 2026-12-13. ').bold = True
note.add_run('Every node of trip-planner-v5.2 ran in the local Graphon engine on recorded Dec 10 search results '
             '(5 of 12 searches use the nearest recorded query); the model steps were answered by Claude Code, not gpt-4o-mini; '
             'not a Dify run. Below is the workflow\'s own guide, unedited.')
for r in note.runs:
    r.font.color.rgb = RGBColor(0x88, 0x44, 0x00)

for line in SRC.read_text(encoding='utf-8').splitlines():
    s = line.rstrip()
    if not s:
        continue
    if s.startswith('### '):
        doc.add_heading(unescape(s[4:]), level=3)
    elif s.startswith('## '):
        doc.add_heading(unescape(s[3:]), level=2)
    elif s.startswith('# '):
        doc.add_heading(unescape(s[2:]), level=1)
    elif s.startswith('!['):
        m = re.match(r'!\[([^\]]*)\]\(<?([^)>]+)>?\)', s)
        img = photo_for(m.group(1)) if m else None
        if img:
            buf = BytesIO()   # some saved photos are WebP/other formats under a .jpg name; Word needs real JPEG
            im = Image.open(img).convert('RGB'); im.thumbnail((1600, 1200)); im.save(buf, 'JPEG', quality=88); buf.seek(0)
            doc.add_picture(buf, width=Inches(5.5))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif m:
            p = doc.add_paragraph(); link(p, 'Reference photo: ' + unescape(m.group(1)), m.group(2))
    elif s.startswith('- '):
        inline(doc.add_paragraph(style='List Bullet'), s[2:])
    else:
        p = doc.add_paragraph(); inline(p, s)
        if s.startswith('*') and not s.startswith('**'):
            for r in p.runs:
                r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

doc.save(OUT)
print('Wrote', OUT)
