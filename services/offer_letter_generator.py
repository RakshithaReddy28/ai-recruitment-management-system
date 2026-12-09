import os
from datetime import datetime, timedelta
import fitz  # PyMuPDF


def generate_offer_letter_pdf(
    application_id: int,
    candidate_name: str,
    candidate_email: str,
    job_title: str,
    company_name: str,
    offered_ctc_lpa: float,
    joining_date: str = "",
    work_location: str = "Hyderabad, Telangana (Hybrid)",
    additional_terms: str = "",
) -> str:
    """Generate a formal Offer of Employment PDF for DentAssure Talent Solutions and return file path."""
    os.makedirs("offer_letters", exist_ok=True)
    ref_num = f"DTS-OFR-{datetime.now().year}-{application_id:04d}"
    pdf_path = os.path.join("offer_letters", f"{ref_num}.pdf")

    ctc_lpa = float(offered_ctc_lpa or 0.0)
    annual_inr = round(ctc_lpa * 100000, 2)
    monthly_inr = round(annual_inr / 12.0, 2)
    resolved_joining = (
        joining_date.strip()
        if joining_date and joining_date.strip()
        else (datetime.now() + timedelta(days=14)).strftime("%d %b %Y")
    )
    resolved_location = (
        work_location.strip()
        if work_location and work_location.strip()
        else "Hyderabad, Telangana"
    )

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4 Portrait

    # Outer Border Card
    page.draw_rect(
        fitz.Rect(32, 28, 563, 814),
        color=(0.88, 0.91, 0.94),
        width=1,
    )

    # Top Navy Banner + Royal Blue Accent Bar
    page.draw_rect(fitz.Rect(32, 28, 563, 102), color=(0.06, 0.09, 0.16), fill=(0.06, 0.09, 0.16))
    page.draw_rect(fitz.Rect(32, 102, 563, 107), color=(0.15, 0.39, 0.92), fill=(0.15, 0.39, 0.92))

    page.insert_text((52, 60), "DENTASSURE TALENT SOLUTIONS", fontsize=16, color=(1, 1, 1))
    page.insert_text(
        (52, 80),
        "OFFER OF EMPLOYMENT  |  TALENT ACQUISITION & HUMAN RESOURCES",
        fontsize=9,
        color=(0.82, 0.88, 0.98),
    )

    # Reference & Date Row
    page.insert_text((52, 130), f"Reference No : {ref_num}", fontsize=10, color=(0.15, 0.18, 0.24))
    page.insert_text(
        (395, 130),
        f"Date: {datetime.now().strftime('%d %b %Y')}",
        fontsize=10,
        color=(0.15, 0.18, 0.24),
    )

    # Candidate Address Block
    page.insert_text((52, 162), f"To, {candidate_name}", fontsize=11.5, color=(0.06, 0.09, 0.16))
    page.insert_text((52, 179), f"Email: {candidate_email}", fontsize=10, color=(0.3, 0.35, 0.42))

    # Subject Line
    page.draw_rect(
        fitz.Rect(50, 198, 545, 224),
        color=(0.85, 0.90, 0.98),
        fill=(0.94, 0.97, 1.0),
        width=0.8,
    )
    page.insert_text(
        (60, 215),
        f"Subject: Formal Offer of Employment — {job_title} ({company_name})",
        fontsize=10.5,
        color=(0.08, 0.24, 0.65),
    )

    # Salutation & Opening Paragraph
    first_name = candidate_name.split()[0] if candidate_name else "Candidate"
    page.insert_text((52, 250), f"Dear {first_name},", fontsize=10.5, color=(0.1, 0.14, 0.22))

    intro_lines = [
        "Following your confirmation of acceptance, we are pleased to extend this formal Offer of Employment",
        f"for the position of {job_title} with {company_name}, facilitated through DentAssure Talent Solutions.",
        "We are excited to welcome you on board and look forward to your contributions to the team.",
    ]
    y_cursor = 272
    for line in intro_lines:
        page.insert_text((52, y_cursor), line, fontsize=10, color=(0.15, 0.18, 0.24))
        y_cursor += 16

    # Key Employment Terms Box
    page.draw_rect(
        fitz.Rect(50, 332, 545, 492),
        color=(0.82, 0.86, 0.92),
        fill=(0.98, 0.99, 1.0),
        width=0.8,
    )
    page.insert_text(
        (62, 354),
        "KEY TERMS OF EMPLOYMENT & COMPENSATION SUMMARY",
        fontsize=10,
        color=(0.08, 0.24, 0.65),
    )
    page.draw_line(fitz.Point(62, 362), fitz.Point(533, 362), color=(0.85, 0.88, 0.93), width=0.8)

    terms_rows = [
        ("Designation / Role", job_title),
        ("Client Organization", company_name),
        ("Annual Cost to Company (CTC)", f"INR {annual_inr:,.2f} ({ctc_lpa:.2f} LPA)"),
        ("Estimated Monthly Gross", f"INR {monthly_inr:,.2f} / month"),
        ("Proposed Date of Joining", resolved_joining),
        ("Work Location", resolved_location),
    ]
    row_y = 382
    for label, val in terms_rows:
        page.insert_text((62, row_y), f"{label}:", fontsize=10, color=(0.32, 0.38, 0.46))
        page.insert_text((255, row_y), val, fontsize=10, color=(0.06, 0.09, 0.16))
        row_y += 18

    # Onboarding & Verification Clauses
    clause_y = 518
    clauses = [
        "1. Onboarding & Documentation: Please bring valid government ID proof (Aadhaar/PAN),",
        "   educational certificates, and relieving/experience documents on your date of joining.",
        "2. Background Verification: This offer is subject to standard credential and background",
        "   verification prior to or upon onboarding.",
        "3. Confidentiality & Policies: During your employment, you will be governed by the",
        "   standard HR policies, code of conduct, and confidentiality agreements of the organization.",
    ]
    if additional_terms and additional_terms.strip():
        clauses.append(f"4. Additional Notes: {additional_terms.strip()[:95]}")

    for c_line in clauses:
        page.insert_text((52, clause_y), c_line, fontsize=9.5, color=(0.2, 0.24, 0.3))
        clause_y += 15

    # Signatory Footer
    page.draw_line(fitz.Point(52, 680), fitz.Point(275, 680), color=(0.7, 0.75, 0.82), width=0.8)
    page.insert_text((52, 696), "Authorized Signatory", fontsize=10, color=(0.06, 0.09, 0.16))
    page.insert_text(
        (52, 711),
        "Human Resources & Talent Acquisition",
        fontsize=9.5,
        color=(0.3, 0.35, 0.42),
    )
    page.insert_text(
        (52, 726),
        "DentAssure Talent Solutions",
        fontsize=9.5,
        color=(0.15, 0.39, 0.92),
    )

    page.draw_line(fitz.Point(340, 680), fitz.Point(540, 680), color=(0.7, 0.75, 0.82), width=0.8)
    page.insert_text((340, 696), "Candidate Acceptance", fontsize=10, color=(0.06, 0.09, 0.16))
    page.insert_text((340, 711), candidate_name, fontsize=9.5, color=(0.3, 0.35, 0.42))

    doc.save(pdf_path)
    doc.close()
    return pdf_path