"""The summary of one report as a real A4 PDF, made on the server so it is the same on every phone and in every browser (the page's own "print" only works where a print dialog exists).

It is built from the SAME report detail that the report screen and the print sheet use (`report_detail(report, role)`), so it can show nothing the user may not already see: a patient gets the
analysis only after the doctor has reviewed it, and the doctor's version carries the points to consider instead of the tips. The bytes are made in memory and sent; nothing is written to disk.
"""
import io
from datetime import date, datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
import os
import reportlab

BRAND = colors.HexColor("#164E63")
GREY = colors.HexColor("#475569")
LIGHT = colors.HexColor("#F1F5F9")
RED = colors.HexColor("#B91C1C")

_FONT_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
pdfmetrics.registerFont(TTFont("HW", os.path.join(_FONT_DIR, "Vera.ttf")))
pdfmetrics.registerFont(TTFont("HW-Bold", os.path.join(_FONT_DIR, "VeraBd.ttf")))
pdfmetrics.registerFont(TTFont("HW-Italic", os.path.join(_FONT_DIR, "VeraIt.ttf")))
pdfmetrics.registerFontFamily("HW", normal="HW", bold="HW-Bold", italic="HW-Italic", boldItalic="HW-Bold")
_GLYPHS = pdfmetrics.getFont("HW").face.charToGlyph

CONCERN = {"attention": "Worth a look", "normal": "Looks normal", "neutral": "Note"}
STATUS = {"WITHIN_RANGE": "Normal", "ABOVE_RANGE": "High", "BELOW_RANGE": "Low", "UNKNOWN": "No normal range"}
FOOTER = ("This analysis was written by the computer from the report using fixed rules. It is not a diagnosis and does not replace a doctor. "
          "A doctor must check it before any decision. Compare with the original report.")


def safe(value) -> str:
    """Text for the page: escaped for the PDF's markup, and any character the font has no glyph for (another script) becomes '?' instead of an empty box."""
    text = "" if value is None else str(value)
    text = "".join(ch if (ord(ch) in _GLYPHS or ch in "\n\t") else "?" for ch in text)
    return escape(text)


def num(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return safe(value)
    text = f"{value:,.2f}".rstrip("0").rstrip(".")
    return text or "0"


def fmt_date(value) -> str:
    if isinstance(value, (datetime, date)):
        return value.strftime("%d %b %Y")
    return "-" if not value else safe(value)


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName="HW", fontSize=9, leading=12, alignment=TA_LEFT, textColor=colors.HexColor("#0F172A"))
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=7.5, leading=10, textColor=GREY),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.5, leading=11),
        "cellb": ParagraphStyle("cellb", parent=base, fontName="HW-Bold", fontSize=8.5, leading=11),
        "head": ParagraphStyle("head", parent=base, fontName="HW-Bold", fontSize=9.5, leading=12, textColor=colors.HexColor("#0F172A"), spaceBefore=9, spaceAfter=3),
        "title": ParagraphStyle("title", parent=base, fontName="HW-Bold", fontSize=15, leading=18),
        "kicker": ParagraphStyle("kicker", parent=base, fontName="HW-Bold", fontSize=7.5, textColor=GREY, leading=10),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=10, bulletIndent=0, spaceAfter=1),
    }


def _table(rows, widths, st, header=None, zebra=True):
    data = ([[Paragraph(f"<b>{safe(h)}</b>", st["cell"]) for h in header]] if header else []) + rows
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), LIGHT))
    t.setStyle(TableStyle(style))
    return t


def _group_other(rows):
    groups = []
    for r in rows or []:
        key = f"{r.get('section')}|{r.get('title')}"
        g = next((x for x in groups if x["key"] == key), None)
        if g is None:
            g = {"key": key, "title": r.get("title") or r.get("section"), "rows": []}
            groups.append(g)
        g["rows"].append(r)
    return groups


