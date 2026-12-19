"""Create the reader-facing Word guide from this workflow run and verified notes."""
import json
from pathlib import Path
from io import BytesIO
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'Macau-Zhuhai-AI-Longevity-7-13-Dec-2026.docx'
SUMMIT = 'https://www.usj.edu.mo/en/event/2nd-summit-of-the-alliance-for-rd-on-health-science-and-technology-for-longevity-between-china-and-portuguese-speaking-countries-rd-exchange/'
LIGHT = 'https://lum.macaotourism.gov.mo/'
SCIENCE = 'https://www.msc.org.mo/en/article-detail/9/open-time'
db = json.loads((ROOT/'candidate-database.json').read_text(encoding='utf-8'))
report = json.loads((ROOT/'quality-report.json').read_text(encoding='utf-8'))

def download(row):
    try:
        req=urllib.request.Request(row['url'],headers={'User-Agent':'Mozilla/5.0'})
        data=urllib.request.urlopen(req,timeout=25).read(12_000_000)
        im=Image.open(BytesIO(data)).convert('RGB')
        im.thumbnail((1500,950))
        dst=ROOT/'private-cache'/f"{row['candidate_id']}.jpg"
        dst.parent.mkdir(exist_ok=True)
        im.save(dst,quality=88)
        return row['candidate_id'], dst
    except Exception as e:
        print('Photo unavailable:',row['candidate_id'],type(e).__name__)
        return row['candidate_id'],None

photos=dict(ThreadPoolExecutor(max_workers=3).map(download,report['image_checks']))
doc=Document()
sec=doc.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Inches(1)
for style in doc.styles:
    if style.type in (1,2):
        style.font.name='Times New Roman'
        style.font.color.rgb=RGBColor(0,0,0)
        if style.element.rPr is not None:
            for n in style.element.rPr.xpath('./w:rFonts'):
                for k in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):
                    n.attrib.pop(qn('w:'+k),None)
normal=doc.styles['Normal'];normal.font.size=Pt(12)
normal.paragraph_format.line_spacing=1.1
normal.paragraph_format.space_after=Pt(6)
for name,size in [('Title',19),('Heading 1',15),('Heading 2',13)]:
    doc.styles[name].font.size=Pt(size)
    doc.styles[name].paragraph_format.keep_with_next=True
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'),'nil')
doc.styles['Caption'].font.size=Pt(10)
doc.styles['Caption'].font.italic=True
doc.core_properties.title='Macau and Zhuhai trip guide'
doc.core_properties.subject='AI, longevity and a relaxed week, 7–13 December 2026'
doc.core_properties.author=''

