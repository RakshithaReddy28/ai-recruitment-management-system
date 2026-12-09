import os
from datetime import datetime, timedelta
import fitz  # PyMuPDF
from sqlalchemy import text
from db.models import Invoice


def generate_commission_invoice_pdf(db, commission_obj) -> Invoice:
    """Create or refresh a GST-compliant PDF tax invoice for DentAssure Talent Solutions."""
    existing = db.query(Invoice).filter(Invoice.commission_id == commission_obj.id).first()

    app_obj = commission_obj.application
    job_obj = app_obj.job
    cand_obj = app_obj.candidate

    # Fetch live client_contract_lpa & commission_mode so PDF matches the Commission Tracker
    extra = None
    try:
        extra = db.execute(
            text(
                "SELECT COALESCE(client_contract_lpa, 0.0), "
                "COALESCE(commission_mode, 'Percentage'), "
                "COALESCE(fixed_commission_lakhs, 0.0) "
                "FROM commissions WHERE id = :cid"
            ),
            {"cid": commission_obj.id},
        ).fetchone()
    except Exception:
        db.rollback()

    contract_l = float(extra[0]) if extra and extra[0] is not None else 0.0
    comm_mode = extra[1] if extra and extra[1] else "Percentage"
    fixed_l = float(extra[2]) if extra and extra[2] is not None else 0.0

    if comm_mode == "Fixed":
        comm_l = fixed_l
        fee_label = f"Fixed Placement Fee (INR {fixed_l * 100000:,.2f})"
    else:
        base_l = contract_l if contract_l > 0 else float(commission_obj.annual_package_lpa or 0.0)
        pct = float(commission_obj.commission_percentage or 0.0)
        comm_l = round(base_l * (pct / 100.0), 4)
        fee_label = f"{pct:.2f}% ({comm_mode})"

    base_inr = round(comm_l * 100000, 2)
    gst_pct = 18.0
    gst_inr = round(base_inr * (gst_pct / 100.0), 2)
    total_inr = round(base_inr + gst_inr, 2)

    inv_num = existing.invoice_number if existing else f"DTS-INV-{datetime.now().year}-{commission_obj.id:04d}"
    os.makedirs("invoices", exist_ok=True)
    pdf_path = os.path.join("invoices", f"{inv_num}.pdf")

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4 Portrait

    # Outer Border Card
    page.draw_rect(
        fitz.Rect(32, 28, 563, 814),
        color=(0.88, 0.91, 0.94),
        width=1,
    )

    # Top Navy Banner + Royal Blue Accent Bar (#0F172A + #2563EB)
    page.draw_rect(fitz.Rect(32, 28, 563, 102), color=(0.06, 0.09, 0.16), fill=(0.06, 0.09, 0.16))
    page.draw_rect(fitz.Rect(32, 102, 563, 107), color=(0.15, 0.39, 0.92), fill=(0.15, 0.39, 0.92))

    page.insert_text((52, 60), "DENTASSURE TALENT SOLUTIONS", fontsize=16, color=(1, 1, 1))
    page.insert_text(
        (52, 80),
        "TAX INVOICE  |  EXECUTIVE SEARCH, RECRUITMENT & PLACEMENT SERVICES",
        fontsize=9,
        color=(0.82, 0.88, 0.98),
    )

    # Invoice Metadata Box
    page.draw_rect(
        fitz.Rect(50, 122, 545, 198),
        color=(0.88, 0.91, 0.94),
        fill=(0.97, 0.98, 0.99),
        width=0.8,
    )
    meta_rows = [
        (f"Invoice Number : {inv_num}", 58, 142, 10.5),
        (f"Issue Date     : {datetime.now().strftime('%d %b %Y')}", 58, 160, 10),
        (f"Payment Due    : {(datetime.now() + timedelta(days=15)).strftime('%d %b %Y')}", 58, 178, 10),
        (f"Status         : {commission_obj.payment_status}", 335, 142, 10.5),
        ("SAC Code       : 998513 (Placement)", 335, 160, 10),
        ("Currency       : INR (₹)", 335, 178, 10),
    ]
    for txt, x_pos, y_pos, fsize in meta_rows:
        page.insert_text((x_pos, y_pos), txt, fontsize=fsize, color=(0.1, 0.14, 0.22))

    # Bill To & Placement Details
    rows = [
        (f"BILL TO CLIENT   : {job_obj.company_name}", 11.5, 226, (0.06, 0.09, 0.16)),
        (f"Candidate Placed : {cand_obj.full_name} ({cand_obj.email})", 10.5, 252, (0.15, 0.18, 0.24)),
        (f"Job Position     : {job_obj.title}", 10.5, 272, (0.15, 0.18, 0.24)),
        (f"Client Contract  : INR {contract_l * 100000:,.2f} ({contract_l:.2f} Lakhs)" if contract_l > 0 else f"Offered CTC      : INR {commission_obj.annual_package_lpa:.2f} LPA", 10.5, 292, (0.15, 0.18, 0.24)),
        (f"Candidate CTC    : INR {commission_obj.annual_package_lpa:.2f} LPA", 10.5, 312, (0.15, 0.18, 0.24)),
        (f"Fee Structure    : {fee_label}", 10.5, 332, (0.15, 0.18, 0.24)),
    ]
    for text_str, size, y_pos, col in rows:
        page.insert_text((52, y_pos), text_str, fontsize=size, color=col)

    # Financial Summary Table Box
    page.draw_rect(
        fitz.Rect(50, 355, 545, 468),
        color=(0.82, 0.86, 0.92),
        fill=(0.98, 0.99, 1.0),
        width=0.8,
    )
    page.insert_text((62, 380), "Placement Commission (Taxable Subtotal)", fontsize=10.5, color=(0.15, 0.18, 0.24))
    page.insert_text((415, 380), f"INR {base_inr:,.2f}", fontsize=10.5, color=(0.1, 0.14, 0.22))

    page.insert_text((62, 404), "GST @ 18.0% (SAC 998513)", fontsize=10.5, color=(0.15, 0.18, 0.24))
    page.insert_text((415, 404), f"INR {gst_inr:,.2f}", fontsize=10.5, color=(0.1, 0.14, 0.22))

    # Highlighted Total Row
    page.draw_rect(
        fitz.Rect(50, 424, 545, 468),
        color=(0.15, 0.39, 0.92),
        fill=(0.93, 0.96, 1.0),
        width=0.8,
    )
    page.insert_text((62, 451), "TOTAL INVOICE AMOUNT PAYABLE", fontsize=11.5, color=(0.06, 0.15, 0.42))
    page.insert_text((405, 451), f"INR {total_inr:,.2f}", fontsize=12, color=(0.11, 0.31, 0.85))

    # Terms & Signatory Footer
    page.insert_text(
        (52, 505),
        "Payment Terms: Please remit payment via NEFT / RTGS / UPI within 15 days of invoice date.",
        fontsize=9.5,
        color=(0.35, 0.4, 0.48),
    )
    page.insert_text(
        (52, 522),
        "Quote Invoice Number in payment reference. This is a computer-generated GST tax invoice.",
        fontsize=9,
        color=(0.45, 0.5, 0.58),
    )

    page.draw_line(fitz.Point(52, 580), fitz.Point(260, 580), color=(0.7, 0.75, 0.82), width=0.8)
    page.insert_text(
        (52, 596),
        "Authorized Signatory — DentAssure Talent Solutions",
        fontsize=10,
        color=(0.1, 0.14, 0.22),
    )

    doc.save(pdf_path)
    doc.close()

    if not existing:
        existing = Invoice(
            commission_id=commission_obj.id,
            invoice_number=inv_num,
            client_company=job_obj.company_name,
            base_amount_inr=base_inr,
            gst_percentage=gst_pct,
            gst_amount_inr=gst_inr,
            total_amount_inr=total_inr,
            due_date=datetime.now() + timedelta(days=15),
            pdf_file_path=pdf_path,
        )
        db.add(existing)
    else:
        existing.client_company = job_obj.company_name
        existing.base_amount_inr = base_inr
        existing.gst_percentage = gst_pct
        existing.gst_amount_inr = gst_inr
        existing.total_amount_inr = total_inr
        existing.pdf_file_path = pdf_path

    db.commit()
    db.refresh(existing)
    return existing