def build_summary_pdf(report, role: str, short: bool = False) -> bytes:
    """`report` is a ReportDetail. Raises ValueError when the analysis is not visible to this role (the caller refuses before that)."""
    if not report.analysis_visible:
        raise ValueError("The analysis is not visible to this user.")
    st = _styles()
    ins = report.insights or {}
    params = report.parameters or []
    priority, slight, metrics, findings = ins.get("priority") or [], ins.get("slightly_outside") or [], ins.get("metrics") or [], ins.get("key_findings") or []
    tips = ins.get("doctor_suggestions") if role == "DOCTOR" else ins.get("patient_recommendations")
    c = report.counts or {}
    coverage = ins.get("coverage")
    look = lambda x: (not short) or x.get("concern") == "attention"
    W = A4[0] - 30 * mm
    story = []

    head = Table([[Paragraph("<font color='white'><b>HealthWise AI</b></font>", ParagraphStyle("b", parent=st["base"], fontSize=13, leading=16)),
                   Paragraph(f"<font color='white'>{'One-page summary' if short else 'Report analysis'}</font>", ParagraphStyle("r", parent=st["base"], fontSize=9, alignment=2, leading=12))]], colWidths=[W * 0.6, W * 0.4])
    head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), BRAND), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8)]))
    story += [head, Spacer(1, 6)]
    meta = Table([[Paragraph(f"{safe(report.patient_name)} <font size=9 color='#475569'>({safe(report.patient_code)})</font>", st["title"]),
                   Paragraph(f"<b>{safe(report.report_type_label)}</b> - {safe(report.filename)}<br/>Test date: {fmt_date(report.report_date)}<br/>Made: {datetime.now().strftime('%d %b %Y')}", ParagraphStyle("m", parent=st["small"], alignment=2))]],
                 colWidths=[W * 0.58, W * 0.42])
    meta.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEBELOW", (0, 0), (-1, 0), 1.5, colors.HexColor("#0F172A")), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [meta]

    def block(title, *flow):
        story.append(KeepTogether([Paragraph(safe(title).upper(), st["head"]), *flow[:1]]))
        story.extend(flow[1:])

    points = ins.get("summary_points") or [{"text": s.strip()} for s in str(report.ai_summary or "").replace("\n", " ").split(". ") if s.strip()]
    if points:
        flow = []
        for p in points:
            flow.append(Paragraph(safe(p.get("text") if isinstance(p, dict) else p), st["bullet"], bulletText="-"))
            for item in (p.get("items") or []) if isinstance(p, dict) else []:
                flow.append(Paragraph(safe(item), ParagraphStyle("i", parent=st["bullet"], leftIndent=22, bulletIndent=12), bulletText="*"))
        if not report.is_narrative and not short:
            flow.append(Paragraph(f"<b>Normal: {c.get('WITHIN_RANGE', 0)} - Too high: {c.get('ABOVE_RANGE', 0)} - Too low: {c.get('BELOW_RANGE', 0)} - No normal range: {c.get('UNKNOWN', 0)}</b>", st["base"]))
        block("In short", *flow)

    if report.doctor_review_status == "REVIEWED":
        block("Checked by the doctor", Paragraph(f"<b>{safe(report.reviewed_by_name)}</b> - {fmt_date(report.reviewed_at)}", st["base"]),
              Paragraph(safe(report.review_comment or "The doctor looked at the computer analysis and agreed with it."), st["base"]))

    if priority:
        rows = [[Paragraph(f"<b>{safe(e.get('name'))}</b>", st["cell"]), Paragraph(f"<b>{num(e.get('value'))} {safe(e.get('unit'))}</b> ({'high' if e.get('direction') == 'HIGH' else 'low'})", st["cell"]),
                 Paragraph(f"{safe(e.get('range'))} {safe(e.get('unit'))}", st["cell"]), Paragraph(safe(e.get("how_far")), st["cell"])] for e in priority]
        flow = [_table(rows, [W * .27, W * .26, W * .22, W * .25], st, ["Test", "Result", "Normal", "How far outside the range"]),
                Paragraph("Ranked by how far each result is from its printed range.", st["small"])]
        if not short:
            flow += [Paragraph(f"<b>{safe(e.get('name'))}:</b> {safe(e.get('meaning'))}", st["bullet"], bulletText="-") for e in priority if e.get("meaning")]
        block("Look at these first (most important first)", *flow)

    if slight:
        text = "; ".join(f"{safe(e.get('name'))} {num(e.get('value'))} {safe(e.get('unit'))} ({'high' if e.get('direction') == 'HIGH' else 'low'}, normal {safe(e.get('range'))})" for e in slight)
        block(f"{len(slight)} other result{' is' if len(slight) == 1 else 's are'} only slightly outside the range, or minor tests", Paragraph(text + ".", st["base"]))

    shown = [m for m in metrics if look(m)]
    if shown:
        rows = [[Paragraph(safe(m.get("label")), st["cell"]), Paragraph(f"<b>{num(m.get('value'))} {safe(m.get('unit'))}</b>", st["cell"]),
                 Paragraph(safe(m.get("detail") or ("Worth a look" if m.get("concern") == "attention" else "")), st["cell"])] for m in shown]
        block("Numbers worth a look" if short else "Key numbers read from the report", _table(rows, [W * .5, W * .22, W * .28], st))

    if report.is_narrative and [f for f in findings if look(f)]:
        block("What the report says", *[Paragraph(f"<b>[{CONCERN.get(f.get('concern'), 'Note')}]</b> {safe(f.get('text'))}", st["bullet"], bulletText="-") for f in findings if look(f)])

    if not report.is_narrative and not short and params:
        rows = []
        for p in params:
            bold = p.status in ("ABOVE_RANGE", "BELOW_RANGE")
            cell = st["cellb"] if bold else st["cell"]
            note = (p.ai_explanation or {}).get("table_note") if isinstance(p.ai_explanation, dict) else None
            name = safe(p.normalized_name or p.test_name) + (f"<br/><font size=7 color='#475569'>Note: {safe(note)}</font>" if note else "")
            rows.append([Paragraph(name, cell), Paragraph(f"{num(p.value)} {safe(p.unit)}", cell), Paragraph(safe(p.reference_text or "not printed"), cell), Paragraph(STATUS.get(p.status, safe(p.status_label)), cell)])
        block("All test results", _table(rows, [W * .38, W * .2, W * .24, W * .18], st, ["Test", "Result", "Normal range", "Status"]))

    if not short:
        for g in _group_other(ins.get("other_results")):
            rows = [[Paragraph(safe(r.get("name")) + (f" ({safe(r.get('subgroup'))})" if r.get("subgroup") else ""), st["cell"]), Paragraph(f"<b>{safe(r.get('value'))}</b>", st["cell"]),
                     Paragraph(safe(r.get("unit")), st["cell"]), Paragraph(safe(r.get("reference")), st["cell"])] for r in g["rows"]]
            block(f"Other results: {g['title']} (shown as printed, not judged)", _table(rows, [W * .4, W * .2, W * .15, W * .25], st))
        if tips:
            block("Points for the doctor to consider" if role == "DOCTOR" else "General tips", *[Paragraph(safe(t if isinstance(t, str) else t.get("text")), st["bullet"], bulletText="-") for t in tips])

    if coverage and not coverage.get("complete", True):
        story += [Spacer(1, 6), Paragraph(f"<b>{safe(coverage.get('headline') or 'Not the whole report was analysed')}.</b> {safe(coverage.get('message'))}", st["base"])]
    story += [Spacer(1, 8), Paragraph(FOOTER, st["small"])]
    if getattr(report, "disclaimer", None):
        story.append(Paragraph(safe(report.disclaimer), st["small"]))

    out = io.BytesIO()

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFont("HW", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(15 * mm, 9 * mm, "HealthWise AI - AI-assisted summary, to be checked by a doctor. Not a diagnosis.")
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(out, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=16 * mm, title=f"{report.patient_name} - report summary",
                      author="HealthWise AI", subject="AI-assisted summary").build(story, onFirstPage=page, onLaterPages=page)
    return out.getvalue()
