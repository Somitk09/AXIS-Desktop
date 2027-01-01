"""File templates. Every template is filled from the project's registry data
(name, number, MK index, hours, components, recent activity) per your project
template notes.
"""
from datetime import datetime
from xml.sax.saxutils import escape

from workspace.config import WorkspaceError

COMMENT_PREFIX = {  # single-line comment styles for simple code files
    "sh": "#", "js": "//", "ts": "//", "jsx": "//", "tsx": "//", "c": "//", "cpp": "//",
    "h": "//", "hpp": "//", "rs": "//", "go": "//", "java": "//", "ino": "//",
    "yaml": "#", "yml": "#", "toml": "#", "ini": ";", "cfg": "#",
}


def _hours(p):
    return f"{p.hours:g} hours"


def _title(project, label):
    return f"{project.name} - {label.replace('_', ' ')}" if label else project.name


def _fields(project, components):
    return [
        ("Project", project.name),
        ("Project Number", project.number_str),
        ("Index", project.mk_label),
        ("Time Worked On", _hours(project)),
        ("Components", ", ".join(components) if components else "none yet"),
        ("Created", datetime.now().strftime("%Y-%m-%d")),
    ]


# ----------------------------------------------------------- plain text
def text_file(ext, project, label, components):
    title = _title(project, label)
    if ext == "py":
        return (f'"""{title}  (Project {project.number_str}, {project.mk_label})\n\n'
                f'Created by AXIS on {datetime.now():%Y-%m-%d}.\n'
                f'Components: {", ".join(components) if components else "none yet"}\n"""\n\n\n'
                "def main():\n    pass\n\n\n"
                'if __name__ == "__main__":\n    main()\n')
    if ext == "md":
        lines = [f"# {title}", ""]
        lines += [f"- **{k}:** {v}" for k, v in _fields(project, components)]
        lines += ["", "## Objective", "", "", "## Notes", "", "", "## Next Steps", "", ""]
        return "\n".join(lines)
    if ext == "txt":
        lines = [title, "=" * len(title), ""]
        lines += [f"{k}: {v}" for k, v in _fields(project, components)]
        return "\n".join(lines) + "\n\nNotes:\n\n"
    if ext == "html":
        return (f"<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n  <meta charset=\"utf-8\">\n"
                f"  <title>{escape(title)}</title>\n</head>\n<body>\n\n</body>\n</html>\n")
    if ext == "css":
        return f"/* {title} (Project {project.number_str}, {project.mk_label}) */\n"
    if ext == "json":
        return "{}\n"
    if ext == "ino":
        return (f"// {title} (Project {project.number_str}, {project.mk_label})\n\n"
                "void setup() {\n  \n}\n\nvoid loop() {\n  \n}\n")
    if ext in COMMENT_PREFIX:
        c = COMMENT_PREFIX[ext]
        return f"{c} {title} (Project {project.number_str}, {project.mk_label})\n"
    return ""  # obj, stl, csv, ... start empty


