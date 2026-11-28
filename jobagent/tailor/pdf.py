"""One-page, single-column, ATS-friendly PDF (selectable text, standard fonts) via reportlab.
Links are real PDF link annotations AND the visible text keeps the URL/label, so both humans and parsers get them."""
import copy
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .builder import trim_once

MARGIN_X = 14 * mm
W = A4[0] - 2 * MARGIN_X
FONT_SIZES = [9.5, 9.0, 8.5, 8.2]
LINK_COLOR = "#0b3d91"


def _styles(fs: float) -> dict:
    lead = fs * 1.22
    return {
        "name": ParagraphStyle("name", fontName="Helvetica-Bold", fontSize=18, leading=21, alignment=TA_CENTER),
        "tag": ParagraphStyle("tag", fontName="Helvetica-Bold", fontSize=fs, leading=lead, alignment=TA_CENTER),
        "contact": ParagraphStyle("contact", fontName="Helvetica", fontSize=fs - 0.5, leading=lead, alignment=TA_CENTER),
        "sec": ParagraphStyle("sec", fontName="Helvetica-Bold", fontSize=fs + 0.5, leading=(fs + 0.5) * 1.2,
                              spaceBefore=fs * 0.55, spaceAfter=1),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=fs, leading=lead),
        "date": ParagraphStyle("date", fontName="Helvetica", fontSize=fs, leading=lead, alignment=TA_RIGHT),
        "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=fs, leading=lead, leftIndent=9, bulletIndent=1),
    }


def _short_url(u: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", u).rstrip("/")


def _a(url: str, text: str) -> str:
    """Escaped link markup. `text` is plain (it gets escaped here)."""
    return f'<link href="{escape(url, {chr(34): "&quot;"})}" color="{LINK_COLOR}">{escape(text)}</link>'


def _section(title: str, st: dict) -> list:
    return [Paragraph(escape(title), st["sec"]),
            HRFlowable(width="100%", thickness=0.6, color=colors.black, spaceBefore=0, spaceAfter=2)]


def _head(left_markup: str, right: str | None, st: dict):
    left_p = Paragraph(left_markup, st["body"])
    if not right:
        return left_p
    t = Table([[left_p, Paragraph(escape(right), st["date"])]], colWidths=[W - 34 * mm, 34 * mm])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _heading_markup(ent: dict, links: dict) -> str:
    text = escape(ent["heading"])
    doi = links.get("doi")
    if doi and "DOI " in ent["heading"]:
        text = re.sub(r"DOI ([^\s)]+)", lambda m: _a(doi, m.group(0)), text)
    url = (links.get("projects") or {}).get(ent.get("key"))
    if url:
        text += " | " + _a(url, "GitHub")
    return f"<b>{text}</b>"


def _bullet_markup(b: dict, links: dict) -> str:
    text = escape(b["text"])
    key, word = b.get("link"), b.get("link_text")      # link hints come from the profile (resume_bullets)
    if key and word and links.get(key) and escape(word) in text:
        text = text.replace(escape(word), _a(links[key], word), 1)
    return text


def _contact_lines(h: dict, links: dict) -> list[str]:
    line1 = " | ".join([escape(h["location"]), _a(links.get("email", "mailto:" + h["email"]), h["email"]), escape(h["phone"])])
    parts = []
    if links.get("linkedin"):
        parts.append("LinkedIn: " + _a(links["linkedin"], _short_url(links["linkedin"])))
    if links.get("github"):
        parts.append("GitHub: " + _a(links["github"], _short_url(links["github"])))
    if links.get("leetcode"):
        parts.append(_a(links["leetcode"], "LeetCode"))
    if links.get("certifications"):
        parts.append(_a(links["certifications"], "Certifications"))
    return [line1] + ([" | ".join(parts)] if parts else [])


def _story(r: dict, fs: float) -> list:
    st = _styles(fs)
    h = r["header"]
    links = r.get("links") or {}
    story = [Paragraph(escape(h["name"]), st["name"]), Paragraph(escape(h["tagline"]), st["tag"])]
    story += [Paragraph(line, st["contact"]) for line in _contact_lines(h, links)]
    story += _section("SUMMARY", st) + [Paragraph(escape(r["summary"]), st["body"])]
    story += _section("EDUCATION", st) + [Paragraph(escape(e), st["body"]) for e in r["education"]]
    for sec in r["sections"]:
        story += _section(sec["title"], st)
        for ent in sec["entries"]:
            if ent.get("heading"):
                story.append(_head(_heading_markup(ent, links), ent.get("dates"), st))
            for b in ent["bullets"]:
                story.append(Paragraph(_bullet_markup(b, links), st["bullet"], bulletText="•"))
            story.append(Spacer(1, fs * 0.25))
    story += _section("SKILLS", st)
    for label, items in r["skills"]:
        story.append(Paragraph(f"<b>{escape(label)}:</b> {escape(', '.join(items))}", st["body"]))
    return story


def page_count(path: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", Path(path).read_bytes()))


def render_pdf(r: dict, path: Path, fs: float) -> int:
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=MARGIN_X, rightMargin=MARGIN_X,
                            topMargin=11 * mm, bottomMargin=10 * mm,
                            title=f"{r['header']['name']} - Resume", author=r["header"]["name"])
    doc.build(_story(r, fs))
    return page_count(path)


def fit_and_render(resume: dict, path: Path):
    """Shrinks font, then drops the lowest-priority bullets, until the resume fits one page.
    Returns (final_resume, pages, font_size, bullets_trimmed)."""
    r = copy.deepcopy(resume)
    trimmed = 0
    pages = 0
    while True:
        for fs in FONT_SIZES:
            pages = render_pdf(r, path, fs)
            if pages == 1:
                return r, pages, fs, trimmed
        if not trim_once(r):
            return r, pages, FONT_SIZES[-1], trimmed
        trimmed += 1
