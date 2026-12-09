import os
import re
import uuid
import fitz
import streamlit as st
from db.connection import SessionLocal
from db.models import User, Job, Candidate, Application
from services.resume_parser import save_uploaded_resume, extract_text_from_resume
from services.email_ai_service import trigger_application_received_email


def _extract_contact_from_resume(text: str) -> tuple[str, str]:
    email_match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text or "")
    phone_match = re.search(r"(?:\+91[\-\s]?)?[6-9]\d{9}|\+?\d[\d\-\s]{8,14}\d", text or "")
    extracted_email = email_match.group(0).strip().lower() if email_match else ""
    extracted_phone = re.sub(r"\s+", " ", phone_match.group(0)).strip() if phone_match else ""
    return extracted_email, extracted_phone


def _extract_clean_resume_text(file_path: str) -> str:
    """Safely extract text from PDF via PyMuPDF with fallback to resume_parser (handles DOCX too)."""
    extracted = ""
    if file_path and file_path.lower().endswith(".pdf") and os.path.exists(file_path):
        try:
            doc = fitz.open(file_path)
            extracted = "\n".join(page.get_text("text") for page in doc).strip()
            doc.close()
        except Exception:
            extracted = ""
    if not extracted:
        extracted = (extract_text_from_resume(file_path) or "").strip()
    return extracted


