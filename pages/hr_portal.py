import os
import re
import streamlit as st
from db.connection import SessionLocal
from db.models import Job, Application, Interview, EmailLog
from services.recruitment_service import (
    log_interview_round,
    finalize_selection_and_commission,
)
from services.email_ai_service import trigger_stage_transition_email
from services.offer_letter_generator import generate_offer_letter_pdf
from utils.email_ui import render_ai_email_composer

# Verify HR session user
hr_user = st.session_state.get("hr_user")
if not hr_user:
    st.error("HR Manager profile not initialized.")
    st.stop()

INTERVIEW_ROUNDS = ["Assessment Round","Technical Round 1", "Managerial Round", "Final HR Round"]
ALL_HR_STATUSES = [
    "Forwarded to HR",
    "Assessment Round",
    "Technical Round 1",
    "Managerial Round",
    "Final HR Round",
    "Selected",
    "Offer Sent",
    "Rejected",
]


def _extract_email_from_text(text: str) -> str:
    if not text:
        return ""
    match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text)
    return match.group(0).strip() if match else ""


# 1. Global DentAssure Talent Solutions SaaS Theme
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    :root {
        --dts-bg: #F8FAFC;
        --dts-surface: #FFFFFF;
        --dts-navy: #0F172A;
        --dts-primary: #2563EB;
        --dts-primary-hover: #1D4ED8;
        --dts-primary-soft: #EFF6FF;
        --dts-border: #E2E8F0;
        --dts-text: #0F172A;
        --dts-muted: #64748B;
    }

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    .stApp, [data-testid="stAppViewContainer"] {
        background-color: var(--dts-bg) !important;
        color: var(--dts-text) !important;
    }

    [data-testid="stHeader"] {
        background: rgba(248, 250, 252, 0.85) !important;
        backdrop-filter: blur(8px);
        border-bottom: 1px solid var(--dts-border) !important;
    }

    .block-container {
        padding-top: 1.25rem !important;
        padding-bottom: 2rem !important;
        max-width: 1400px;
    }

    /* Elevated KPI Metric Cards */
    div[data-testid="stMetric"] {
        background: var(--dts-surface) !important;
        border: 1px solid var(--dts-border) !important;
        border-radius: 12px !important;
        padding: 16px 18px !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04) !important;
    }
    div[data-testid="stMetric"] label {
        color: var(--dts-muted) !important;
        font-weight: 600 !important;
        font-size: 0.82rem !important;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    div[data-testid="stMetricValue"] {
        color: var(--dts-navy) !important;
        font-size: 1.75rem !important;
        font-weight: 700 !important;
    }

    /* Crisp Expanders & Containers */
    [data-testid="stExpander"],
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: var(--dts-surface) !important;
        border: 1px solid var(--dts-border) !important;
        border-radius: 12px !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.03) !important;
    }
    [data-testid="stExpander"] summary {
        color: var(--dts-navy) !important;
        font-weight: 600 !important;
        padding: 0.75rem 1rem !important;
    }

    /* Primary & Secondary Buttons */
    .stButton > button[kind="primary"],
    button[kind="primaryFormSubmit"] {
        background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%) !important;
        color: #FFFFFF !important;
        border: none !important;
        border-radius: 9px !important;
        font-weight: 600 !important;
        box-shadow: 0 2px 6px rgba(37, 99, 235, 0.22) !important;
    }
    .stButton > button[kind="primary"]:hover,
    button[kind="primaryFormSubmit"]:hover {
        background: linear-gradient(135deg, #1D4ED8 0%, #1E40AF 100%) !important;
    }

    /* Pill Badges */
    .dts-skill-pill {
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
        margin: 0 6px 6px 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# 2. Load Forwarded Candidates & Hiring Metrics from PostgreSQL
open_jobs_count = 0
hr_rows = []
db = SessionLocal()
try:
    open_jobs_count = db.query(Job).filter(Job.status == "Open").count()
    hr_apps = (
        db.query(Application)
        .filter(
            Application.job.has(Job.hr_user_id == hr_user.get("id")),
            Application.status.in_(ALL_HR_STATUSES),
        )
        .order_by(Application.ai_match_score.desc())
        .all()
    )
    for a in hr_apps:
        candidate = a.candidate
        job = a.job
        hr_rows.append(
            {
                "id": a.id,
                "candidate_name": getattr(candidate, "full_name", "") or "",
                "candidate_email": getattr(candidate, "email", "") or "",
                "raw_resume_text": getattr(candidate, "raw_resume_text", "") or "",
                "phone": getattr(candidate, "phone", "") or "",
                "experience": getattr(candidate, "total_experience_years", 0) or 0,
                "skills": getattr(candidate, "skills", []) or [],
                "score": a.ai_match_score or 0,
                "reasoning": getattr(a, "ai_match_reasoning", "") or "",
                "status": a.status,
                "offered_salary_lpa": getattr(a, "offered_salary_lpa", None) or 0.0,
                "job_title": getattr(job, "title", "") or "",
                "company_name": getattr(job, "company_name", "") or "",
                "max_salary_lpa": getattr(job, "max_salary_lpa", None) or 10.0,
            }
        )
except Exception as e:
    st.error(f"Database error: {e}")
finally:
    db.close()


# 3. Branded Header — DentAssure Talent Solutions
st.markdown(
    """
    <div style="background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 62%, #2563EB 100%);
                color: #FFFFFF; padding: 1.4rem 1.75rem; border-radius: 14px; margin-bottom: 18px;
                box-shadow: 0 4px 14px rgba(30, 58, 138, 0.16);">
        <span style="background: rgba(255,255,255,0.15); color: #DBEAFE; font-size: 0.72rem;
                     font-weight: 700; letter-spacing: 0.07em; text-transform: uppercase;
                     padding: 3px 10px; border-radius: 999px;">
            Client HR &amp; Hiring Manager Portal
        </span>
        <h1 style="margin: 8px 0 4px 0; padding: 0; font-size: 1.85rem; font-weight: 700; color: #FFFFFF !important; line-height: 1.2;">
            DentAssure Talent Solutions
        </h1>
        <p style="margin: 0; font-size: 0.93rem; color: #CBD5E1; font-weight: 400;">
            Shortlisted Candidate Review &bull; Interview Scheduling &bull; Final Offer Decisions
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

# 4. Hiring KPIs
in_interview_count = sum(
    1
    for r in hr_rows
    if r["status"] in INTERVIEW_ROUNDS or r["status"] == "Interview Scheduled"
)
awaiting_count = sum(1 for r in hr_rows if r["status"] == "Forwarded to HR")
selected_count = sum(1 for r in hr_rows if r["status"] in ("Selected", "Offer Sent"))

metric_cols = st.columns(4)
metric_cols[0].metric("💼 Open Mandates", open_jobs_count)
metric_cols[1].metric("⏳ Awaiting HR Review", awaiting_count)
metric_cols[2].metric("🗓️ In Interview", in_interview_count)
metric_cols[3].metric("✅ Selected / Offered", selected_count)

st.divider()
# --- HR MODULE: ASSESSMENTS (Additive Module — Existing Candidate Pipeline Below Is Unchanged) ---
hr_active_module = st.session_state.get("hr_nav", "Candidate Pipeline")

if hr_active_module == "Assessments":
    import base64
    from db.models import AssessmentSubmission

    st.subheader("📝 Candidate Assessments")
    st.caption(
        "Send role-based assessment links, review candidate PDF submissions stored in PostgreSQL, and send next-step emails."
    )

    if not hr_rows:
        st.info("No candidates available in your HR pipeline yet.")
        st.stop()

    # Load all assessment submissions mapped by application_id
    db = SessionLocal()
    submissions_map = {}
    try:
        all_subs = (
            db.query(AssessmentSubmission)
            .filter(AssessmentSubmission.application_id.in_([r["id"] for r in hr_rows]))
            .all()
        )
        for s in all_subs:
            submissions_map[s.application_id] = s
    finally:
        db.close()

    # Filter bar
    af1, af2 = st.columns([1.4, 1.0])
    assess_search = af1.text_input(
        "Search Candidate or Role",
        placeholder="Type candidate name or job title...",
        key="hr_assess_mod_search",
    ).strip().lower()
    assess_status_filter = af2.selectbox(
        "Filter by Assessment Status",
        ["All", "Submitted (PDF Ready)", "Pending Upload", "Not Sent Yet"],
        key="hr_assess_mod_status",
    )

    hr_display_name = hr_user.get("name", "Ananya Sharma")
    hr_display_email = hr_user.get("email", "hr@dentassure.com")
    hr_contact_line = f"{hr_display_email} | DentAssure Talent Solutions"

    matched_any = False
    for row in hr_rows:
        sub = submissions_map.get(row["id"])
        if sub and sub.status == "Submitted" and sub.pdf_data:
            sub_badge = "✅ Submitted (PDF Ready)"
        elif sub and sub.status == "Pending":
            sub_badge = "⏳ Pending Upload"
        else:
            sub_badge = "📤 Not Sent Yet"

        if assess_status_filter != "All" and not sub_badge.endswith(assess_status_filter):
            continue
        if assess_search and assess_search not in f"{row['candidate_name']} {row['job_title']}".lower():
            continue

        matched_any = True
        cand_email = row["candidate_email"] or _extract_email_from_text(row["raw_resume_text"])
        default_assess_url = f"http://localhost:8501/?portal=assessment&app_id={row['id']}"

        with st.expander(
            f"{sub_badge} | {row['candidate_name']} — {row['job_title']} ({row['company_name']})",
            expanded=(sub is not None and sub.status == "Submitted"),
        ):
            # 1. If candidate uploaded PDF, display Download + Inline PDF Preview + Next Action Email
            if sub and sub.status == "Submitted" and sub.pdf_data:
                sub_time = (
                    sub.submitted_at.strftime("%d %b %Y, %I:%M %p UTC")
                    if sub.submitted_at
                    else "Recorded"
                )
                st.success(
                    f"**Submitted File:** `{sub.pdf_filename}` • **Submitted At:** {sub_time}"
                )

                dl_col, act_col = st.columns([1.2, 2.2])
                with dl_col:
                    st.download_button(
                        label=f"⬇️ Download PDF ({sub.pdf_filename})",
                        data=bytes(sub.pdf_data),
                        file_name=sub.pdf_filename or f"assessment_{row['id']}.pdf",
                        mime="application/pdf",
                        type="primary",
                        key=f"mod_dl_pdf_{row['id']}",
                        use_container_width=True,
                    )

                b64_pdf = base64.b64encode(bytes(sub.pdf_data)).decode("utf-8")
                st.markdown(
                    f'<iframe src="data:application/pdf;base64,{b64_pdf}" width="100%" height="550" '
                    f'style="border: 1px solid #E2E8F0; border-radius: 10px; margin: 8px 0 14px 0;"></iframe>',
                    unsafe_allow_html=True,
                )

                # Quick HR Decision & Email right under the PDF
                st.markdown("#### ✉️ Send Follow-Up Email Based on Assignment")
                dec_col1, dec_col2 = st.columns([1.2, 2.0])
                with dec_col1:
                    next_action = st.selectbox(
                        "Decision After Review",
                        ["Shortlist for Technical Round 1", "Reject Candidate"],
                        key=f"mod_assess_decision_{row['id']}",
                    )
                with dec_col2:
                    review_note = st.text_input(
                        "HR Feedback / Next Step Note",
                        placeholder="e.g., Great architecture design! Advancing you to Technical Round 1.",
                        key=f"mod_assess_note_{row['id']}",
                    )

                if st.button(
                    "📨 Update Stage & Send Email to Candidate",
                    key=f"mod_assess_send_decision_{row['id']}",
                    type="primary",
                    use_container_width=True,
                ):
                    if not cand_email or "@" not in cand_email:
                        st.error("Valid candidate email not found.")
                    else:
                        db = SessionLocal()
                        try:
                            app_obj = db.query(Application).filter(Application.id == row["id"]).first()
                            if next_action == "Shortlist for Technical Round 1":
                                if app_obj:
                                    app_obj.status = "Technical Round 1"
                                mail_log = trigger_stage_transition_email(
                                    db=db,
                                    application_id=row["id"],
                                    candidate_name=row["candidate_name"],
                                    candidate_email=cand_email,
                                    job_title=row["job_title"],
                                    company_name=row["company_name"],
                                    stage="Technical Round 1",
                                    skills=row["skills"],
                                    ai_reasoning=row["reasoning"],
                                    sender_role="hr_manager",
                                    schedule_notes=review_note or "Congratulations on clearing the practical assessment!",
                                    hr_name=hr_display_name,
                                    hr_title="HR Manager",
                                    hr_contact=hr_contact_line,
                                )
                            else:
                                finalize_selection_and_commission(
                                    db=db,
                                    application_id=row["id"],
                                    decision="Rejected",
                                    offered_ctc_lpa=0.0,
                                )
                                mail_log = trigger_stage_transition_email(
                                    db=db,
                                    application_id=row["id"],
                                    candidate_name=row["candidate_name"],
                                    candidate_email=cand_email,
                                    job_title=row["job_title"],
                                    company_name=row["company_name"],
                                    stage="Rejected",
                                    skills=row["skills"],
                                    schedule_notes=review_note,
                                    sender_role="hr_manager",
                                )
                            db.commit()
                            st.success(
                                f"Updated to **{next_action}** and emailed {cand_email} "
                                f"({mail_log.delivery_status if mail_log else 'Logged'})."
                            )
                            st.rerun()
                        except Exception as e:
                            st.error(f"Error updating candidate: {e}")
                        finally:
                            db.close()

            # 2. Send / Resend Assessment Link Section
            with st.expander("🔗 Send / Resend Assessment Link to Candidate", expanded=(sub is None)):
                c1, c2 = st.columns(2)
                with c1:
                    to_email = st.text_input(
                        "Candidate Email",
                        value=cand_email,
                        key=f"mod_send_email_{row['id']}",
                    )
                    deadline_dt = st.date_input(
                        "Deadline Date",
                        key=f"mod_send_date_{row['id']}",
                    )
                with c2:
                    link_val = st.text_input(
                        "Direct Assessment Link",
                        value=default_assess_url,
                        key=f"mod_send_link_{row['id']}",
                    )
                    deadline_tm = st.text_input(
                        "Deadline Time",
                        value="06:00 PM IST",
                        key=f"mod_send_time_{row['id']}",
                    )

                if st.button(
                    "📨 Send Assessment Email",
                    key=f"mod_send_btn_{row['id']}",
                    type="primary",
                    use_container_width=True,
                ):
                    if not to_email or "@" not in to_email:
                        st.error("Please enter a valid candidate email.")
                    else:
                        db = SessionLocal()
                        try:
                            fmt_date = deadline_dt.strftime("%d %b %Y")
                            app_obj = db.query(Application).filter(Application.id == row["id"]).first()
                            if app_obj:
                                app_obj.status = "Assessment Round"
                            mail_log = trigger_stage_transition_email(
                                db=db,
                                application_id=row["id"],
                                candidate_name=row["candidate_name"],
                                candidate_email=to_email.strip(),
                                job_title=row["job_title"],
                                company_name=row["company_name"],
                                stage="Assessment Round",
                                skills=row["skills"],
                                ai_reasoning=row["reasoning"],
                                sender_role="hr_manager",
                                interview_date=fmt_date,
                                interview_time=deadline_tm,
                                duration="Role-Based Practical Assessment",
                                interviewer_name="DentAssure Assessment Portal",
                                interview_format="Online Assessment (PDF Upload)",
                                meeting_link_or_location=link_val.strip(),
                                schedule_notes=f"Open the assessment link, complete the role-specific task without switching tabs, and upload your PDF before {fmt_date} at {deadline_tm}.",
                                hr_name=hr_display_name,
                                hr_title="HR Manager",
                                hr_contact=hr_contact_line,
                            )
                            db.commit()
                            st.success(
                                f"Assessment link sent to {to_email} ({mail_log.delivery_status if mail_log else 'Logged'})."
                            )
                            st.rerun()
                        except Exception as e:
                            st.error(f"Could not send assessment email: {e}")
                        finally:
                            db.close()

    if not matched_any:
        st.warning("No candidates match the selected assessment filter.")

    st.stop()
# 5. Candidate Pipeline with Filters
st.subheader("🧭 Candidate Pipeline")
st.caption("Shortlisted candidates forwarded by DentAssure Talent Solutions for your open positions.")

if not hr_rows:
    st.info("No candidates have been forwarded to HR yet.")
else:
    with st.container(border=True):
        f1, f2, f3 = st.columns([1.6, 1.2, 1.2])
        search_cand = f1.text_input(
            "Search Candidate or Skill",
            placeholder="Name, skill, or role...",
        ).strip().lower()
        role_filter = f2.selectbox(
            "Filter by Job Role",
            ["All Job Roles"] + sorted({r["job_title"] for r in hr_rows if r["job_title"]}),
        )
        stage_filter = f3.selectbox(
            "Filter by Pipeline Stage",
            ["All Stages"] + ALL_HR_STATUSES,
        )

    filtered_hr = []
    for r in hr_rows:
        if role_filter != "All Job Roles" and r["job_title"] != role_filter:
            continue
        if stage_filter != "All Stages" and r["status"] != stage_filter:
            continue
        if search_cand:
            blob = f"{r['candidate_name']} {r['job_title']} {' '.join(r['skills'])}".lower()
            if search_cand not in blob:
                continue
        filtered_hr.append(r)

    if not filtered_hr:
        st.warning("No candidates match the selected filters.")
    else:
        hr_display_name = hr_user.get("name", "Ananya Sharma")
        hr_display_email = hr_user.get("email", "hr@dentassure.com")
        hr_contact_line = f"{hr_display_email} | DentAssure Talent Solutions"

        for row in filtered_hr:
            candidate_email = row["candidate_email"] or _extract_email_from_text(
                row["raw_resume_text"]
            )
            status_icon = {
                "Forwarded to HR": "📥",
                "Assessment Round": "📝",
                "Technical Round 1": "💻",
                "Managerial Round": "🗣️",
                "Final HR Round": "🤝",
                "Selected": "✅",
                "Offer Sent": "📨",
                "Rejected": "❌",
            }.get(row["status"], "👤")

            with st.expander(
                f"{status_icon} {row['candidate_name']} — {row['job_title']} ({row['company_name']}) | AI Score: {row['score']}% [{row['status']}]",
                expanded=False,
            ):
                sc_val = min(max(int(row["score"]), 0), 100)
                st.progress(sc_val / 100.0, text=f"AI Match Score: {sc_val}% • Experience: {row['experience']} years")

                st.markdown(
                    f'<div style="margin: 6px 0 8px 0;">'
                    f'<span class="dts-meta-chip">✉️ {candidate_email or "No email"}</span>'
                    f'<span class="dts-meta-chip">📞 {row["phone"] or "No phone"}</span>'
                    f'<span class="dts-meta-chip">🏢 {row["company_name"] or "—"}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

                if row["skills"]:
                    pills_html = "".join(f'<span class="dts-skill-pill">{sk}</span>' for sk in row["skills"])
                    st.markdown(f"**Extracted Skills:**<br>{pills_html}", unsafe_allow_html=True)

                if row["reasoning"]:
                    st.info(f"**🤖 AI Screening Assessment:** {row['reasoning']}")

                tab_assessment,tab_schedule, tab_decision, tab_email, tab_history, tab_resume = st.tabs(
                    ["📝 Assessment Round","📅 Schedule Interview", "✅ Send Offer / Decision", "✉️ AI Email Composer", "📜 Logs & History",
                     "📄 Candidate Resume"]
                )

                with tab_resume:
                    import os
                    import base64

                    db = SessionLocal()
                    try:
                        app_obj = (
                            db.query(Application)
                            .filter(Application.id == row["id"])
                            .first()
                        )
                        cand = app_obj.candidate if app_obj else None
                        file_path = getattr(cand, "resume_file_path", None) if cand else None
                        raw_text = (getattr(cand, "raw_resume_text", "") or "").strip() if cand else ""
                    finally:
                        db.close()

                    st.markdown(f"#### 📄 Resume — {row['candidate_name']}")

                    if file_path and os.path.exists(file_path):
                        file_name = os.path.basename(file_path)
                        with open(file_path, "rb") as f:
                            file_bytes = f.read()

                        st.download_button(
                            label=f"⬇️ Download Original Resume ({file_name})",
                            data=file_bytes,
                            file_name=file_name,
                            mime="application/pdf" if file_path.lower().endswith(
                                ".pdf") else "application/octet-stream",
                            type="primary",
                            key=f"hr_dl_resume_{row['id']}",
                        )

                        # Render inline PDF preview directly in the HR Portal
                        if file_path.lower().endswith(".pdf"):
                            b64_pdf = base64.b64encode(file_bytes).decode("utf-8")
                            pdf_viewer = f'<iframe src="data:application/pdf;base64,{b64_pdf}" width="100%" height="650" style="border: 1px solid #E2E8F0; border-radius: 10px;"></iframe>'
                            st.markdown(pdf_viewer, unsafe_allow_html=True)
                        elif raw_text:
                            st.text_area(
                                "Extracted Resume Text",
                                value=raw_text,
                                height=450,
                                disabled=True,
                                key=f"hr_resume_txt_{row['id']}",
                            )
                    elif raw_text:
                        st.info("Original file not found on disk—showing extracted resume text:")
                        st.text_area(
                            "Extracted Resume Text",
                            value=raw_text,
                            height=450,
                            disabled=True,
                            key=f"hr_resume_txt_fallback_{row['id']}",
                        )
                    else:
                        st.warning("No resume file or extracted text is available for this candidate.")

                with tab_assessment:
                    st.markdown(f"#### 📝 Online Proctored Assessment — {row['candidate_name']}")
                    st.caption(
                        "Provide the assessment link and submission deadline. Clicking send will update the candidate's stage to Assessment Round and email the details."
                    )

                    a_col1, a_col2 = st.columns(2)
                    with a_col1:
                        assess_cand_email = st.text_input(
                            "Candidate Email",
                            value=candidate_email or "",
                            placeholder="candidate@email.com",
                            key=f"hr_assess_email_{row['id']}",
                        )
                        assess_deadline_date = st.date_input(
                            "Submission Deadline Date",
                            key=f"hr_assess_date_{row['id']}",
                        )
                    with a_col2:
                        assess_link = st.text_input(
                            "Assessment Link",
                            placeholder="https://your-assessment-portal.com/test/...",
                            key=f"hr_assess_link_{row['id']}",
                        )
                        assess_deadline_time = st.text_input(
                            "Submission Deadline Time",
                            value="06:00 PM IST",
                            key=f"hr_assess_time_{row['id']}",
                        )

                    assess_instructions = st.text_input(
                        "Proctoring / Test Instructions (Optional)",
                        value="Proctored exam: Webcam & fullscreen required. Do not switch tabs. Link expires after the deadline.",
                        key=f"hr_assess_notes_{row['id']}",
                    )

                    if st.button(
                            "📨 Send Assessment Link & Deadline",
                            key=f"hr_send_assess_btn_{row['id']}",
                            type="primary",
                            use_container_width=True,
                    ):
                        final_assess_email = (assess_cand_email or candidate_email or "").strip()
                        if not final_assess_email or "@" not in final_assess_email:
                            st.error("Please enter a valid candidate email address.")
                        elif not assess_link.strip():
                            st.error("Please enter the Assessment Link before sending.")
                        else:
                            db = SessionLocal()
                            try:
                                formatted_deadline_date = assess_deadline_date.strftime("%d %b %Y")
                                deadline_summary = (
                                        f"Deadline: {formatted_deadline_date} at {assess_deadline_time} | "
                                        f"Link: {assess_link.strip()}"
                                        + (f" | {assess_instructions}" if assess_instructions else "")
                                )

                                log_interview_round(
                                    db=db,
                                    application_id=row["id"],
                                    round_name="Assessment Round",
                                    interviewer_name="Automated Proctored Assessment",
                                    status="Scheduled",
                                    feedback_notes=deadline_summary,
                                )

                                app_obj = (
                                    db.query(Application)
                                    .filter(Application.id == row["id"])
                                    .first()
                                )
                                if app_obj:
                                    app_obj.status = "Assessment Round"
                                    if app_obj.candidate and app_obj.candidate.email != final_assess_email:
                                        app_obj.candidate.email = final_assess_email

                                mail_log = trigger_stage_transition_email(
                                    db=db,
                                    application_id=row["id"],
                                    candidate_name=row["candidate_name"],
                                    candidate_email=final_assess_email,
                                    job_title=row["job_title"],
                                    company_name=row["company_name"],
                                    stage="Assessment Round",
                                    skills=row["skills"],
                                    ai_reasoning=row["reasoning"],
                                    sender_role="hr_manager",
                                    interview_date=formatted_deadline_date,
                                    interview_time=assess_deadline_time,
                                    duration="Proctored Online Assessment",
                                    interviewer_name="DentAssure Assessment Portal",
                                    interview_format="Online Proctored Test",
                                    meeting_link_or_location=assess_link.strip(),
                                    schedule_notes=f"Submission Deadline: {formatted_deadline_date} at {assess_deadline_time}. {assess_instructions}",
                                    hr_name=hr_display_name,
                                    hr_title="HR Manager",
                                    hr_contact=hr_contact_line,
                                )
                                db.commit()
                                st.success(
                                    f"Assessment invite sent to {final_assess_email} "
                                    f"(Deadline: {formatted_deadline_date} at {assess_deadline_time}) — "
                                    f"Email: {mail_log.delivery_status if mail_log else 'Logged'}."
                                )
                                st.rerun()
                            except Exception as e:
                                st.error(f"Could not send assessment invite: {e}")
                            finally:
                                db.close()

                with tab_schedule:
                    with st.form(f"hr_stage_form_{row['id']}"):
                        s_col1, s_col2, s_col3 = st.columns(3)
                        with s_col1:
                            next_stage = st.selectbox(
                                "Interview Stage",
                                INTERVIEW_ROUNDS,
                                key=f"hr_stage_select_{row['id']}",
                            )
                            interviewer = st.text_input(
                                "Interviewer Name",
                                value="Senior Technical Panel",
                                key=f"hr_interviewer_{row['id']}",
                            )
                        with s_col2:
                            int_date = st.date_input(
                                "Date",
                                key=f"hr_date_{row['id']}",
                            )
                            int_format = st.selectbox(
                                "Format",
                                ["Video call", "In person", "Phone"],
                                key=f"hr_format_{row['id']}",
                            )
                        with s_col3:
                            int_time = st.text_input(
                                "Time & Time Zone",
                                value="11:00 AM IST",
                                key=f"hr_time_{row['id']}",
                            )
                            int_duration = st.selectbox(
                                "Duration",
                                ["30 Minutes", "45 Minutes", "60 Minutes", "90 Minutes"],
                                index=1,
                                key=f"hr_duration_{row['id']}",
                            )

                        m_col1, m_col2 = st.columns([1, 1.4])
                        with m_col1:
                            target_candidate_email = st.text_input(
                                "Candidate Email",
                                value=candidate_email or "",
                                placeholder="candidate@email.com",
                                key=f"hr_cand_email_{row['id']}",
                            )
                        with m_col2:
                            meeting_link_or_loc = st.text_input(
                                "Meeting Link or Location",
                                placeholder="e.g., https://meet.google.com/abc-defg-hij or Office Address",
                                key=f"hr_schedule_{row['id']}",
                            )

                        feedback_notes = st.text_area(
                            "Internal Panel Notes (optional)",
                            height=70,
                            key=f"hr_feedback_{row['id']}",
                        )
                        stage_btn = st.form_submit_button(
                            "📅 Log Round & Send Interview Invite",
                            type="primary",
                            use_container_width=True,
                        )
                    if stage_btn:
                        final_cand_email = (target_candidate_email or candidate_email or "").strip()
                        if not final_cand_email or "@" not in final_cand_email:
                            st.error("Please enter a valid candidate email address before sending the invite.")
                        else:
                            db = SessionLocal()
                            try:
                                formatted_date = int_date.strftime("%d %b %Y")
                                combined_notes = (
                                        f"{formatted_date} at {int_time} ({int_format}) | "
                                        f"Link/Location: {meeting_link_or_loc}"
                                        + (f"\n{feedback_notes}" if feedback_notes else "")
                                )
                                log_interview_round(
                                    db=db,
                                    application_id=row["id"],
                                    round_name=next_stage,
                                    interviewer_name=interviewer,
                                    status="Scheduled",
                                    feedback_notes=combined_notes,
                                )
                                app_obj = (
                                    db.query(Application)
                                    .filter(Application.id == row["id"])
                                    .first()
                                )
                                if app_obj:
                                    app_obj.status = next_stage
                                    if app_obj.candidate and app_obj.candidate.email != final_cand_email:
                                        app_obj.candidate.email = final_cand_email

                                mail_log = trigger_stage_transition_email(
                                    db=db,
                                    application_id=row["id"],
                                    candidate_name=row["candidate_name"],
                                    candidate_email=final_cand_email,
                                    job_title=row["job_title"],
                                    company_name=row["company_name"],
                                    stage=next_stage,
                                    skills=row["skills"],
                                    ai_reasoning=row["reasoning"],
                                    sender_role="hr_manager",
                                    interview_date=formatted_date,
                                    interview_time=int_time,
                                    duration=int_duration,
                                    interviewer_name=interviewer,
                                    interview_format=int_format,
                                    meeting_link_or_location=meeting_link_or_loc,
                                    hr_name=hr_display_name,
                                    hr_title="HR Manager",
                                    hr_contact=hr_contact_line,
                                )
                                db.commit()
                                st.toast(
                                    f"{next_stage} logged for {final_cand_email}. "
                                    f"Email: {mail_log.delivery_status if mail_log else 'not sent'}"
                                )
                                st.rerun()
                            except Exception as e:
                                st.error(f"Could not log interview round: {e}")
                            finally:
                                db.close()

                with tab_decision:
                    decision_options = ["Send Offer", "Rejected"]
                    decision = st.selectbox(
                        "HR Action / Decision",
                        decision_options,
                        key=f"hr_decision_select_{row['id']}",
                    )

                    if decision == "Send Offer":
                        d_c1, d_c2 = st.columns(2)
                        with d_c1:
                            default_ctc = float(row["offered_salary_lpa"] or row["max_salary_lpa"] or 10.0)
                            offered_ctc = st.number_input(
                                "Offered Annual CTC (LPA)",
                                min_value=0.5,
                                value=default_ctc,
                                step=0.5,
                                key=f"hr_ctc_{row['id']}",
                            )
                            joining_date_val = st.date_input(
                                "Proposed Date of Joining",
                                key=f"hr_join_date_{row['id']}",
                            )
                        with d_c2:
                            work_location_val = st.text_input(
                                "Work Location",
                                value="Hyderabad, Telangana (Hybrid)",
                                key=f"hr_work_loc_{row['id']}",
                            )
                            acceptance_deadline_val = st.date_input(
                                "Offer Acceptance Deadline",
                                key=f"hr_acc_deadline_{row['id']}",
                            )

                        uploaded_offer_pdf = st.file_uploader(
                            "Upload Finalized Offer Letter PDF (Optional — auto-generates if left empty)",
                            type=["pdf"],
                            key=f"hr_offer_pdf_{row['id']}",
                        )
                        offer_notes = st.text_input(
                            "Additional Offer Letter Clause (Optional)",
                            placeholder="e.g., Standard 6-month probation period applies",
                            key=f"hr_decision_notes_{row['id']}",
                        )

                        if st.button(
                            "📨 Send Offer & Attach PDF",
                            key=f"hr_send_offer_btn_{row['id']}",
                            type="primary",
                            use_container_width=True,
                        ):
                            os.makedirs("offer_letters", exist_ok=True)
                            if uploaded_offer_pdf is not None:
                                custom_pdf_path = os.path.abspath(
                                    os.path.join("offer_letters", f"DTS-OFR-2026-{row['id']:04d}.pdf")
                                )
                                with open(custom_pdf_path, "wb") as f:
                                    f.write(uploaded_offer_pdf.getvalue())
                                finalized_pdf_path = custom_pdf_path
                            else:
                                finalized_pdf_path = os.path.abspath(
                                    generate_offer_letter_pdf(
                                        application_id=row["id"],
                                        candidate_name=row["candidate_name"],
                                        candidate_email=candidate_email,
                                        job_title=row["job_title"],
                                        company_name=row["company_name"],
                                        offered_ctc_lpa=offered_ctc,
                                        joining_date=joining_date_val.strftime("%d %b %Y"),
                                        work_location=work_location_val,
                                        additional_terms=offer_notes,
                                    )
                                )

                            if not finalized_pdf_path or not os.path.exists(finalized_pdf_path) or os.path.getsize(
                                    finalized_pdf_path) == 0:
                                st.error("Offer Letter PDF is missing or empty. Email was not sent.")
                            else:
                                db = SessionLocal()
                                try:
                                    finalize_selection_and_commission(
                                        db=db,
                                        application_id=row["id"],
                                        decision="Selected",
                                        offered_ctc_lpa=offered_ctc,
                                    )
                                    app_obj = (
                                        db.query(Application)
                                        .filter(Application.id == row["id"])
                                        .first()
                                    )
                                    if app_obj:
                                        app_obj.offered_salary_lpa = offered_ctc
                                        app_obj.status = "Offer Sent"

                                    mail_log = trigger_stage_transition_email(
                                        db=db,
                                        application_id=row["id"],
                                        candidate_name=row["candidate_name"],
                                        candidate_email=candidate_email,
                                        job_title=row["job_title"],
                                        company_name=row["company_name"],
                                        stage="Send Offer",
                                        offered_ctc_lpa=offered_ctc,
                                        joining_date=joining_date_val.strftime("%d %b %Y"),
                                        work_location=work_location_val,
                                        acceptance_deadline=acceptance_deadline_val.strftime("%d %b %Y"),
                                        offer_pdf_path=finalized_pdf_path,
                                        schedule_notes=offer_notes,
                                        sender_role="hr_manager",
                                        hr_name=hr_display_name,
                                        hr_title="HR Manager",
                                        hr_contact=hr_contact_line,
                                    )
                                    db.commit()
                                    st.success(
                                        f"Job offer sent to {candidate_email} with {os.path.basename(finalized_pdf_path)} attached "
                                        f"({mail_log.delivery_status if mail_log else 'Logged'})."
                                    )
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Could not send offer: {e}")
                                finally:
                                    db.close()

                        existing_pdf = os.path.join("offer_letters", f"DTS-OFR-2026-{row['id']:04d}.pdf")
                        if os.path.exists(existing_pdf):
                            with open(existing_pdf, "rb") as pdf_f:
                                st.download_button(
                                    label="📄 Download Finalized Offer Letter PDF",
                                    data=pdf_f.read(),
                                    file_name=os.path.basename(existing_pdf),
                                    mime="application/pdf",
                                    key=f"dl_offer_{row['id']}",
                                    use_container_width=True,
                                )

                    else:
                        regret_notes = st.text_input(
                            "Rejection Note (Optional)",
                            key=f"hr_regret_notes_{row['id']}",
                        )
                        if st.button(
                            "❌ Confirm Rejection",
                            key=f"hr_reject_btn_{row['id']}",
                            type="primary",
                            use_container_width=True,
                        ):
                            db = SessionLocal()
                            try:
                                finalize_selection_and_commission(
                                    db=db,
                                    application_id=row["id"],
                                    decision="Rejected",
                                    offered_ctc_lpa=0.0,
                                )
                                mail_log = trigger_stage_transition_email(
                                    db=db,
                                    application_id=row["id"],
                                    candidate_name=row["candidate_name"],
                                    candidate_email=candidate_email,
                                    job_title=row["job_title"],
                                    company_name=row["company_name"],
                                    stage="Rejected",
                                    skills=row["skills"],
                                    schedule_notes=regret_notes,
                                    sender_role="hr_manager",
                                )
                                db.commit()
                                st.toast(
                                    f"Rejection recorded. Email: {mail_log.delivery_status if mail_log else 'not sent'}"
                                )
                                st.rerun()
                            except Exception as e:
                                st.error(f"Could not record rejection: {e}")
                            finally:
                                db.close()

                with tab_email:
                    render_ai_email_composer(
                        app_id=row["id"],
                        candidate_name=row["candidate_name"],
                        candidate_email=candidate_email,
                        job_title=row["job_title"],
                        company_name=row["company_name"],
                        skills=row["skills"],
                        ai_reasoning=row["reasoning"],
                        sender_role="hr_manager",
                    )

                with tab_history:
                    st.markdown("**🗓️ Interview Rounds**")
                    db = SessionLocal()
                    try:
                        past_rounds = (
                            db.query(Interview)
                            .filter(Interview.application_id == row["id"])
                            .order_by(Interview.round_number.asc())
                            .all()
                        )
                        if past_rounds:
                            for interview in past_rounds:
                                st.caption(
                                    f"**Round {interview.round_number} — {interview.round_name}:** {interview.outcome}"
                                    + (f" — {interview.feedback}" if interview.feedback else "")
                                )
                        else:
                            st.caption("No interview rounds logged yet.")

                        st.markdown("**✉️ Recent Email Logs**")
                        email_logs = (
                            db.query(EmailLog)
                            .filter(EmailLog.application_id == row["id"])
                            .order_by(EmailLog.created_at.desc())
                            .limit(5)
                            .all()
                        )
                        if email_logs:
                            for log in email_logs:
                                st.caption(
                                    f"**{log.email_category}** → {log.recipient_email} "
                                    f"[{log.delivery_status}] — {log.subject}"
                                )
                        else:
                            st.caption("No emails logged for this candidate yet.")
                    finally:
                        db.close()