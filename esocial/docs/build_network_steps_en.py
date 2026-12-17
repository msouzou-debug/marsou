"""Builds the next-steps document for Marketing, in English: what the administrator of each network account does so
eSocial can read its statistics without files (phase 2a). Meta, LinkedIn, TikTok and X in one document.

    python docs/build_network_steps_en.py docs/brand_assets docs/eSocial_Network_Access_Steps.docx

Written from web searches of 15/12/2026. The networks' own developer sites could not be opened from the build
session, so the document marks what is unconfirmed and tells the reader where to stop and ask.
"""
import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

BRAND, OUT = sys.argv[1], sys.argv[2]
sys.path.insert(0, BRAND)
from word_brand import BLUE_DEEP, TEXT, apply_brand  # noqa: E402

doc = Document()
apply_brand(doc, base_size=10.5)
for sn in ("Normal", "Heading 1", "Heading 2"):
    st = doc.styles[sn]
    st.font.name = "Arial"
    rpr = st.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), "Arial")
sec = doc.sections[0]
sec.left_margin = sec.right_margin = Cm(2.3)
sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(1.8)
sec.header.paragraphs[0].add_run().add_picture(os.path.join(BRAND, "logo", "okypy_logo_full.png"), width=Inches(1.1))
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
fr = fp.add_run("eSocial: statistics access for Meta, LinkedIn, TikTok and X · 17/12/2026   ")
fr.font.size, fr.font.color.rgb = Pt(8), TEXT
pg = fp.add_run()
pg.font.size = Pt(8)
for t in ("begin", "instr", "end"):
    el = OxmlElement("w:instrText" if t == "instr" else "w:fldChar")
    if t == "instr":
        el.set(qn("xml:space"), "preserve")
        el.text = "PAGE"
    else:
        el.set(qn("w:fldCharType"), t)
    pg._r.append(el)


def run(p, text, bold=False, size=None, color=None):
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = color
    lg = OxmlElement("w:lang")
    lg.set(qn("w:val"), "en-GB")
    r._r.get_or_add_rPr().append(lg)
    return r


def P(text, after=6):
    p = doc.add_paragraph()
    run(p, text)
    p.paragraph_format.space_after = Pt(after)
    return p


def LINE(label, text):
    p = doc.add_paragraph()
    run(p, label + " ", bold=True)
    run(p, text)
    p.paragraph_format.space_after = Pt(3)


def shade(cell, fill):
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(sh)


def TABLE(headers, rows, widths, size=9.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style, t.alignment, t.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        run(c.paragraphs[0], h, bold=True, size=size, color=RGBColor(255, 255, 255))
        shade(c, "1B75BB")
    hdr = OxmlElement("w:tblHeader")
    hdr.set(qn("w:val"), "true")
    t.rows[0]._tr.get_or_add_trPr().append(hdr)
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run(cells[i].paragraphs[0], v, size=size)
            if ri % 2 == 1:
                shade(cells[i], "F3F4F5")
    for i, w in enumerate(widths):  # set on the grid as well: Word and LibreOffice read different places
        t.columns[i].width = Cm(w)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)




def H(text):
    run(doc.add_heading(level=1), text)