# Hide left sidebar and collapse toggle on the public Careers Portal
st.markdown(
    """
    <style>
        [data-testid="stSidebar"],
        [data-testid="stExpandSidebarButton"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }
        .dts-skill-pill {
            display: inline-block;
            background: #EFF6FF;
            color: #1D4ED8;
            border: 1px solid #BFDBFE;
            font-size: 0.78rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 999px;
            margin: 2px 5px 4px 0;
        }
        .dts-pkg-badge {
            display: inline-block;
            background: #ECFDF5;
            color: #047857;
            border: 1px solid #A7F3D0;
            font-size: 0.82rem;
            font-weight: 700;
            padding: 4px 12px;
            border-radius: 8px;
            margin-right: 8px;
        }
        .dts-company-badge {
            display: inline-block;
            background: #F1F5F9;
            color: #1E293B;
            border: 1px solid #E2E8F0;
            font-size: 0.82rem;
            font-weight: 600;
            padding: 4px 12px;
            border-radius: 8px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def format_package(job_obj) -> str:
    min_pkg = getattr(job_obj, "min_salary_lpa", None) or getattr(job_obj, "package_min_lpa", None)
    max_pkg = getattr(job_obj, "max_salary_lpa", None) or getattr(job_obj, "package_max_lpa", None)
    if min_pkg is not None and max_pkg is not None:
        return f"₹{min_pkg} – ₹{max_pkg} LPA"
    for attr in ("package_lpa", "salary_range", "salary", "ctc", "package"):
        val = getattr(job_obj, attr, None)
        if val:
            return str(val)
    return "Competitive Package"


db = SessionLocal()
try:
    agency = db.query(User).filter(User.role == "consultancy").first()
    agency_id = agency.id if agency else 1
    org_name = "DentAssure Talent Solutions"
    open_jobs = db.query(Job).filter(Job.status == "Open").order_by(Job.id.desc()).all()
finally:
    db.close()

# Branded Careers Hero Header — DentAssure Talent Solutions
st.markdown(
    f"""
    <div style="background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 60%, #2563EB 100%);
                color: #FFFFFF; padding: 1.65rem 2rem; border-radius: 16px; margin-bottom: 18px;
                box-shadow: 0 6px 20px rgba(30, 58, 138, 0.16);">
        <span style="background: rgba(255,255,255,0.16); color: #DBEAFE; font-size: 0.72rem;
                     font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;
                     padding: 4px 12px; border-radius: 999px;">
            Official Careers Portal
        </span>
        <h1 style="margin: 10px 0 4px 0; padding: 0; font-size: 2rem; font-weight: 700; color: #FFFFFF !important; line-height: 1.2;">
            {org_name}
        </h1>
        <p style="margin: 0; font-size: 0.96rem; color: #CBD5E1; font-weight: 400;">
            Explore curated career opportunities across leading organizations &amp; apply in seconds with AI-assisted resume screening.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

if not open_jobs:
    st.info("No open positions available right now. Please check back soon.")
else:
    # Search & Company Filter Bar
    with st.container(border=True):
        s_col1, s_col2 = st.columns([2.2, 1.2])
        search_query = s_col1.text_input(
            "Search Roles or Skills",
            placeholder="Search by job title, tech stack, or skill (e.g., Python, SQL, Operations)...",
        ).strip().lower()

        companies = ["All Hiring Companies"] + sorted({j.company_name for j in open_jobs if j.company_name})
        selected_company = s_col2.selectbox("Filter by Company", companies)

    filtered_jobs = []
    for j in open_jobs:
        if selected_company != "All Hiring Companies" and j.company_name != selected_company:
            continue
        if search_query:
            searchable = " ".join([
                j.title or "",
                j.company_name or "",
                j.description or "",
                " ".join(j.required_keywords or []),
            ]).lower()
            if search_query not in searchable:
                continue
        filtered_jobs.append(j)

    st.subheader(f"💼 Open Positions ({len(filtered_jobs)})")

    if not filtered_jobs:
        st.warning("No open roles match your current search or company filter.")
    else:
        for job in filtered_jobs:
            pkg_display = format_package(job)
            with st.expander(
                f"💼 {job.title}  •  {job.company_name}  |  {pkg_display}",
                expanded=(len(filtered_jobs) == 1),
            ):
                col_desc, col_apply = st.columns([1.45, 1.15], gap="large")

                with col_desc:
                    st.markdown(
                        f'<div style="margin-bottom: 12px;">'
                        f'<span class="dts-company-badge">🏢 {job.company_name}</span>'
                        f'<span class="dts-pkg-badge">💰 {pkg_display}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                    if job.required_keywords:
                        pills_html = "".join(
                            f'<span class="dts-skill-pill">{kw}</span>' for kw in job.required_keywords
                        )
                        st.markdown(f"**Key Skills & Technologies**<br>{pills_html}", unsafe_allow_html=True)

                    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
                    st.markdown("**Role Overview & Responsibilities**")
                    st.write(job.description)

                with col_apply:
                    with st.container(border=True):
                        st.markdown("#### 📄 Submit Your Application")
                        st.caption("Upload your PDF or DOCX resume—contact fields auto-fill from your resume if left blank.")
                        with st.form(f"candidate_apply_form_{job.id}", clear_on_submit=True):
                            full_name = st.text_input("Full Name *", placeholder="e.g., Priya Sharma")
                            email = st.text_input("Email Address *", placeholder="e.g., priya.sharma@email.com")
                            phone = st.text_input("Phone Number *", placeholder="e.g., +91 98765 43210")
                            resume_file = st.file_uploader(
                                "Upload Resume (PDF or DOCX) *",
                                type=["pdf", "docx"],
                                key=f"resume_upload_{job.id}",
                            )

                            submitted = st.form_submit_button(
                                "🚀 Upload & Submit Application",
                                type="primary",
                                use_container_width=True,
                            )
                            if submitted:
                                if not resume_file:
                                    st.error("Please select your resume file (PDF or DOCX) first.")
                                else:
                                    db = SessionLocal()
                                    try:
                                        file_path = save_uploaded_resume(resume_file)
                                        raw_text = _extract_clean_resume_text(file_path)

                                        extracted_email, extracted_phone = _extract_contact_from_resume(raw_text)
                                        final_name = (
                                            full_name.strip()
                                            or os.path.splitext(resume_file.name)[0].replace("_", " ")
                                        )
                                        final_email = (
                                            email.strip().lower()
                                            or extracted_email
                                            or f"candidate_{uuid.uuid4().hex[:6]}@applicant.local"
                                        )
                                        final_phone = phone.strip() or extracted_phone or "Not Provided"

                                        candidate = (
                                            db.query(Candidate)
                                            .filter(Candidate.email == final_email)
                                            .first()
                                        )
                                        if not candidate:
                                            candidate = Candidate(
                                                consultancy_user_id=agency_id,
                                                full_name=final_name,
                                                email=final_email,
                                                phone=final_phone,
                                                total_experience_years=0.0,
                                                skills=[],
                                                summary="Submitted via Careers Portal — awaiting AI screening.",
                                                raw_resume_text=raw_text,
                                                resume_file_path=file_path,
                                            )
                                            db.add(candidate)
                                            db.commit()
                                            db.refresh(candidate)
                                        else:
                                            candidate.full_name = final_name
                                            candidate.phone = final_phone
                                            candidate.raw_resume_text = raw_text
                                            candidate.resume_file_path = file_path
                                            db.commit()

                                        app = Application(
                                            job_id=job.id,
                                            candidate_id=candidate.id,
                                            consultancy_user_id=agency_id,
                                            ai_match_score=0.0,
                                            ai_match_reasoning="Pending AI & RAG evaluation.",
                                            status="Submitted",
                                        )
                                        db.add(app)
                                        db.commit()
                                        db.refresh(app)

                                        # Resolve candidate email and send Application Received confirmation immediately
                                        resolved_email = (getattr(candidate, "email", "") or "").strip()
                                        if not resolved_email or resolved_email.endswith("@applicant.local"):
                                            raw_txt = getattr(candidate, "raw_resume_text", "") or ""
                                            cand_email_match = re.search(
                                                r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
                                                raw_txt,
                                            )
                                            if cand_email_match:
                                                resolved_email = cand_email_match.group(0).strip()
                                                candidate.email = resolved_email
                                                db.commit()

                                        if (
                                            resolved_email
                                            and "@" in resolved_email
                                            and not resolved_email.endswith("@applicant.local")
                                        ):
                                            try:
                                                trigger_application_received_email(
                                                    db=db,
                                                    application_id=app.id,
                                                    candidate_name=getattr(candidate, "full_name", "") or "Candidate",
                                                    candidate_email=resolved_email,
                                                    job_title=getattr(job, "title", "") or "Open Position",
                                                    company_name=getattr(job, "company_name", "") or "Client Organization",
                                                )
                                            except Exception as mail_err:
                                                st.warning(f"Application saved, but confirmation email failed: {mail_err}")

                                        st.success(
                                            f"✅ **{resume_file.name}** submitted for **{job.title}**! "
                                            "Our recruitment team will review your profile shortly."
                                        )
                                    except Exception as e:
                                        db.rollback()
                                        st.error(f"Error submitting application: {e}")
                                    finally:
                                        db.close()