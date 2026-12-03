"""
pdf.py
------
Renders tailored Resume and Cover Letter dicts into clean PDF documents using fpdf2.
Includes Unicode sanitization so core Helvetica fonts never crash on bullets,
em-dashes, arrows, or currency symbols.
"""

import datetime
from fpdf import FPDF
import config


# ---------------------------------------------------------------------------
# Text sanitization for core Helvetica (latin-1)
# ---------------------------------------------------------------------------

_UNICODE_REPL = {
    "\u2022": "-",    # bullet •
    "\u2023": "-",
    "\u25cf": "-",
    "\u2013": "-",    # en-dash –
    "\u2014": " - ",  # em-dash —
    "\u2015": " - ",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2026": "...",
    "\u2192": "->",   # arrow →
    "\u2190": "<-",
    "\u21d2": "=>",
    "\u20b9": "INR ", # ₹
    "\u00b7": " | ",  # middle dot ·
    "\u00a0": " ",
}


def _clean_text(val) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        val = ", ".join(str(v) for v in val)
    text = str(val)
    for k, v in _UNICODE_REPL.items():
        text = text.replace(k, v)
    return text.encode("latin-1", errors="replace").decode("latin-1")


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

class _BasePDF(FPDF):
    def header(self):
        pass

    def footer(self):
        self.set_y(-15)
        self.set_font("helvetica", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")

    def section_heading(self, text: str):
        self.set_font("helvetica", "B", 11)
        self.set_fill_color(240, 240, 245)
        self.cell(0, 7, _clean_text(text), new_x="LMARGIN", new_y="NEXT", fill=True)
        self.ln(2)

    def bullet(self, text: str, indent: float = 4):
        self.set_x(self.l_margin + indent)
        self.multi_cell(0, 5, _clean_text(f"-  {text}"), new_x="LMARGIN", new_y="NEXT")


def _safe_filename(text: str) -> str:
    cleaned = "".join(x for x in str(text or "") if x.isalnum() or x in "-_")
    return cleaned[:40] or "Job"


# ---------------------------------------------------------------------------
# Resume PDF
# ---------------------------------------------------------------------------

class ResumePDF(_BasePDF):
    pass


def generate_pdf(tailored_data: dict, company: str, role: str) -> str | None:
    if not tailored_data or not isinstance(tailored_data, dict):
        return None

    pdf = ResumePDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # --- Name ---
    pdf.set_font("helvetica", "B", 17)
    pdf.cell(0, 9, _clean_text(tailored_data.get("name") or config.FULL_NAME or "Your Name"),
             new_x="LMARGIN", new_y="NEXT", align="C")

    # --- Contact ---
    contact = tailored_data.get("contact") or config.EMAIL or ""
    if contact:
        pdf.set_font("helvetica", "", 9)
        pdf.multi_cell(0, 5, _clean_text(contact), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # --- Summary ---
    summary = tailored_data.get("summary")
    if summary:
        pdf.section_heading("Professional Summary")
        pdf.set_font("helvetica", "", 10)
        pdf.multi_cell(0, 5, _clean_text(summary), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # --- Skills ---
    skills_raw = tailored_data.get("skills", [])
    if isinstance(skills_raw, list):
        skills_str = ", ".join(str(s) for s in skills_raw if s)
    else:
        skills_str = str(skills_raw or "")
    if skills_str:
        pdf.section_heading("Technical Skills")
        pdf.set_font("helvetica", "", 10)
        pdf.multi_cell(0, 5, _clean_text(skills_str), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # --- Experience ---
    experiences = tailored_data.get("experience") or []
    if isinstance(experiences, list) and experiences:
        pdf.section_heading("Experience")
        for exp in experiences:
            if not isinstance(exp, dict):
                continue
            pdf.set_font("helvetica", "B", 10)
            role_title = _clean_text(exp.get("role") or "")
            comp_name = _clean_text(exp.get("company") or "")
            title_line = f"{role_title} - {comp_name}" if comp_name else role_title
            pdf.cell(135, 5, title_line[:75])
            pdf.set_font("helvetica", "I", 9)
            pdf.cell(0, 5, _clean_text(exp.get("duration", "")),
                     new_x="LMARGIN", new_y="NEXT", align="R")
            pdf.set_font("helvetica", "", 10)
            bullets = exp.get("bullets") or []
            if isinstance(bullets, str):
                bullets = [bullets]
            for b in bullets:
                if b:
                    pdf.bullet(str(b))
            pdf.ln(2)

    # --- Projects ---
    projects = tailored_data.get("projects") or []
    if isinstance(projects, list) and projects:
        pdf.section_heading("Projects")
        for proj in projects:
            if not isinstance(proj, dict):
                continue
            pdf.set_font("helvetica", "B", 10)
            pdf.cell(0, 5, _clean_text(proj.get("name", "")), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("helvetica", "", 10)
            bullets = proj.get("bullets") or []
            if isinstance(bullets, str):
                bullets = [bullets]
            for b in bullets:
                if b:
                    pdf.bullet(str(b))
            pdf.ln(2)

    # --- Education ---
    education = tailored_data.get("education")
    if education:
        pdf.section_heading("Education")
        pdf.set_font("helvetica", "", 10)
        if isinstance(education, list):
            edu_text = "\n".join(_clean_text(e) for e in education)
        elif isinstance(education, dict):
            edu_text = _clean_text(" | ".join(str(v) for v in education.values() if v))
        else:
            edu_text = _clean_text(education)
        pdf.multi_cell(0, 5, edu_text, new_x="LMARGIN", new_y="NEXT")

    # --- Save ---
    date_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{_safe_filename(company)}_{_safe_filename(role)}_{date_str}.pdf"
    filepath = config.RESUMES_DIR / filename

    try:
        pdf.output(str(filepath))
        print(f"  Resume saved: {filepath}")
        return str(filepath)
    except Exception as e:
        print(f"Error generating resume PDF: {e}")
        return None


# ---------------------------------------------------------------------------
# Cover Letter PDF
# ---------------------------------------------------------------------------

def generate_cover_letter_pdf(cl_data: dict, company: str, role: str) -> str | None:
    """
    Renders a cover_letter dict (from cover_letter.py) to a PDF file.
    Keys expected: applicant_name, applicant_contact, company, role, body_paragraphs
    """
    if not cl_data or not isinstance(cl_data, dict):
        return None

    pdf = _BasePDF()
    pdf.set_margins(20, 20, 20)
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    applicant_name = _clean_text(cl_data.get("applicant_name") or config.FULL_NAME or "Applicant")
    applicant_contact = _clean_text(cl_data.get("applicant_contact") or config.EMAIL or "")

    # --- Header ---
    pdf.set_font("helvetica", "B", 16)
    pdf.cell(0, 9, applicant_name, new_x="LMARGIN", new_y="NEXT", align="C")
    if applicant_contact:
        pdf.set_font("helvetica", "", 9)
        pdf.multi_cell(0, 5, applicant_contact, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    # --- Date ---
    pdf.set_font("helvetica", "", 10)
    pdf.cell(0, 5, datetime.datetime.now().strftime("%B %d, %Y"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # --- Salutation ---
    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 5, _clean_text(f"Hiring Team - {cl_data.get('company', company)}"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("helvetica", "I", 10)
    pdf.cell(0, 5, _clean_text(f"Re: Application for {cl_data.get('role', role)}"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # --- Body paragraphs ---
    pdf.set_font("helvetica", "", 10)
    paragraphs = cl_data.get("body_paragraphs") or []
    if isinstance(paragraphs, str):
        paragraphs = [paragraphs]
    for para in paragraphs:
        if para:
            pdf.multi_cell(0, 6, _clean_text(para), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(4)

    # --- Sign-off ---
    pdf.ln(4)
    pdf.set_font("helvetica", "", 10)
    pdf.cell(0, 5, "Sincerely,", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("helvetica", "B", 10)
    pdf.cell(0, 5, applicant_name, new_x="LMARGIN", new_y="NEXT")

    # --- Save ---
    date_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"CL_{_safe_filename(company)}_{_safe_filename(role)}_{date_str}.pdf"
    filepath = config.COVER_LETTERS_DIR / filename

    try:
        pdf.output(str(filepath))
        print(f"  Cover letter saved: {filepath}")
        return str(filepath)
    except Exception as e:
        print(f"Error generating cover letter PDF: {e}")
        return None


if __name__ == "__main__":
    pass
