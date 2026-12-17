from io import BytesIO
from html import escape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph


def render_pdf(data):
    out = BytesIO()
    doc = SimpleDocTemplate(
        out, pagesize=A4, title="Cloud Nexus assessment", leftMargin=48, rightMargin=48
    )
    rows = []

    def line(value, size=11, bold=False):
        text = escape(str(value or "—")).replace("\n", "<br/>")
        rows.append(
            Paragraph(
                text,
                ParagraphStyle(
                    "text",
                    fontName="Helvetica-Bold" if bold else "Helvetica",
                    fontSize=size,
                    leading=size * 1.4,
                    textColor="#163357" if bold else "#344961",
                    spaceAfter=7,
                    spaceBefore=7 if bold else 0,
                ),
            )
        )

    def header(c, d):
        c.setFillColorRGB(0.1, 0.34, 0.55)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(48, 800, "CLOUD NEXUS    /    INTERVIEW ASSESSMENT")
        c.drawRightString(547, 800, "CONFIDENTIAL")
        c.drawRightString(547, 32, f"Page {d.page}")

    r = data["report"]
    line(data["candidate"], 22, True)
    line(data["role"] + "   /   " + data["final_status"].replace("_", " ").title())
    line(
        "Overall score   "
        + str(r["overall_score"] if r["overall_score"] is not None else "Unscored"),
        16,
        True,
    )
    line(r["summary"])
    for key, value in r["skill_assessment"]["scores"].items():
        line(
            key.replace("_", " ").title()
            + "   "
            + str(value if value is not None else "Insufficient evidence")
        )
    for field in ("strengths", "weaknesses", "recommendation", "hr_comments"):
        line("HR comments" if field == "hr_comments" else field.replace("_", " ").title(), 12, True)
        value = r[field]
        line("\n".join(value) if isinstance(value, list) else value)
    line("Transcript and evidence", 16, True)
    for i, t in enumerate(data["transcript"], 1):
        line(f'{i}. {t["question"]}', 12, True)
        line(t["answer"])
        line(f'Score: {t["score"]}   /   Confidence: {t["confidence"]}')
        evidence = t["evidence"] or {}
        if evidence.get("reasoning"):
            line(evidence["reasoning"])
        for quote in evidence.get("quotes", []):
            line("“" + quote + "”")
    doc.build(rows, onFirstPage=header, onLaterPages=header)
    out.seek(0)
    return out
