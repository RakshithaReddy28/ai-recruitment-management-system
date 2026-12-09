import os
from datetime import datetime, date
from collections import defaultdict
import fitz
import streamlit as st
import pandas as pd
from sqlalchemy import text
from db.connection import SessionLocal, engine
from db.models import Job, Application, Commission
from services.recruitment_service import (
    create_job_posting,
    analyze_submitted_application,
    forward_candidate_to_hr,
)
from utils.email_ui import render_ai_email_composer
from services.email_ai_service import trigger_auto_interview_invitation
from services.invoice_generator import generate_commission_invoice_pdf

# Ensure required columns exist in PostgreSQL automatically without dropping existing data
with engine.begin() as conn:
    conn.execute(text("ALTER TABLE commissions ADD COLUMN IF NOT EXISTS paid_at TIMESTAMP NULL;"))
    conn.execute(
        text(
            "ALTER TABLE applications ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;"
        )
    )
agency = st.session_state.get("agency_user")
if not agency:
    st.error("Recruitment profile not initialized.")
    st.stop()

hr_user_session = st.session_state.get("hr_user", {})
active_section = st.session_state.get("agency_nav", "Job Applications")

# Workspace-specific SaaS UI refinements
st.markdown(
    """
    <style>
    .dts-pill {
        display: inline-block;
        background: #EFF6FF;
        color: #1D4ED8;
        border: 1px solid #BFDBFE;
        font-size: 0.78rem;
        font-weight: 600;
        padding: 2px 10px;
        border-radius: 999px;
        margin: 2px 4px 2px 0;
    }
    .dts-meta-chip {
        display: inline-block;
        background: #F1F5F9;
        color: #334155;
        font-size: 0.8rem;
        font-weight: 600;
        padding: 3px 10px;
        border-radius: 6px;
        margin-right: 6px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Branded Header — DentAssure Talent Solutions
st.markdown(
    """
    <div style="background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 62%, #2563EB 100%);
                color: #FFFFFF; padding: 1.4rem 1.75rem; border-radius: 14px; margin-bottom: 18px;
                box-shadow: 0 4px 14px rgba(30, 58, 138, 0.16);">
        <span style="background: rgba(255,255,255,0.15); color: #DBEAFE; font-size: 0.72rem;
                     font-weight: 700; letter-spacing: 0.07em; text-transform: uppercase;
                     padding: 3px 10px; border-radius: 999px;">
            AI Recruitment &amp; Placement Suite
        </span>
        <h1 style="margin: 8px 0 4px 0; padding: 0; font-size: 1.85rem; font-weight: 700; color: #FFFFFF !important; line-height: 1.2;">
            DentAssure Talent Solutions
        </h1>
        <p style="margin: 0; font-size: 0.93rem; color: #CBD5E1; font-weight: 400;">
            RAG Resume Screening &bull; Candidate Pipeline &bull; GST Commission &amp; Profit Analytics
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Load jobs and recruitment applications for top KPIs and Job-wise breakdown
db = SessionLocal()
try:
    all_jobs = db.query(Job).order_by(Job.id.desc()).all()
    all_apps = (
        db.query(Application)
        .filter(Application.consultancy_user_id == agency["id"])
        .order_by(Application.id.desc())
        .all()
    )

    total_received = len(all_apps)
    pending_analysis_count = sum(1 for a in all_apps if a.status == "Submitted")
    shortlisted_agency_count = sum(1 for a in all_apps if a.status == "Shortlisted (Agency)")
    forwarded_hr_count = sum(1 for a in all_apps if a.status == "Forwarded to HR")

    apps_by_job = defaultdict(list)
    for app in all_apps:
        apps_by_job[app.job_id].append(app)

    job_details_list = []
    for j in all_jobs:
        j_apps = apps_by_job.get(j.id, [])
        job_details_list.append({
            "id": j.id,
            "title": j.title,
            "company_name": j.company_name,
            "description": getattr(j, "description", "") or "",
            "status": j.status,
            "keywords_list": j.required_keywords or [],
            "keywords": ", ".join(j.required_keywords or []),
            "pkg_min": float(getattr(j, "min_salary_lpa", None) or 8.0),
            "pkg_max": float(getattr(j, "max_salary_lpa", None) or 14.0),
            "commission_percentage": float(getattr(j, "commission_percentage", None) or 8.33),
            "apps": [
                {
                    "Candidate": a.candidate.full_name,
                    "Email": a.candidate.email,
                    "Experience (Yrs)": a.candidate.total_experience_years,
                    "AI Match Score": f"{a.ai_match_score}%" if a.status != "Submitted" else "Pending",
                    "Status": a.status,
                }
                for a in sorted(j_apps, key=lambda x: x.ai_match_score or 0, reverse=True)
            ],
        })
finally:
    db.close()

# Top KPI Cards
kpi1, kpi2, kpi3, kpi4 = st.columns(4)
kpi1.metric("📥 Total Applications", total_received)
kpi2.metric("⏳ Pending Screening", pending_analysis_count)
kpi3.metric("⭐ Shortlisted (Agency)", shortlisted_agency_count)
kpi4.metric("📤 Forwarded to HR", forwarded_hr_count)

st.divider()

# ==============================================================================
# 0. JOB APPLICATIONS
# ==============================================================================
if active_section == "Job Applications":
    st.subheader("📂 Job Mandates & Candidate Applications")

    if not job_details_list:
        st.info("No jobs posted yet. Open the left sidebar and select **Post New Job** to create one.")
    else:
        for jd in job_details_list:
            app_count = len(jd["apps"])
            status_icon = "🟢" if jd["status"] == "Open" else "🔴"
            exp = st.expander(
                f"{status_icon} {jd['title']} — {jd['company_name']} | Applications: {app_count} [{jd['status']}]",
                expanded=(app_count > 0),
            )
            with exp:
                info_col, edit_col, del_col = st.columns([8, 2, 2], vertical_alignment="center")

                pills_html = "".join(f'<span class="dts-pill">{kw}</span>' for kw in jd["keywords_list"])
                meta_html = (
                    f'<div style="margin-bottom: 6px;">'
                    f'<span class="dts-meta-chip">💰 {jd["pkg_min"]:.1f} – {jd["pkg_max"]:.1f} LPA</span>'
                    f'<span class="dts-meta-chip">🤝 Fee: {jd["commission_percentage"]:.2f}%</span>'
                    f'</div>'
                    f'<div>{pills_html or "<span style=\'color:#64748B;font-size:0.85rem;\'>No keywords specified</span>"}</div>'
                )
                info_col.markdown(meta_html, unsafe_allow_html=True)

                if edit_col.button("✏️ Edit Job", key=f"open_edit_{jd['id']}", use_container_width=True):
                    st.session_state["editing_job_id"] = jd["id"]

                if del_col.button("🗑️ Delete Job", key=f"del_job_{jd['id']}", type="primary", use_container_width=True):
                    db = SessionLocal()
                    try:
                        jid = jd["id"]
                        db.execute(
                            text(
                                "DELETE FROM invoices WHERE commission_id IN "
                                "(SELECT id FROM commissions WHERE application_id IN "
                                "(SELECT id FROM applications WHERE job_id = :jid))"
                            ),
                            {"jid": jid},
                        )
                        db.execute(
                            text(
                                "DELETE FROM commissions WHERE application_id IN "
                                "(SELECT id FROM applications WHERE job_id = :jid)"
                            ),
                            {"jid": jid},
                        )
                        db.execute(
                            text(
                                "DELETE FROM interviews WHERE application_id IN "
                                "(SELECT id FROM applications WHERE job_id = :jid)"
                            ),
                            {"jid": jid},
                        )
                        db.execute(
                            text(
                                "DELETE FROM email_logs WHERE application_id IN "
                                "(SELECT id FROM applications WHERE job_id = :jid)"
                            ),
                            {"jid": jid},
                        )
                        db.execute(
                            text("DELETE FROM applications WHERE job_id = :jid"),
                            {"jid": jid},
                        )
                        db.execute(
                            text("DELETE FROM jobs WHERE id = :jid"),
                            {"jid": jid},
                        )
                        db.commit()
                        if st.session_state.get("editing_job_id") == jid:
                            st.session_state.pop("editing_job_id", None)
                        st.toast(f"Deleted job: {jd['title']}")
                        st.rerun()
                    except Exception as e:
                        db.rollback()
                        st.error(f"Could not delete job: {e}")
                    finally:
                        db.close()

                st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
                if not jd["apps"]:
                    st.caption("No candidate applications submitted for this job role yet.")
                else:
                    st.dataframe(pd.DataFrame(jd["apps"]), use_container_width=True, hide_index=True)

            # Inline Edit Job Form
            if st.session_state.get("editing_job_id") == jd["id"]:
                with st.form(f"edit_job_form_{jd['id']}"):
                    st.markdown(f"#### ✏️ Edit Job Mandate: {jd['title']}")
                    ec1, ec2, ec3 = st.columns([2, 2, 1])
                    new_title = ec1.text_input("Job Title *", value=jd["title"])
                    new_company = ec2.text_input("Hiring Company *", value=jd["company_name"])
                    new_status = ec3.selectbox(
                        "Status",
                        ["Open", "Closed"],
                        index=0 if jd["status"] == "Open" else 1,
                    )

                    new_desc = st.text_area("Job Description *", value=jd["description"], height=120)
                    new_kw = st.text_input("Required Keywords (comma-separated) *", value=jd["keywords"])

                    ep1, ep2, ep3 = st.columns(3)
                    new_min = ep1.number_input("Min Package (LPA)", min_value=1.0, value=jd["pkg_min"], step=0.5)
                    new_max = ep2.number_input("Max Package (LPA)", min_value=1.0, value=jd["pkg_max"], step=0.5)
                    new_comm = ep3.number_input(
                        "Commission (%)", min_value=1.0, max_value=30.0, value=jd["commission_percentage"], step=0.5
                    )

                    b1, b2 = st.columns([1, 1])
                    save_clicked = b1.form_submit_button("💾 Save Changes", type="primary", use_container_width=True)
                    cancel_clicked = b2.form_submit_button("✖ Cancel", use_container_width=True)

                    if cancel_clicked:
                        st.session_state.pop("editing_job_id", None)
                        st.rerun()

                    if save_clicked:
                        if not new_title.strip() or not new_company.strip() or not new_desc.strip():
                            st.error("Title, Hiring Company, and Job Description are required.")
                        elif new_max < new_min:
                            st.error("Max Package must be greater than or equal to Min Package.")
                        else:
                            db = SessionLocal()
                            try:
                                job_obj = db.query(Job).filter(Job.id == jd["id"]).first()
                                if job_obj:
                                    job_obj.title = new_title.strip()
                                    job_obj.company_name = new_company.strip()
                                    job_obj.description = new_desc.strip()
                                    job_obj.status = new_status
                                    job_obj.required_keywords = [
                                        k.strip() for k in new_kw.split(",") if k.strip()
                                    ]
                                    job_obj.min_salary_lpa = new_min
                                    job_obj.max_salary_lpa = new_max
                                    job_obj.commission_percentage = new_comm
                                    db.commit()
                                st.session_state.pop("editing_job_id", None)
                                st.success("Job updated successfully!")
                                st.rerun()
                            except Exception as e:
                                db.rollback()
                                st.error(f"Failed to update job: {e}")
                            finally:
                                db.close()

# ==============================================================================
# 1. POST NEW JOB
# ==============================================================================
elif active_section == "Post New Job":
    st.subheader("➕ Publish New Job Requirement")
    with st.form("post_job_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        title = c1.text_input("Job Title *", placeholder="e.g., Python & Generative AI Engineer")
        company = c2.text_input("Hiring Company *", placeholder="e.g., DentAssure Health Plans Pvt Ltd")

        description = st.text_area(
            "Detailed Job Description *",
            height=140,
            placeholder="Describe responsibilities, tech stack, and qualifications...",
        )
        keywords_raw = st.text_input(
            "Required Keywords (comma-separated) *",
            placeholder="Python, SQL, PostgreSQL, FastAPI, RAG, Generative AI",
        )

        p1, p2, p3 = st.columns(3)
        pkg_min = p1.number_input("Min Package (LPA)", min_value=1.0, value=8.0, step=0.5)
        pkg_max = p2.number_input("Max Package (LPA)", min_value=1.0, value=14.0, step=0.5)
        comm_pct = p3.number_input("Recruitment Commission (%)", min_value=1.0, max_value=30.0, value=8.33, step=0.5)

        submitted = st.form_submit_button("🚀 Publish Job Role", type="primary")
        if submitted:
            if not title.strip() or not company.strip() or not description.strip():
                st.error("Please fill in Job Title, Hiring Company, and Job Description.")
            elif pkg_max < pkg_min:
                st.error("Max Package must be greater than or equal to Min Package.")
            else:
                keywords = [k.strip() for k in keywords_raw.split(",") if k.strip()]
                db = SessionLocal()
                try:
                    job = create_job_posting(
                        db=db,
                        hr_user_id=hr_user_session.get("id", agency["id"]),
                        company_name=company.strip(),
                        title=title.strip(),
                        description=description.strip(),
                        required_keywords=keywords,
                        package_min_lpa=pkg_min,
                        package_max_lpa=pkg_max,
                        commission_percentage=comm_pct,
                    )
                    st.success(f"Job **{job.title}** published! Candidates can now apply.")
                finally:
                    db.close()

# ==============================================================================
# 2. AI RESUME SCREENING
# ==============================================================================
elif active_section == "AI Resume Screening":
    st.subheader("🤖 AI Resume Screening (RAG + Gemini)")

    last_res = st.session_state.get("last_ai_result")
    if last_res:
        with st.container(border=True):
            h1, h2 = st.columns([4, 1], vertical_alignment="center")
            h1.markdown(f"### ✅ Latest Screening Report: {last_res['candidate']} ({last_res['job_title']})")
            if h2.button("✖ Dismiss", key="dismiss_ai_res", use_container_width=True):
                st.session_state.pop("last_ai_result", None)
                st.rerun()

            score_val = min(max(int(last_res["score"]), 0), 100)
            st.progress(score_val / 100.0, text=f"AI Relevance Score: {score_val}%")

            m1, m2, m3 = st.columns(3)
            m1.metric("🎯 AI Match Score", f"{last_res['score']}%")
            m2.metric("📌 Routing Decision", last_res["status"])
            m3.metric("💼 Extracted Experience", f"{last_res['experience']} yrs")

            if last_res["skills"]:
                skill_pills = "".join(f'<span class="dts-pill">{sk}</span>' for sk in last_res["skills"])
                st.markdown(f"**🛠️ Extracted Skills:**<br>{skill_pills}", unsafe_allow_html=True)
            if last_res["summary"]:
                st.markdown(f"**📝 Candidate Summary:** {last_res['summary']}")
            st.info(f"**🤖 Gemini Match Reasoning:** {last_res['reasoning']}")

    db = SessionLocal()
    try:
        pending_apps = (
            db.query(Application)
            .filter(
                Application.consultancy_user_id == agency["id"],
                Application.status == "Submitted",
            )
            .order_by(Application.id.desc())
            .all()
        )
        pending_list = [
            {
                "id": a.id,
                "candidate": a.candidate.full_name,
                "email": a.candidate.email,
                "job_title": a.job.title,
                "company": a.job.company_name,
                "resume_file": os.path.basename(getattr(a.candidate, "resume_file_path", "") or "Resume.pdf"),
            }
            for a in pending_apps
        ]

        recent_screened = (
            db.query(Application)
            .filter(
                Application.consultancy_user_id == agency["id"],
                Application.status != "Submitted",
            )
            .order_by(Application.id.desc())
            .limit(10)
            .all()
        )
        recent_list = [
            {
                "id": a.id,
                "candidate": a.candidate.full_name,
                "email": a.candidate.email,
                "experience": getattr(a.candidate, "total_experience_years", 0) or 0,
                "skills": getattr(a.candidate, "skills", []) or [],
                "summary": getattr(a.candidate, "summary", "") or "",
                "job_title": a.job.title,
                "company": a.job.company_name,
                "score": a.ai_match_score or 0,
                "status": a.status,
                "reasoning": getattr(a, "ai_match_reasoning", "") or "",
            }
            for a in recent_screened
        ]
    finally:
        db.close()

    if not pending_list:
        st.info("No pending resumes waiting for AI screening.")
    else:
        for item in pending_list:
            with st.expander(
                f"📄 {item['candidate']} — {item['job_title']} ({item['company']})",
                expanded=True,
            ):
                st.markdown(
                    f'<span class="dts-meta-chip">✉️ {item["email"]}</span>'
                    f'<span class="dts-meta-chip">📎 {item["resume_file"]}</span>',
                    unsafe_allow_html=True,
                )
                extra_kw = st.text_input(
                    "Additional Screening Keywords (optional)",
                    key=f"kw_{item['id']}",
                    placeholder="e.g., LangChain, Docker, AWS",
                )
                if st.button("⚡ Run AI Match & Skill Analysis", key=f"analyze_{item['id']}", type="primary"):
                    db = SessionLocal()
                    try:
                        app_obj = db.query(Application).filter(Application.id == item["id"]).first()
                        if app_obj:
                            custom_kws = [k.strip() for k in extra_kw.split(",") if k.strip()]
                            with st.spinner("Running RAG vector retrieval, Gemini scoring & automated email check..."):
                                cand = app_obj.candidate
                                pdf_path = getattr(cand, "resume_file_path", None) or ""

                                if pdf_path and not os.path.exists(pdf_path):
                                    fname = os.path.basename(pdf_path)
                                    for folder in ("uploads/resumes", "resumes_storage", "."):
                                        alt_path = os.path.join(folder, fname)
                                        if os.path.exists(alt_path):
                                            pdf_path = alt_path
                                            cand.resume_file_path = alt_path
                                            break

                                if not (getattr(cand, "raw_resume_text", None) or "").strip():
                                    if pdf_path and os.path.exists(pdf_path):
                                        doc = fitz.open(pdf_path)
                                        extracted_txt = "\n".join(page.get_text("text") for page in doc).strip()
                                        doc.close()
                                        if extracted_txt:
                                            cand.raw_resume_text = extracted_txt
                                            db.commit()

                                res = analyze_submitted_application(
                                    db=db,
                                    application=app_obj,
                                    custom_keywords=custom_kws,
                                )
                                email_note = " | Forwarded to HR (Awaiting HR Interview Mail)" if res.status == "Forwarded to HR" else ""

                                st.session_state["last_ai_result"] = {
                                    "candidate": res.candidate.full_name,
                                    "job_title": res.job.title,
                                    "score": res.ai_match_score or 0,
                                    "status": f"{res.status}{email_note}",
                                    "experience": getattr(res.candidate, "total_experience_years", 0) or 0,
                                    "skills": getattr(res.candidate, "skills", []) or [],
                                    "summary": getattr(res.candidate, "summary", "") or "",
                                    "reasoning": getattr(res, "ai_match_reasoning", "") or "",
                                }
                                st.rerun()
                    finally:
                            db.close()

    if recent_list:
        st.divider()
        st.markdown("#### 📊 Recently Screened Candidates & AI Reports")
        for r in recent_list:
            badge = {
                "Forwarded to HR": "📤",
                "Shortlisted (Agency)": "⭐",
                "Selected": "✅",
                "Rejected": "❌",
            }.get(r["status"], "📄")
            with st.expander(
                f"{badge} {r['candidate']} — {r['job_title']} | Match Score: {r['score']}% [{r['status']}]",
                expanded=False,
            ):
                sc_val = min(max(int(r["score"]), 0), 100)
                st.progress(sc_val / 100.0, text=f"Match Score: {sc_val}% • Experience: {r['experience']} yrs")
                st.markdown(f"**Email:** {r['email']}")
                if r["skills"]:
                    skill_pills = "".join(f'<span class="dts-pill">{sk}</span>' for sk in r["skills"])
                    st.markdown(f"**Extracted Skills:**<br>{skill_pills}", unsafe_allow_html=True)
                if r["summary"]:
                    st.markdown(f"**Profile Summary:** {r['summary']}")
                if r["reasoning"]:
                    st.info(f"**AI Match Reasoning:** {r['reasoning']}")
                st.divider()
                render_ai_email_composer(
                    app_id=r["id"],
                    candidate_name=r["candidate"],
                    candidate_email=r["email"],
                    job_title=r["job_title"],
                    company_name=r["company"],
                    skills=r["skills"],
                    ai_reasoning=r["reasoning"],
                    sender_role="consultancy",
                )

# ==============================================================================
# 3. SHORTLIST & FORWARD TO HR
# ==============================================================================
elif active_section == "Shortlist & Forward to HR":
    st.subheader("📤 Shortlist & Forward Candidates to HR")
    db = SessionLocal()
    try:
        screened_apps = (
            db.query(Application)
            .filter(
                Application.consultancy_user_id == agency["id"],
                Application.status.in_(["Screened", "Shortlisted (Agency)"]),
            )
            .order_by(Application.ai_match_score.desc())
            .all()
        )
        screened_list = [
            {
                "id": a.id,
                "candidate": a.candidate.full_name,
                "email": a.candidate.email,
                "job_title": a.job.title,
                "company_name": a.job.company_name,
                "skills": getattr(a.candidate, "skills", []) or [],
                "score": a.ai_match_score or 0,
                "status": a.status,
                "reasoning": getattr(a, "ai_match_reasoning", "") or "",
            }
            for a in screened_apps
        ]
    finally:
        db.close()

    if not screened_list:
        st.info("No screened candidates awaiting manual shortlisting right now.")
    else:
        for s in screened_list:
            with st.expander(f"⭐ {s['candidate']} — {s['job_title']} | AI Score: {s['score']}%", expanded=True):
                if s["skills"]:
                    skill_pills = "".join(f'<span class="dts-pill">{sk}</span>' for sk in s["skills"])
                    st.markdown(skill_pills, unsafe_allow_html=True)
                if s["reasoning"]:
                    st.write(s["reasoning"])
                if st.button("📨 Forward to HR Portal", key=f"fwd_{s['id']}", type="primary"):
                    db = SessionLocal()
                    try:
                        forward_candidate_to_hr(db=db, application_id=s["id"])
                        mail_log = trigger_auto_interview_invitation(
                            db=db,
                            application_id=s["id"],
                            candidate_name=s["candidate"],
                            candidate_email=s["email"],
                            job_title=s["job_title"],
                            company_name=s["company_name"],
                            skills=s["skills"],
                            ai_reasoning=s["reasoning"],
                        )
                        st.toast(f"Forwarded to HR & Interview Invitation: {mail_log.delivery_status}")
                        st.rerun()
                    finally:
                        db.close()

# ==============================================================================
# 4. APPLICATION HISTORY
# ==============================================================================
elif active_section == "Application History":
    st.subheader("🗂️ Complete Application History")
    db = SessionLocal()
    try:
        hist_apps = (
            db.query(Application)
            .filter(Application.consultancy_user_id == agency["id"])
            .order_by(Application.id.desc())
            .all()
        )
        raw_records = []
        for a in hist_apps:
            dt_val = (
                getattr(a, "created_at", None)
                or getattr(a, "applied_at", None)
                or getattr(a, "submitted_at", None)
            )
            year_str = str(dt_val.year) if dt_val else str(date.today().year)
            month_str = dt_val.strftime("%B") if dt_val else "Unknown"
            date_display = dt_val.strftime("%d %b %Y") if dt_val else "N/A"

            raw_records.append({
                "App ID": a.id,
                "Candidate": a.candidate.full_name,
                "Email": a.candidate.email,
                "Job Title": a.job.title,
                "Company": a.job.company_name,
                "Match Score": f"{a.ai_match_score}%" if a.ai_match_score else "Pending",
                "Status": a.status,
                "Applied Date": date_display,
                "Year": year_str,
                "Month": month_str,
            })
    finally:
        db.close()

    if not raw_records:
        st.info("No application records found.")
    else:
        with st.container(border=True):
            f1, f2, f3 = st.columns(3)

            max_future_year = max(date.today().year + 5, *(int(r["Year"]) for r in raw_records if r["Year"].isdigit()))
            all_years = ["All Years"] + [str(y) for y in range(max_future_year, 2021, -1)]
            selected_year = f1.selectbox("Filter by Year", all_years, key="hist_filter_year")

            all_months = [
                "All Months",
                "January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December",
            ]
            selected_month = f2.selectbox("Filter by Month", all_months, key="hist_filter_month")

            statuses_available = ["All Statuses"] + sorted({r["Status"] for r in raw_records})
            selected_status = f3.selectbox("Filter by Status", statuses_available, key="hist_filter_status")

        filtered_records = [
            r for r in raw_records
            if (selected_year == "All Years" or r["Year"] == selected_year)
            and (selected_month == "All Months" or r["Month"] == selected_month)
            and (selected_status == "All Statuses" or r["Status"] == selected_status)
        ]

        st.caption(f"Showing **{len(filtered_records)}** of **{len(raw_records)}** applications")

        if filtered_records:
            df_hist = pd.DataFrame(filtered_records)
            st.dataframe(df_hist, use_container_width=True, hide_index=True)

            csv_data = df_hist.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="⬇️ Download Filtered History (CSV)",
                data=csv_data,
                file_name=f"application_history_{selected_year.lower().replace(' ', '_')}_{selected_month.lower().replace(' ', '_')}.csv",
                mime="text/csv",
            )
        else:
            st.warning("No applications match the selected Year, Month, and Status filters.")

# ==============================================================================
# 5. COMMISSION TRACKER (CLIENT CONTRACT, COMPENSATION, EXPENSES & NET PROFIT)
# ==============================================================================
elif active_section == "Commission Tracker":
    st.subheader("💰 Placement Commission & Profit Tracker")

    # Auto-extend commissions table safely without modifying other modules or existing records
    with engine.begin() as conn:
        conn.execute(text("""
            ALTER TABLE commissions
            ADD COLUMN IF NOT EXISTS client_contract_lpa DOUBLE PRECISION DEFAULT 0.0,
            ADD COLUMN IF NOT EXISTS commission_mode VARCHAR(20) DEFAULT 'Percentage',
            ADD COLUMN IF NOT EXISTS fixed_commission_lakhs DOUBLE PRECISION DEFAULT 0.0,
            ADD COLUMN IF NOT EXISTS recruitment_expenses_lakhs DOUBLE PRECISION DEFAULT 0.0,
            ADD COLUMN IF NOT EXISTS amount_received_lakhs DOUBLE PRECISION DEFAULT 0.0;
        """))

    def _compute_financials(
        contract_lakhs: float,
        candidate_pkg_lakhs: float,
        mode: str,
        comm_pct: float,
        fixed_comm_lakhs: float,
        expenses_lakhs: float,
    ) -> dict:
        contract_val = max(0.0, float(contract_lakhs or 0.0))
        pkg_val = max(0.0, float(candidate_pkg_lakhs or 0.0))
        pct_val = max(0.0, float(comm_pct or 0.0))
        fixed_val = max(0.0, float(fixed_comm_lakhs or 0.0))
        exp_val = max(0.0, float(expenses_lakhs or 0.0))

        if mode == "Fixed":
            earned_comm_lakhs = round(fixed_val, 4)
        else:
            commission_base = contract_val if contract_val > 0 else pkg_val
            earned_comm_lakhs = round(commission_base * (pct_val / 100.0), 4)

        net_profit_lakhs = round(earned_comm_lakhs - exp_val, 4)
        contract_balance_lakhs = round(contract_val - pkg_val - exp_val, 4)

        return {
            "contract_lakhs": contract_val,
            "contract_inr": contract_val * 100000,
            "pkg_lakhs": pkg_val,
            "pkg_inr": pkg_val * 100000,
            "comm_lakhs": earned_comm_lakhs,
            "comm_inr": earned_comm_lakhs * 100000,
            "expenses_lakhs": exp_val,
            "expenses_inr": exp_val * 100000,
            "net_profit_lakhs": net_profit_lakhs,
            "net_profit_inr": net_profit_lakhs * 100000,
            "contract_balance_lakhs": contract_balance_lakhs,
            "contract_balance_inr": contract_balance_lakhs * 100000,
        }

    db = SessionLocal()
    try:
        # Auto-sync any 'Selected' applications missing a Commission record
        selected_apps = db.query(Application).filter(Application.status == "Selected").all()
        existing_app_ids = {
            r[0] for r in db.query(Commission.application_id).all() if r[0] is not None
        }

        created_any = False
        for s_app in selected_apps:
            if s_app.id not in existing_app_ids:
                job_obj = s_app.job
                pkg_lpa = float(getattr(job_obj, "max_salary_lpa", None) or 0.0)
                comm_pct = float(getattr(job_obj, "commission_percentage", None) or 0.0)
                comm_lakhs = round(pkg_lpa * (comm_pct / 100.0), 4)
                default_contract_lpa = round(pkg_lpa + comm_lakhs, 4)

                new_comm = Commission(
                    application_id=s_app.id,
                    consultancy_user_id=s_app.consultancy_user_id,
                    annual_package_lpa=pkg_lpa,
                    commission_percentage=comm_pct,
                    commission_amount_lakhs=comm_lakhs,
                    payment_status="Pending",
                )
                db.add(new_comm)
                db.flush()
                db.execute(
                    text("""
                        UPDATE commissions
                        SET client_contract_lpa = :contract_lpa,
                            commission_mode = 'Percentage',
                            fixed_commission_lakhs = 0.0,
                            recruitment_expenses_lakhs = 0.0,
                            amount_received_lakhs = 0.0
                        WHERE id = :cid
                    """),
                    {"contract_lpa": default_contract_lpa, "cid": new_comm.id},
                )
                created_any = True

        if created_any:
            db.commit()

        # Safely map consultancy IDs to names without risking an aborted transaction
        user_name_map = {}
        try:
            user_rows = db.execute(text("SELECT * FROM users")).mappings().all()
            for u_row in user_rows:
                uid = u_row.get("id")
                if uid is not None:
                    label = (
                        u_row.get("organization_name")
                        or u_row.get("company_name")
                        or u_row.get("full_name")
                        or u_row.get("name")
                        or u_row.get("email")
                        or f"Consultancy #{uid}"
                    )
                    user_name_map[uid] = label
        except Exception:
            db.rollback()
            user_name_map[agency["id"]] = (
                agency.get("organization_name")
                or agency.get("company_name")
                or agency.get("full_name")
                or agency.get("name")
                or "DentAssure Talent Solutions"
            )

        # Fetch extended financial columns
        ext_rows = db.execute(text("""
            SELECT id,
                   COALESCE(client_contract_lpa, 0.0),
                   COALESCE(commission_mode, 'Percentage'),
                   COALESCE(fixed_commission_lakhs, 0.0),
                   COALESCE(recruitment_expenses_lakhs, 0.0),
                   COALESCE(amount_received_lakhs, 0.0)
            FROM commissions
        """)).fetchall()
        ext_map = {
            row[0]: {
                "client_contract_lpa": float(row[1] or 0.0),
                "commission_mode": row[2] or "Percentage",
                "fixed_commission_lakhs": float(row[3] or 0.0),
                "recruitment_expenses_lakhs": float(row[4] or 0.0),
                "amount_received_lakhs": float(row[5] or 0.0),
            }
            for row in ext_rows
        }

        comms = db.query(Commission).order_by(Commission.id.desc()).all()
        comm_records = []

        for c in comms:
            app_obj = c.application
            job_obj = app_obj.job if app_obj else None
            cand_obj = app_obj.candidate if app_obj else None

            ext = ext_map.get(c.id, {})
            pkg_lpa = float(getattr(c, "annual_package_lpa", 0.0) or 0.0)
            comm_pct = float(getattr(c, "commission_percentage", 0.0) or 0.0)
            stored_comm_lakhs = float(getattr(c, "commission_amount_lakhs", 0.0) or 0.0)
            status = getattr(c, "payment_status", "Pending") or "Pending"
            paid_at_val = getattr(c, "paid_at", None)

            contract_lpa = ext.get("client_contract_lpa", 0.0)
            if contract_lpa <= 0.0 and (pkg_lpa > 0.0 or stored_comm_lakhs > 0.0):
                contract_lpa = round(pkg_lpa + stored_comm_lakhs, 4)

            comm_mode = ext.get("commission_mode", "Percentage")
            fixed_comm_lakhs = ext.get("fixed_commission_lakhs", 0.0)
            expenses_lakhs = ext.get("recruitment_expenses_lakhs", 0.0)
            received_lakhs = ext.get("amount_received_lakhs", 0.0)

            calc = _compute_financials(
                contract_lakhs=contract_lpa,
                candidate_pkg_lakhs=pkg_lpa,
                mode=comm_mode,
                comm_pct=comm_pct,
                fixed_comm_lakhs=fixed_comm_lakhs,
                expenses_lakhs=expenses_lakhs,
            )

            # Sync stored commission_amount_lakhs if dynamic recalculation differs
            if abs(calc["comm_lakhs"] - stored_comm_lakhs) > 1e-4:
                c.commission_amount_lakhs = calc["comm_lakhs"]
                db.commit()

            if status == "Paid" and received_lakhs <= 0.0:
                received_lakhs = calc["contract_lakhs"]

            consultancy_label = user_name_map.get(
                c.consultancy_user_id,
                agency.get("organization_name")
                or agency.get("company_name")
                or agency.get("full_name")
                or agency.get("name")
                or "DentAssure Talent Solutions",
            )

            comm_records.append({
                "id": c.id,
                "Consultancy": consultancy_label,
                "Candidate": cand_obj.full_name if cand_obj else "N/A",
                "Job Role": job_obj.title if job_obj else "N/A",
                "Hiring Company": job_obj.company_name if job_obj else "N/A",
                "Client Contract (Lakhs)": calc["contract_lakhs"],
                "Client Contract (INR)": calc["contract_inr"],
                "Candidate Package (LPA)": calc["pkg_lakhs"],
                "Candidate Package (INR)": calc["pkg_inr"],
                "Commission Mode": comm_mode,
                "Rate (%)": comm_pct,
                "Fixed Commission (Lakhs)": fixed_comm_lakhs,
                "Commission (Lakhs)": calc["comm_lakhs"],
                "Commission (INR)": calc["comm_inr"],
                "Expenses (Lakhs)": calc["expenses_lakhs"],
                "Expenses (INR)": calc["expenses_inr"],
                "Net Profit (Lakhs)": calc["net_profit_lakhs"],
                "Net Profit (INR)": calc["net_profit_inr"],
                "Contract Balance (INR)": calc["contract_balance_inr"],
                "Received (Lakhs)": received_lakhs,
                "Received (INR)": received_lakhs * 100000,
                "Status": status,
                "paid_at": paid_at_val,
            })
    finally:
        db.close()

    if not comm_records:
        st.info(
            "No placement commissions recorded yet. Once HR marks a forwarded candidate as **Selected**, "
            "the client contract, candidate package, commission, and profit details will automatically appear here."
        )
    else:
        # ----------------------------------------------------------------------
        # SIMPLIFIED FILTERS (Job Role & Payment Status Only)
        # ----------------------------------------------------------------------
        with st.container(border=True):
            st.markdown("#### 🔍 Filter Financial & Commission Records")
            f1, f2 = st.columns(2)

            role_opts = ["All Job Roles"] + sorted({r["Job Role"] for r in comm_records})
            status_opts_filter = ["All Statuses"] + sorted({r["Status"] for r in comm_records})

            sel_role = f1.selectbox("Job Role", role_opts, key="comm_flt_role")
            sel_status = f2.selectbox("Payment Status", status_opts_filter, key="comm_flt_status")

        filtered_comm = [
            r for r in comm_records
            if (sel_role == "All Job Roles" or r["Job Role"] == sel_role)
               and (sel_status == "All Statuses" or r["Status"] == sel_status)
        ]

        # ----------------------------------------------------------------------
        # REAL-TIME FINANCIAL SUMMARY KPIs (AUTO-RECALCULATED ON FILTER/EDIT)
        # ----------------------------------------------------------------------
        tot_contract_l = sum(r["Client Contract (Lakhs)"] for r in filtered_comm)
        tot_pkg_l = sum(r["Candidate Package (LPA)"] for r in filtered_comm)
        tot_comm_l = sum(r["Commission (Lakhs)"] for r in filtered_comm)
        tot_exp_l = sum(r["Expenses (Lakhs)"] for r in filtered_comm)
        tot_profit_l = sum(r["Net Profit (Lakhs)"] for r in filtered_comm)
        tot_received_l = sum(r["Received (Lakhs)"] for r in filtered_comm)
        tot_pending_l = max(0.0, tot_contract_l - tot_received_l)

        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("🏢 Client Contract Revenue", f"₹{tot_contract_l * 100000:,.0f}", f"{tot_contract_l:.2f} L")
        k2.metric("👤 Candidate Packages", f"₹{tot_pkg_l * 100000:,.0f}", f"{tot_pkg_l:.2f} L")
        k3.metric("💼 Consultancy Commission", f"₹{tot_comm_l * 100000:,.0f}", f"{tot_comm_l:.2f} L")
        k4.metric("🧾 Recruitment Expenses", f"₹{tot_exp_l * 100000:,.0f}", f"{tot_exp_l:.2f} L")
        k5.metric("📈 Actual Net Profit", f"₹{tot_profit_l * 100000:,.0f}", f"{tot_profit_l:.2f} L")

        p_col1, p_col2, p_col3 = st.columns(3)
        p_col1.caption(f"✅ **Payments Received:** ₹{tot_received_l * 100000:,.0f} ({tot_received_l:.2f} L)")
        p_col2.caption(f"⏳ **Pending Client Balance:** ₹{tot_pending_l * 100000:,.0f} ({tot_pending_l:.2f} L)")
        p_col3.caption(f"📋 **Filtered Records:** {len(filtered_comm)} of {len(comm_records)}")

        # ----------------------------------------------------------------------
        # CANDIDATE-WISE COMMISSION & PROFIT SUMMARY (CLEAN DATAFRAME + STATUS)
        # ----------------------------------------------------------------------
        if not filtered_comm:
            st.warning("No commission records match the selected filters.")
        else:
            cand_summary = {}
            for r in filtered_comm:
                cname = r["Candidate"]
                if cname not in cand_summary:
                    cand_summary[cname] = {
                        "Candidate": cname,
                        "Job Role": r["Job Role"],
                        "Client Company": r["Hiring Company"],
                        "Contract_INR": 0.0,
                        "Pkg_INR": 0.0,
                        "Comm_INR": 0.0,
                        "Exp_INR": 0.0,
                        "Profit_INR": 0.0,
                        "items": [],
                    }
                cand_summary[cname]["Contract_INR"] += r["Client Contract (INR)"]
                cand_summary[cname]["Pkg_INR"] += r["Candidate Package (INR)"]
                cand_summary[cname]["Comm_INR"] += r["Commission (INR)"]
                cand_summary[cname]["Exp_INR"] += r["Expenses (INR)"]
                cand_summary[cname]["Profit_INR"] += r["Net Profit (INR)"]
                cand_summary[cname]["items"].append(r)

            breakdown_title = (
                f"👤 Candidate Commission & Profit Breakdown — **{sel_role}**"
                if sel_role != "All Job Roles"
                else "👤 Candidate-Wise Commission & Profit Summary (All Roles)"
            )
            st.markdown(f"##### {breakdown_title}")

            rows_for_df = []
            for v in cand_summary.values():
                statuses = {item["Status"] for item in v["items"]}
                primary_status = next(iter(statuses)) if len(statuses) == 1 else "Mixed"
                status_badge = {
                    "Paid": "✅ Paid",
                    "Invoice Sent": "📨 Sent",
                    "Pending": "⏳ Pending",
                }.get(primary_status, f"⏳ {primary_status}")

                rows_for_df.append({
                    "Candidate": v["Candidate"],
                    "Job Role": v["Job Role"],
                    "Client Company": v["Client Company"],
                    "Client Contract": f"₹{v['Contract_INR']:,.0f}",
                    "Candidate Package": f"₹{v['Pkg_INR']:,.0f}",
                    "Total Commission": f"₹{v['Comm_INR']:,.0f}",
                    "Expenses": f"₹{v['Exp_INR']:,.0f}",
                    "Total Net Profit": f"₹{v['Profit_INR']:,.0f}",
                    "Status": status_badge,
                })

            st.dataframe(pd.DataFrame(rows_for_df), use_container_width=True, hide_index=True)

            # Compact Action Bar for Invoice Download & Payment Details
            act_c1, act_c2, act_c3 = st.columns([2.2, 1.3, 1.3], vertical_alignment="bottom")
            rec_labels = {
                f"COMM-{r['id']:03d} — {r['Candidate']} ({r['Job Role']}) [{r['Status']}]": r
                for r in filtered_comm
            }
            selected_label = act_c1.selectbox(
                "Select Placement for Invoice / Payment Details",
                list(rec_labels.keys()),
                key="selected_comm_action_item",
            )
            sel_item = rec_labels[selected_label]

            db_inv = SessionLocal()
            try:
                comm_record = db_inv.query(Commission).filter(Commission.id == sel_item["id"]).first()
                inv_obj = generate_commission_invoice_pdf(db_inv, comm_record)
                pdf_path = inv_obj.pdf_file_path
                inv_num = inv_obj.invoice_number
            finally:
                db_inv.close()

            with act_c2:
                if pdf_path and os.path.exists(pdf_path):
                    with open(pdf_path, "rb") as pdf_file:
                        st.download_button(
                            label="⬇️ Download Invoice",
                            data=pdf_file.read(),
                            file_name=f"{inv_num}.pdf",
                            mime="application/pdf",
                            key=f"tbl_dl_inv_{sel_item['id']}",
                            type="primary",
                            use_container_width=True,
                        )

            with act_c3:
                if st.button("💳 Payment & Profit Details", key=f"tbl_pay_btn_{sel_item['id']}",
                             use_container_width=True):
                    curr_open = st.session_state.get("open_pay_details_id")
                    st.session_state["open_pay_details_id"] = None if curr_open == sel_item["id"] else sel_item["id"]

            if st.session_state.get("open_pay_details_id") == sel_item["id"]:
                paid_str = sel_item["paid_at"].strftime("%d %b %Y, %I:%M %p") if sel_item[
                    "paid_at"] else "Not yet settled"
                with st.container(border=True):
                    p1, p2 = st.columns([5, 1])
                    p1.markdown(
                        f"**💳 Contract, Commission & Profit Breakdown — COMM-{sel_item['id']:03d} ({sel_item['Hiring Company']})**  \n"
                        f"**Client Contract:** ₹{sel_item['Client Contract (INR)']:,.2f} ({sel_item['Client Contract (Lakhs)']:.2f} L) &nbsp;|&nbsp; "
                        f"**Candidate Salary Package:** ₹{sel_item['Candidate Package (INR)']:,.2f} ({sel_item['Candidate Package (LPA)']:.2f} LPA)  \n"
                        f"**Commission ({sel_item['Commission Mode']}):** ₹{sel_item['Commission (INR)']:,.2f} &nbsp;|&nbsp; "
                        f"**Recruitment Expenses:** ₹{sel_item['Expenses (INR)']:,.2f} &nbsp;|&nbsp; "
                        f"**Actual Net Profit:** ₹{sel_item['Net Profit (INR)']:,.2f}  \n"
                        f"**GST (18% on Commission):** ₹{sel_item['Commission (INR)'] * 0.18:,.2f} &nbsp;|&nbsp; "
                        f"**Total Invoice (incl. GST):** ₹{sel_item['Commission (INR)'] * 1.18:,.2f}  \n"
                        f"**Payment Received:** ₹{sel_item['Received (INR)']:,.2f} &nbsp;|&nbsp; "
                        f"**Status:** {sel_item['Status']} &nbsp;|&nbsp; **Settled At:** {paid_str}"
                    )
                    if p2.button("✖ Close", key=f"close_pay_{sel_item['id']}", use_container_width=True):
                        st.session_state.pop("open_pay_details_id", None)
                        st.rerun()

            # ------------------------------------------------------------------
            # DOWNLOADABLE FINANCIAL & PROFIT SUMMARY REPORT (CSV)
            # ------------------------------------------------------------------
            report_df = pd.DataFrame([
                {
                    "Commission ID": f"COMM-{r['id']:03d}",
                    "Consultancy": r["Consultancy"],
                    "Client Company": r["Hiring Company"],
                    "Candidate": r["Candidate"],
                    "Job Role": r["Job Role"],
                    "Client Contract (INR)": round(r["Client Contract (INR)"], 2),
                    "Candidate Package (INR)": round(r["Candidate Package (INR)"], 2),
                    "Commission Mode": r["Commission Mode"],
                    "Commission Rate (%)": r["Rate (%)"] if r["Commission Mode"] == "Percentage" else 0.0,
                    "Consultancy Commission (INR)": round(r["Commission (INR)"], 2),
                    "Recruitment Expenses (INR)": round(r["Expenses (INR)"], 2),
                    "Actual Net Profit (INR)": round(r["Net Profit (INR)"], 2),
                    "GST 18% (INR)": round(r["Commission (INR)"] * 0.18, 2),
                    "Total Invoice incl. GST (INR)": round(r["Commission (INR)"] * 1.18, 2),
                    "Amount Received (INR)": round(r["Received (INR)"], 2),
                    "Payment Status": r["Status"],
                }
                for r in filtered_comm
            ])
            st.download_button(
                label="📊 Download Financial & Profit Report (CSV)",
                data=report_df.to_csv(index=False).encode("utf-8"),
                file_name=f"commission_profit_report_{date.today().isoformat()}.csv",
                mime="text/csv",
            )

            st.divider()

            # ------------------------------------------------------------------
            # CONFIGURE CONTRACT, SALARY PACKAGE, COMMISSION TYPE, EXPENSES & STATUS
            # ------------------------------------------------------------------
            st.markdown("#### ⚙️ Configure Financial Details, Commission Mode & Settlement Status")
            for r in filtered_comm:
                badge = {"Paid": "✅", "Invoice Sent": "📨", "Pending": "⏳"}.get(r["Status"], "📄")
                with st.expander(
                    f"{badge} COMM-{r['id']:03d} — {r['Candidate']} ({r['Job Role']} @ {r['Hiring Company']}) | Net Profit: ₹{r['Net Profit (INR)']:,.0f} [{r['Status']}]",
                    expanded=False,
                ):
                    c_row1_1, c_row1_2, c_row1_3 = st.columns(3)
                    new_contract_lpa = c_row1_1.number_input(
                        "Client Contract Amount (Lakhs)",
                        min_value=0.0,
                        value=float(r["Client Contract (Lakhs)"]),
                        step=0.25,
                        key=f"inp_contract_{r['id']}",
                    )
                    new_pkg_lpa = c_row1_2.number_input(
                        "Candidate Salary Package (LPA)",
                        min_value=0.0,
                        value=float(r["Candidate Package (LPA)"]),
                        step=0.25,
                        key=f"inp_pkg_{r['id']}",
                    )
                    new_expenses_lpa = c_row1_3.number_input(
                        "Recruitment Expenses (Lakhs)",
                        min_value=0.0,
                        value=float(r["Expenses (Lakhs)"]),
                        step=0.05,
                        key=f"inp_exp_{r['id']}",
                    )

                    c_row2_1, c_row2_2, c_row2_3 = st.columns(3)
                    mode_opts = ["Percentage", "Fixed"]
                    mode_idx = mode_opts.index(r["Commission Mode"]) if r["Commission Mode"] in mode_opts else 0
                    new_comm_mode = c_row2_1.selectbox(
                        "Commission Configuration Type",
                        mode_opts,
                        index=mode_idx,
                        key=f"inp_mode_{r['id']}",
                    )

                    if new_comm_mode == "Percentage":
                        new_comm_pct = c_row2_2.number_input(
                            "Commission Percentage (%)",
                            min_value=0.0,
                            max_value=100.0,
                            value=float(r["Rate (%)"]),
                            step=0.25,
                            key=f"inp_pct_{r['id']}",
                        )
                        new_fixed_lpa = float(r["Fixed Commission (Lakhs)"])
                    else:
                        default_fixed = (
                            float(r["Fixed Commission (Lakhs)"])
                            if float(r["Fixed Commission (Lakhs)"]) > 0
                            else float(r["Commission (Lakhs)"])
                        )
                        new_fixed_lpa = c_row2_2.number_input(
                            "Fixed Commission Amount (Lakhs)",
                            min_value=0.0,
                            value=default_fixed,
                            step=0.10,
                            key=f"inp_fixed_{r['id']}",
                        )
                        new_comm_pct = float(r["Rate (%)"])

                    status_opts = ["Pending", "Invoice Sent", "Paid"]
                    curr_idx = status_opts.index(r["Status"]) if r["Status"] in status_opts else 0
                    new_status = c_row2_3.selectbox(
                        "Payment Status",
                        status_opts,
                        index=curr_idx,
                        key=f"comm_status_{r['id']}",
                    )

                    # Live preview of recalculated figures before saving
                    preview = _compute_financials(
                        contract_lakhs=new_contract_lpa,
                        candidate_pkg_lakhs=new_pkg_lpa,
                        mode=new_comm_mode,
                        comm_pct=new_comm_pct,
                        fixed_comm_lakhs=new_fixed_lpa,
                        expenses_lakhs=new_expenses_lpa,
                    )

                    c_row3_1, c_row3_2 = st.columns([2, 1], vertical_alignment="bottom")
                    default_rcvd = (
                        preview["contract_lakhs"]
                        if new_status == "Paid" and float(r["Received (Lakhs)"]) <= 0
                        else float(r["Received (Lakhs)"])
                    )
                    new_received_lpa = c_row3_1.number_input(
                        "Payment Received from Client (Lakhs)",
                        min_value=0.0,
                        value=default_rcvd,
                        step=0.25,
                        key=f"inp_rcvd_{r['id']}",
                    )

                    st.caption(
                        f"🔄 **Live Calculation Preview:** "
                        f"Commission Earned: **₹{preview['comm_inr']:,.2f}** ({preview['comm_lakhs']:.2f} L) &nbsp;|&nbsp; "
                        f"Expenses: **₹{preview['expenses_inr']:,.2f}** &nbsp;|&nbsp; "
                        f"Actual Net Profit: **₹{preview['net_profit_inr']:,.2f}** ({preview['net_profit_lakhs']:.2f} L)"
                    )

                    if c_row3_2.button(
                        "💾 Save & Recalculate",
                        key=f"save_comm_{r['id']}",
                        type="primary",
                        use_container_width=True,
                    ):
                        db = SessionLocal()
                        try:
                            c_obj = db.query(Commission).filter(Commission.id == r["id"]).first()
                            if c_obj:
                                c_obj.annual_package_lpa = new_pkg_lpa
                                c_obj.commission_percentage = new_comm_pct
                                c_obj.commission_amount_lakhs = preview["comm_lakhs"]
                                c_obj.payment_status = new_status
                                if new_status=="Paid":
                                    resolved_received = (
                                        preview["contract_lakhs"]
                                        if new_received_lpa <= 0
                                        else new_received_lpa
                                )
                                else:
                                    resolved_received=(
                                        0.0
                                        if abs(new_received_lpa- float(r["Client Contract (Lakhs)"])) < 1e-4
                                        else new_received_lpa
                                    )
                                if new_status == "Paid" and not getattr(c_obj, "paid_at", None):
                                    c_obj.paid_at = datetime.now()
                                elif new_status != "Paid":
                                    c_obj.paid_at = None

                                db.execute(
                                    text("""
                                        UPDATE commissions
                                        SET client_contract_lpa = :contract_lpa,
                                            commission_mode = :comm_mode,
                                            fixed_commission_lakhs = :fixed_lpa,
                                            recruitment_expenses_lakhs = :exp_lpa,
                                            amount_received_lakhs = :rcvd_lpa
                                        WHERE id = :cid
                                    """),
                                    {
                                        "contract_lpa": new_contract_lpa,
                                        "comm_mode": new_comm_mode,
                                        "fixed_lpa": new_fixed_lpa,
                                        "exp_lpa": new_expenses_lpa,
                                        "rcvd_lpa": resolved_received,
                                        "cid": r["id"],
                                    },
                                )
                                db.commit()
                            st.success(
                                f"Updated COMM-{r['id']:03d} — Commission: ₹{preview['comm_inr']:,.0f} | "
                                f"Net Profit: ₹{preview['net_profit_inr']:,.0f}"
                            )
                            st.rerun()
                        except Exception as e:
                            db.rollback()
                            st.error(f"Could not update financial details: {e}")
                        finally:
                            db.close()