def STEPS(items):
    for i, t in enumerate(items, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(0.8), Cm(-0.8)
        p.paragraph_format.space_after = Pt(5)
        run(p, f"{i}.  {t}")



run(doc.add_paragraph(), "eSocial: opening statistics access on Meta, LinkedIn, TikTok and X", bold=True, size=16, color=BLUE_DEEP)
LINE("To:", "Marinos Shaxiates, Head of Marketing")
LINE("Cc:", "Panagiotis Demosthenous, Strategic Planning and Marketing Unit")
LINE("From:", "Marios Souzou, Finance Directorate")
LINE("Date:", "15 December 2026")
doc.add_paragraph()

P("For eSocial to collect statistics every night without anyone exporting files, each network needs one request from the Organisation. The person who administers the account makes it. Meta takes about half an hour and gives a key on the spot. LinkedIn and TikTok review an application and may take weeks, so they are worth starting now. X asks for a payment method.")
P("eSocial uses every access here only to read: statistics and, for Meta, public comments. It does not publish, read private messages or change anything on an account. One Meta permission, instagram_manage_comments, would technically also allow replying to Instagram comments, because Meta does not offer it for reading alone; eSocial does not use it to reply. Each access can be withdrawn at any time from the place where it was granted.")

H("The four networks at a glance")
TABLE(["Network", "Cost", "Who does it", "Waiting", "What you give us"], [
    ["Facebook and Instagram (Meta)", "Free", "Administrator of the SHSO Meta Business account", "None, unless Meta asks for business verification", "App ID, and the access key by a safe route"],
    ["LinkedIn", "Free", "Administrator of the SHSO LinkedIn page", "LinkedIn approval. No deadline given.", "Client ID, and the Client secret by a safe route"],
    ["TikTok", "Free", "Whoever holds the @okypycy account", "TikTok reviews the app", "Client key, and the Client secret by a safe route"],
    ["X", "Pay per use. Estimate: about 3 dollars a month.", "Whoever holds @okypycy, with an Organisation card", "No approval. Needs a payment method.", "The app's keys, by a safe route"]], [3.0, 2.8, 3.9, 3.5, 3.2])

H("Meta: Facebook and Instagram")
P("Before you start: you need full control of the SHSO Meta Business account, and the Instagram account @okypy.cy must be a professional account linked to the Facebook page. Both are almost certainly true already, since you export reports from there.")
run(doc.add_heading(level=2), "Create an app for eSocial")
P("Meta gives access only to an \"app\". Here the app is just a named record. Nothing is installed.")
STEPS(["Open developers.facebook.com and sign in with the account you use to manage Meta Business.",
       "Click \"My Apps\", then \"Create App\".",
       "Name it \"eSocial SHSO\" and give your own e-mail as the contact.",
       "When asked for the use case, choose \"Other\", and for the type choose \"Business\".",
       "Under \"Business portfolio\" choose the SHSO account and finish.",
       "On the app's page, under \"App settings\" > \"Basic\", note the App ID. We do not need the App secret."])
run(doc.add_heading(level=2), "Create a system user")
P("A system user is an account for programs, not for a person. The key then does not depend on your personal account and keeps working if you change your password.")
STEPS(["Open business.facebook.com/settings.",
       "In the left menu: \"Users\" > \"System users\" > \"Add\".",
       "Name it \"eSocial\" with the role \"Employee\". That role is enough for reading."])
run(doc.add_heading(level=2), "Give it access to the page and the Instagram account")
STEPS(["Select the user \"eSocial\" and click \"Assign assets\".",
       "On the \"Pages\" tab choose the SHSO page and switch on only the performance view (\"View Page performance\" or \"Insights\").",
       "On the \"Instagram accounts\" tab choose @okypy.cy and again switch on only the performance view.",
       "On the \"Apps\" tab choose the app \"eSocial SHSO\".",
       "Save."])
run(doc.add_heading(level=2), "Issue the key")
STEPS(["With the user \"eSocial\" selected, click \"Generate new token\".",
       "Choose the app \"eSocial SHSO\".",
       "For the expiry choose \"Never\", so the key does not need renewing every two months.",
       "For permissions choose only these: pages_show_list, pages_read_engagement, read_insights, instagram_basic, instagram_manage_insights and, so that public comments reach the eSocial inbox, pages_read_user_content and instagram_manage_comments.",
       "Click \"Generate token\". The key is shown once. Copy it into a text file on your computer."])
P("Three things mean stop and tell us before going further. Meta asks for business verification. A permission, usually instagram_manage_insights or instagram_manage_comments, is locked or asks for App Review. Or the app cannot be selected for the system user. An app that reads only its owner's accounts should not need a review, but we have not been able to confirm that.")

H("LinkedIn")
P("LinkedIn gives page statistics through its \"Community Management API\". It is free but needs an application. Approval starts at a development tier limited to 500 calls a day. One page read once a night uses a handful, so the higher tier is not needed.")
STEPS(["Open linkedin.com/developers and sign in with an account that is a super admin of the SHSO page.",
       "Click \"Create app\". Name it \"eSocial SHSO\". Under \"LinkedIn Page\" choose the Organisation's page. Upload the logo.",
       "The app must be new, with no other product on it. LinkedIn accepts the development-tier request only on such an app.",
       "On the \"Settings\" tab click \"Verify\" next to the page and confirm as its administrator.",
       "On the \"Products\" tab find \"Community Management API\" and click \"Request access\".",
       "Fill in the form. For the use, say that the Organisation reads the statistics of its own page for internal reports, with an internal tool and no third parties. Give a work e-mail and www.shso.org.cy.",
       "When approval arrives, note the Client ID and the Client secret from the \"Auth\" tab."])
P("LinkedIn allows twelve months from approval to finish the connection. If the application is rejected, do not submit a second one before telling us. Third-party guides say a rejection is final for that app and a new app is needed.")

H("TikTok")
P("TikTok gives an app the figures of the account that authorises it: followers, and for each video the views, likes, comments and shares. It does not give the day-by-day series found in the Overview export, so views will be counted per video.")
STEPS(["Open developers.tiktok.com and sign in with the @okypycy account.",
       "Click \"Manage apps\", then \"Connect an app\". Name it \"eSocial SHSO\" and pick the category closest to a health or public body.",
       "Add the products \"Login Kit\" and \"Display API\".",
       "For scopes choose only: user.info.basic, user.info.stats, video.list.",
       "The form asks for a website address, a privacy policy and terms of use. Give the matching pages of www.shso.org.cy.",
       "The \"Redirect URI\" field needs the address of eSocial. Leave it for last and ask us what to enter.",
       "Click \"Submit for review\". Describe the use as for LinkedIn: an internal reporting tool for the Organisation's own account.",
       "When approved, note the Client key and the Client secret."])
P("If the account is a personal one and not a business account, tell us before you start. It changes which figures TikTok provides.")

H("X")
P("X asks for payment, not approval. Since February 2026 it charges per use. Reading one of your own posts costs about 0.001 dollars. If eSocial reads the hundred latest posts every night, the cost comes to about 3 dollars a month (100 posts on 30 days). These prices come from third-party guides and need checking on X's own price page before a card is entered.")
STEPS(["Open developer.x.com and sign in with the @okypycy account.",
       "Create a developer account. For the use, say that the Organisation reads the statistics of its own posts for internal reports.",
       "Open the pricing page and confirm the pay-per-use rates. If they differ a lot from the above, stop and tell us.",
       "Add an Organisation payment method and set a monthly spend cap. We suggest 20 dollars, so a mistake cannot become a bill.",
       "Create a \"Project\" and inside it an app named \"eSocial SHSO\".",
       "Set the app's permissions to \"Read\" only.",
       "On the \"Keys and tokens\" tab create the keys: API key and secret, Bearer token, Access token and secret."])
P("A card payment by the Organisation may need a spending approval. Marios Souzou can help with that on the Finance side.")

H("Keys are not sent by e-mail")
P("Anything called a \"secret\", \"token\" or \"key\" works like a password. Hand it to Marios Souzou in person or by a route you agree with him. He enters it in eSocial himself, where it is stored encrypted and never shown again. App ID, Client ID and Client key are not secret and can go by e-mail.")

H("What we have not confirmed")
P("These steps were written from public documentation and 2026 guides, without opening the networks' administration pages ourselves. Menu names change and may differ slightly from what is written here. If a network asks for something not mentioned, such as documents of the Organisation, a demonstration video or a charge we did not expect, stop and tell us before going on.")

doc.core_properties.title = "eSocial: opening statistics access on Meta, LinkedIn, TikTok and X"
doc.core_properties.author = "SHSO, Finance Directorate"
doc.save(OUT)
print("saved", OUT)
