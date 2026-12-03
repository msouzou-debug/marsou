"""OKYπY / SHSO brand helpers for python-docx.

    from word_brand import apply_brand, add_logo_header
    doc = Document(); apply_brand(doc); add_logo_header(doc)

Colours are RGBColor. Logo path is relative to this assets dir.
"""
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

GREEN     = RGBColor(0x8B, 0xC5, 0x3F)
BLUE      = RGBColor(0x06, 0x9F, 0xEC)
BLUE_DEEP = RGBColor(0x1B, 0x75, 0xBB)
TEXT      = RGBColor(0x58, 0x59, 0x5B)

FONT_NAME = "Lato"      # readers without Lato see Arial; set style fallback if needed
FALLBACK  = "Arial"

def apply_brand(doc, base_size=11):
    """Set the Normal style to brand font/colour and heading colours."""
    normal = doc.styles["Normal"]
    normal.font.name = FONT_NAME
    normal.font.size = Pt(base_size)
    normal.font.color.rgb = TEXT
    for i, colour in ((1, BLUE_DEEP), (2, BLUE_DEEP), (3, BLUE)):
        try:
            h = doc.styles[f"Heading {i}"]
            h.font.name = FONT_NAME
            h.font.color.rgb = colour
            h.font.bold = True
        except KeyError:
            pass

def add_logo_header(doc, path="logo/okypy_logo_full.png", width_in=1.6):
    """Put the logo top-left in the document header."""
    section = doc.sections[0]
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = p.add_run()
    run.add_picture(path, width=Inches(width_in))

def add_title_rule(doc, title_el, title_en=None):
    """Bilingual title with a blue rule underneath (as a bottom border paragraph)."""
    p = doc.add_paragraph()
    r = p.add_run(title_el); r.bold = True; r.font.size = Pt(18); r.font.color.rgb = BLUE_DEEP
    if title_en:
        p2 = doc.add_paragraph()
        r2 = p2.add_run(title_en); r2.font.size = Pt(12); r2.font.color.rgb = TEXT
    _bottom_border(doc.add_paragraph())

def _bottom_border(paragraph):
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    pPr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single'); bottom.set(qn('w:sz'), '12')
    bottom.set(qn('w:space'), '1'); bottom.set(qn('w:color'), '069FEC')
    pbdr.append(bottom); pPr.append(pbdr)