def p(text,style=None): return doc.add_paragraph(text,style)
def link(text,url,paragraph=None):
    para=paragraph if paragraph is not None else doc.add_paragraph()
    h=OxmlElement('w:hyperlink')
    h.set(qn('r:id'),para.part.relate_to(url,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',is_external=True))
    r=OxmlElement('w:r');pr=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'205B72');pr.append(color)
    u=OxmlElement('w:u');u.set(qn('w:val'),'single');pr.append(u);r.append(pr)
    t=OxmlElement('w:t');t.text=text;r.append(t);h.append(r);para._p.append(h)
    return para
def photo(cid,caption):
    if photos.get(cid):
        pp=doc.add_paragraph();pp.paragraph_format.keep_with_next=True
        pp.add_run().add_picture(str(photos[cid]),width=Inches(5.6))
        p(caption,'Caption')
def source(cid):
    c=next(c for c in db if c['id']==cid)
    link('Visitor information: '+c['name'],c['source_url'])
def heading(title):doc.add_heading(title,1)
def day(title,text):
    doc.add_heading(title,2);p(text)
def page():doc.add_page_break()

p('Macau and Zhuhai trip guide','Title')
p('7–13 December 2026\nAI, longevity, local food and time to wander')
p('Start with people working on longevity in Macau, spend a couple of days exploring science and the city, then cross to Zhuhai for a quieter coastal finish. Keep the summit as the anchor and let the sightseeing stay flexible.')
heading('The week at a glance')
table=doc.add_table(rows=1,cols=3);table.autofit=False
for c,w in zip(table.columns,[1.0,1.0,4.5]):c.width=Inches(w)
for c,t in zip(table.rows[0].cells,['Date','Base','Main plan']):c.text=t
overview=[('Mon 7','Macau','USJ longevity summit; easy evening'),('Tue 8','Macau','Taipa and old streets; Light Up Macao at night'),('Wed 9','Macau','Senado Square and Macao Science Center'),('Thu 10','Zhuhai','Border transfer; Fisher Girl and waterfront'),('Fri 11','Zhuhai','Museum, Opera House exterior and a short coastal walk'),('Sat 12','Zhuhai','Shijing Mountain; afternoon free'),('Sun 13','Zhuhai','One optional outing; farewell meal and departure')]
for row in overview:
    cells=table.add_row().cells
    for c,t in zip(cells,row):c.text=t
for ri,row in enumerate(table.rows):
    pr=row._tr.get_or_add_trPr();cant=OxmlElement('w:cantSplit');pr.append(cant)
    if ri==0:
        rep=OxmlElement('w:tblHeader');pr.append(rep)
    for cell in row.cells:
        for pp in cell.paragraphs:
            pp.paragraph_format.space_after=Pt(4)
            pp.paragraph_format.space_before=Pt(4)
            for r in pp.runs:r.font.size=Pt(11);r.bold=ri==0
        tcpr=cell._tc.get_or_add_tcPr()
        if ri==0:
            sh=OxmlElement('w:shd');sh.set(qn('w:fill'),'E7ECEE');tcpr.append(sh)
        borders=OxmlElement('w:tcBorders')
        for side in ('top','left','bottom','right'):
            b=OxmlElement('w:'+side);b.set(qn('w:val'),'single');b.set(qn('w:sz'),'4');b.set(qn('w:color'),'D9D9D9');borders.append(b)
        tcpr.append(borders)
p('Before booking: reach Macau before 09:00 on Monday if you want the summit from the start. Arrival on Sunday, December 6 adds a night. Otherwise check which afternoon sessions you can attend.')

page();heading('Monday, December 7: longevity first')
p('The strongest match for your interests is the second summit of the China–Portuguese-speaking countries alliance for longevity and health-technology research. It brings together researchers, innovators and institutional leaders.')
p('09:00–18:00, Don Bosco Auditorium, USJ Ilha Verde Campus, Macau. The university lists the event as free and open to the public, with English as the event language.')
link('USJ event details and programme',SUMMIT)
photo('C1','University of Saint Joseph venue reference. This older campus photo does not depict the 2026 summit.')
p('Give this the day if the discussions are useful. At a break, ask which projects are moving beyond the laboratory, how they test outcomes, and whether there is a public talk or demo worth following up. You do not need to attend as a professional to be curious.')
p('Afterward, have an easy dinner. The workflow offers the Ruins of Saint Paul’s at 13:00 as a sightseeing alternative, but that conflicts with staying for the summit afternoon. Choose the summit; save the ruins for another day if you want them.')
p('Check the latest programme and any registration instructions before leaving. Public admission does not confirm a reserved seat; no booking has been made.')

page();heading('Tuesday, December 8: streets and light')
p('Use the daytime for Macau at a slower pace: Rua da Felicidade for old façades and snack stops, then Taipa Village for a leisurely lunch and a wander through the lanes. Keep a long break before the evening rather than filling every hour.')
p('Around 19:00, head out for Light Up Macao. The festival runs from December 5, 2026 to January 10, 2027, with installations lit nightly from 18:00 to 22:00. Choose a single zone or a short route; there is no need to see everything.')
link('Festival map, programme and reservations',LIGHT)
photo('C2','Historical light-festival reference at the Science Center, described by the search source as 2023. The 2026 installations may differ.')
p('The general light displays are free. Selected workshops and extended experiences require advance reservations; check the official programme for a session that fits. Do not assume a workshop is available as a walk-in.')
source('C6')
source('C7')

page();heading('Wednesday, December 9: a science afternoon')
p('Start around Senado Square, with breakfast and time in the surrounding streets. If you skipped the ruins on Monday, make them an optional extension of this morning rather than another fixed appointment.')
photo('C5','Ruins of Saint Paul’s, landmark reference photo. Optional on Wednesday morning.')
p('Spend the afternoon at Macao Science Center. The current official hours are 10:00–18:00, with ticket sales ending 30 minutes before closing. It normally closes on Thursdays, so Wednesday is the better slot.')
link('Science Center opening hours',SCIENCE)
p('Treat this as hands-on science and technology, with the current gallery programme deciding what you see. An AI-specific exhibition or talk has not been confirmed for your visit. Keep the evening free for dinner, reading or another short walk.')
source('C4')

page();heading('Thursday to Sunday: the Zhuhai stretch')
day('Thursday, December 10: cross and settle in','Reserve the morning for check-out, the Macau–Zhuhai border crossing and luggage. The workflow allows 09:00–12:30 as a planning estimate, not a guaranteed journey time. Once settled, take a short waterfront walk around the Fisher Girl. Add the Opera House exterior only if you feel like going farther.')
day('Friday, December 11: museum and coast','Visit Zhuhai Museum, then choose a manageable section of Lovers’ Road rather than trying to cover the whole waterfront. If you saved the Opera House for today, pair it with that coastal outing. Keep the rest of the day open for a café or a long meal.')
day('Saturday, December 12: views, then nothing urgent','Make Shijing Mountain the main outing, weather and energy permitting. Leave the afternoon free. Hengqin is an alternative day out for its restaurants and waterfront; it is not an automatic addition to a central-Zhuhai route.')
day('Sunday, December 13: one last outing','Choose Jintai Temple or Meixi Archways if your departure time allows. These are alternatives rather than a tightly timed pair. Confirm the journey from your hotel, then leave enough room for lunch, luggage and onward travel. A waterfront morning is the easier fallback.')
heading('Visitor information')
for cid in ['C8','C9','C10','C11','C12','C13','C14','C15']:source(cid)

page();heading('Make the week easy')
p('Accommodation: a Macau peninsula base for the first three nights reduces travel for the summit and city visits. Move once to a central Zhuhai base on Thursday for the remaining three nights. Add Sunday night in Macau if you need to arrive the day before the summit. Hotel prices and availability have not been checked.')
p('Getting around: confirm your entry documents for both Macau and mainland China before booking. The route assumes you can cross between them. The workflow uses generic travel gaps; check actual distances before pairing outlying places such as Jintai Temple, Meixi Archways and Hengqin.')
p('AI events: AIE ran December 3–5 and is outside this trip. No other standalone AI conference was verified well enough to recommend booking during December 7–13. The confirmed longevity summit is the main interest-led event; the Science Center and light festival provide a different kind of technology experience.')
link('AIE organiser and event dates','https://www.aie-expo.com/en')
p('Daily pace: aim for one main activity and one optional extra. The detailed workflow draft contains 15 stops. Its fixed target is 20, so it labels coverage partial; the shorter plan leaves time for the relaxed pace requested.')
p('This guide incorporates practical corrections to the workflow timetable: Monday is reserved for the full summit if desired, the ruins move to an optional Wednesday visit, and the outlying Zhuhai trips become alternatives. The linked source report preserves the original workflow output.')
p('Prepared December 6, 2026 from a live-search workflow run, with its model steps supplied by the assistant and selected official pages checked separately. Source links support event details and visitor information; attraction opening hours, travel times and availability still need checking where not explicitly confirmed. Photos are labelled references. Nothing is booked.')

foot=sec.footer.paragraphs[0]
foot.alignment=2
r=foot.add_run('7–13 December 2026   ');r.font.size=Pt(9)
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');foot._p.append(field)
doc.save(OUT)
print(OUT)
print('Images embedded:',len(doc.inline_shapes))
print('Hyperlinks:',len(doc.part.rels))