# ------------------------------------------------------------------ PDF
def make_pdf(path, project, title, components, activity):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ink, accent, rule = colors.HexColor("#1b2a41"), colors.HexColor("#2f6fdb"), colors.HexColor("#c9d1dc")
    soft = colors.HexColor("#f2f5f9")
    ss = getSampleStyleSheet()
    s_title = ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=26,
                             leading=30, textColor=ink, alignment=0, spaceAfter=2)
    s_sub = ParagraphStyle("s", parent=ss["Normal"], fontSize=11, textColor=accent, spaceAfter=14)
    s_h = ParagraphStyle("h", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=13,
                         textColor=ink, spaceBefore=16, spaceAfter=6)
    s_body = ParagraphStyle("b", parent=ss["Normal"], fontSize=10.5, leading=14, textColor=ink)
    s_label = ParagraphStyle("l", parent=s_body, fontName="Helvetica-Bold", textColor=colors.HexColor("#4a5a70"))
    s_muted = ParagraphStyle("m", parent=s_body, textColor=colors.HexColor("#7a8799"))

    width = letter[0] - 2 * inch

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#7a8799"))
        canvas.drawString(inch, 0.6 * inch, f"AXIS  |  {project.base}")
        canvas.drawRightString(letter[0] - inch, 0.6 * inch, f"Page {doc.page}")
        canvas.restoreState()

    story = [Paragraph(escape(title), s_title), Paragraph("Project Sheet", s_sub)]

    rows = [[Paragraph(escape(k), s_label), Paragraph(escape(v), s_body)] for k, v in _fields(project, components)[:4]]
    rows.append([Paragraph("Created", s_label), Paragraph(datetime.now().strftime("%Y-%m-%d"), s_body)])
    t = Table(rows, colWidths=[1.7 * inch, width - 1.7 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), soft), ("LINEBELOW", (0, 0), (-1, -1), 0.5, rule),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 9), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEABOVE", (0, 0), (-1, 0), 1.2, accent),
    ]))
    story.append(t)

    story.append(Paragraph("Objective", s_h))
    story.append(Paragraph(escape(project.description) if project.description else
                           "Not set yet. Add one with 'project describe &lt;text&gt;'.",
                           s_body if project.description else s_muted))

    story.append(Paragraph("Components List", s_h))
    if components:
        ct = Table([[Paragraph(str(i), s_muted), Paragraph(escape(c), s_body)]
                    for i, c in enumerate(components, 1)], colWidths=[0.5 * inch, width - 0.5 * inch])
        ct.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, rule),
                                ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(ct)
    else:
        story.append(Paragraph("None listed yet. Add with 'project add &lt;component&gt;'.", s_muted))

    story.append(Paragraph("Activity Log", s_h))
    if activity:
        data = [[Paragraph("Date", s_label), Paragraph("Hours", s_label), Paragraph("Entry", s_label)]]
        for ts, hrs, note in activity:
            data.append([Paragraph(escape(ts), s_body), Paragraph(f"{hrs:g}" if hrs else "-", s_body),
                         Paragraph(escape(note), s_body)])
        at = Table(data, colWidths=[1.4 * inch, 0.7 * inch, width - 2.1 * inch], repeatRows=1)
        at.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), soft), ("LINEBELOW", (0, 0), (-1, -1), 0.4, rule),
                                ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(at)
    else:
        story.append(Paragraph("Nothing logged yet.", s_muted))

    nt = Table([[""]] * 7, colWidths=[width], rowHeights=[23] * 7)
    nt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, rule)]))
    story.append(KeepTogether([Paragraph("Notes", s_h), nt]))  # heading never separated from its lines

    try:
        SimpleDocTemplate(str(path), pagesize=letter, leftMargin=inch, rightMargin=inch,
                          topMargin=inch, bottomMargin=inch, title=title, author="AXIS").build(
            story, onFirstPage=footer, onLaterPages=footer)
    except ImportError:
        raise WorkspaceError("reportlab isn't installed (pip install reportlab)")


# ----------------------------------------------------------------- DOCX
def make_docx(path, project, title, components, activity):
    try:
        import docx
        from docx.shared import Pt
    except ImportError:
        raise WorkspaceError("python-docx isn't installed (pip install python-docx)")
    doc = docx.Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    doc.add_heading(title, level=0)
    doc.add_paragraph("Project Sheet")

    table = doc.add_table(rows=0, cols=2)
    table.style = "Light Grid Accent 1"
    fields = _fields(project, components)
    for k, v in fields[:4] + fields[5:]:  # same rows as the PDF (components get their own section)
        cells = table.add_row().cells
        cells[0].text, cells[1].text = k, v

    doc.add_heading("Objective", level=1)
    doc.add_paragraph(project.description or "Not set yet.")
    doc.add_heading("Components List", level=1)
    if components:
        for c in components:
            doc.add_paragraph(c, style="List Bullet")
    else:
        doc.add_paragraph("None listed yet.")
    doc.add_heading("Activity Log", level=1)
    if activity:
        at = doc.add_table(rows=1, cols=3)
        at.style = "Light Grid Accent 1"
        for cell, text in zip(at.rows[0].cells, ("Date", "Hours", "Entry")):
            cell.text = text
        for ts, hrs, note in activity:
            cells = at.add_row().cells
            cells[0].text, cells[1].text, cells[2].text = ts, (f"{hrs:g}" if hrs else "-"), note
        from docx.shared import Inches
        at.autofit = False
        widths = (Inches(1.5), Inches(0.7), Inches(4.3))
        for col, width in zip(at.columns, widths):  # Word reads cell widths, LibreOffice the column grid
            col.width = width
        for row in at.rows:
            for cell, width in zip(row.cells, widths):
                cell.width = width
    else:
        doc.add_paragraph("Nothing logged yet.")
    doc.add_heading("Notes", level=1)
    doc.add_paragraph("")
    doc.core_properties.title = title
    doc.core_properties.author = "AXIS"
    doc.save(str(path))
