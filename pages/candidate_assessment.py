from datetime import datetime
import streamlit as st
import streamlit.components.v1 as components
from db.connection import SessionLocal
from db.models import Application, AssessmentSubmission

# Hide sidebar, navigation, toolbar, and header completely so candidate only sees the assessment
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    [data-testid="stSidebar"],
    [data-testid="stSidebarNav"],
    [data-testid="collapsedControl"],
    [data-testid="stToolbar"],
    [data-testid="stDecoration"],
    [data-testid="stHeader"],
    #MainMenu,
    footer {
        display: none !important;
        visibility: hidden !important;
    }
    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .stApp, [data-testid="stAppViewContainer"] {
        background-color: #F8FAFC !important;
        color: #0F172A !important;
    }
    .block-container {
        max-width: 860px !important;
        padding-top: 1.5rem !important;
        padding-bottom: 3rem !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _build_role_specific_task(job_title: str, description: str, keywords: list) -> str:
    """Generate a structured practical assignment tailored to the candidate's applied role."""
    title_lower = (job_title or "").lower()
    skills_str = ", ".join(keywords) if keywords else "core role technologies"

    if any(k in title_lower for k in ("data engineer", "etl", "data analyst", "analytics", "bi")):
        return (
            f"### Role Assignment: {job_title}\n"
            f"**Focus Stack:** {skills_str}\n\n"
            "1. **Architecture & Pipeline Design:** Design an end-to-end ETL/ELT pipeline that ingests raw daily transactional data, handles schema validation, deduplication, and incremental loads into a PostgreSQL warehouse.\n"
            "2. **SQL & Data Modeling:** Provide the star-schema DDL (`CREATE TABLE`) and write optimized SQL queries to compute 7-day rolling retention and top-performing cohorts.\n"
            "3. **Data Quality & Failure Recovery:** Explain how you handle late-arriving records, null anomalies, and automated alerting.\n"
            "4. **Deliverable:** Compile your architecture diagram, SQL scripts, and brief explanations into a single **PDF document** and upload it below."
        )
    elif any(k in title_lower for k in ("ai", "ml", "machine learning", "data scien", "gen ai", "llm", "rag")):
        return (
            f"### Role Assignment: {job_title}\n"
            f"**Focus Stack:** {skills_str}\n\n"
            "1. **System Design:** Design a Retrieval-Augmented Generation (RAG) or ML scoring workflow tailored to enterprise recruitment/document intelligence.\n"
            "2. **Chunking, Embeddings & Evaluation:** Detail your chunking strategy, vector indexing choice, similarity metric, and how you measure precision/hallucination rate.\n"
            "3. **Latency & Guardrails:** Explain how you enforce structured output validation, rate-limit handling, and fallback logic.\n"
            "4. **Deliverable:** Compile your solution design, code snippets/pseudocode, and evaluation approach into a single **PDF document** and upload it below."
        )
    elif any(k in title_lower for k in ("backend", "python", "java", "full stack", "software", "developer")):
        return (
            f"### Role Assignment: {job_title}\n"
            f"**Focus Stack:** {skills_str}\n\n"
            f"1. **API & Database Design:** Design a scalable REST service using your primary stack ({skills_str}) with relational schema design, indexing, and transaction safety.\n"
            "2. **Concurrency & Performance:** Write clean production-grade code demonstrating thread/async safety, input validation, and pagination.\n"
            "3. **Error Handling & Security:** Outline authentication, rate limiting, and structured error responses.\n"
            "4. **Deliverable:** Compile your API specification, database schema, and clean code implementation into a single **PDF document** and upload it below."
        )
    else:
        return (
            f"### Role Assignment: {job_title}\n"
            f"**Focus Skills:** {skills_str}\n\n"
            f"**Role Context:** {(description or '')[:500]}\n\n"
            "1. **Problem Analysis & Approach:** Outline a structured execution plan solving a real-world scenario aligned with the responsibilities above.\n"
            "2. **Implementation / Case Deliverable:** Provide concrete workflows, frameworks, metrics, or technical artifacts demonstrating your hands-on proficiency.\n"
            "3. **Risk Mitigation & Outcomes:** Highlight key edge cases and measurable success criteria.\n"
            "4. **Deliverable:** Export your complete response as a single **PDF document** and upload it below."
        )


# Read application ID from URL query parameter (?portal=assessment&app_id=123)
raw_app_id = st.query_params.get("app_id", "")
if not str(raw_app_id).isdigit():
    st.error("Invalid or missing assessment link. Please open the exact link sent to your email.")
    st.stop()

app_id = int(raw_app_id)

# Tab-Switch & Window Focus Guard
components.html(
    """
    <script>
    const parentWin = window.parent;
    const parentDoc = parentWin.document;

    if (!parentWin.__dtsAssessmentGuardBound) {
        parentWin.__dtsAssessmentGuardBound = true;
        let switchCount = 0;

        function showTabWarning() {
            switchCount += 1;
            let banner = parentDoc.getElementById("dts-tab-warning-banner");
            if (!banner) {
                banner = parentDoc.createElement("div");
                banner.id = "dts-tab-warning-banner";
                banner.style.cssText =
                    "position:fixed;top:0;left:0;right:0;z-index:999999;background:#DC2626;color:#FFFFFF;" +
                    "padding:10px 16px;text-align:center;font-weight:700;font-size:14px;box-shadow:0 4px 12px rgba(0,0,0,0.2);";
                parentDoc.body.prepend(banner);
            }
            banner.innerText =
                "⚠️ Proctoring Alert: Switching tabs or leaving this window is restricted (Violations: " +
                switchCount + "). Please stay on this page until you upload your PDF.";
        }

        parentDoc.addEventListener("visibilitychange", () => {
            if (parentDoc.hidden) {
                showTabWarning();
            }
        });

        parentWin.addEventListener("blur", () => {
            showTabWarning();
        });
    }
    </script>
    """,
    height=0,
    width=0,
)

db = SessionLocal()
try:
    app_obj = db.query(Application).filter(Application.id == app_id).first()
    if not app_obj or not app_obj.job or not app_obj.candidate:
        st.error("Assessment record not found. Please contact HR if you believe this is an error.")
        st.stop()

    candidate_name = app_obj.candidate.full_name
    job_title = app_obj.job.title
    company_name = app_obj.job.company_name
    job_desc = app_obj.job.description or ""
    job_keywords = app_obj.job.required_keywords or []

    submission = (
        db.query(AssessmentSubmission)
        .filter(AssessmentSubmission.application_id == app_id)
        .first()
    )
    if not submission:
        generated_task = _build_role_specific_task(job_title, job_desc, job_keywords)
        submission = AssessmentSubmission(
            application_id=app_id,
            role_title=job_title,
            task_prompt=generated_task,
            status="Pending",
        )
        db.add(submission)
        db.commit()
        db.refresh(submission)

    # Header Banner
    st.markdown(
        f"""
        <div style="background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 65%, #2563EB 100%);
                    color: #FFFFFF; padding: 1.4rem 1.75rem; border-radius: 14px; margin-bottom: 18px;">
            <span style="background: rgba(255,255,255,0.16); color: #DBEAFE; font-size: 0.72rem;
                         font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;
                         padding: 3px 10px; border-radius: 999px;">
                DentAssure Talent Solutions &bull; Candidate Assessment Portal
            </span>
            <h1 style="margin: 8px 0 4px 0; font-size: 1.65rem; font-weight: 700; color: #FFFFFF !important;">
                {job_title} — Technical Assessment
            </h1>
            <p style="margin: 0; font-size: 0.92rem; color: #CBD5E1;">
                Candidate: <strong>{candidate_name}</strong> &bull; Client: <strong>{company_name}</strong>
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # If already uploaded, lock the form and show confirmation
    if submission.status == "Submitted" and submission.pdf_data:
        submitted_ts = (
            submission.submitted_at.strftime("%d %b %Y, %I:%M %p UTC")
            if submission.submitted_at
            else "Recorded"
        )
        st.success(
            f"✅ Uploaded Successfully! Your assignment PDF (**{submission.pdf_filename}**) "
            f"was submitted on **{submitted_ts}** and has been saved for HR review."
        )
        st.info("You may now close this browser tab. Our HR team will review your assignment and follow up via email.")
        st.stop()

    # Role-Specific Task Card
    with st.container(border=True):
        st.markdown(submission.task_prompt)

    st.warning(
        "🔒 **Assessment Rules:** Do not switch browser tabs or navigate away from this window. "
        "Only **PDF (.pdf)** submissions are accepted."
    )

    # PDF Upload Only Section
    with st.container(border=True):
        st.subheader("📤 Upload Your Completed Assignment (PDF Only)")
        uploaded_pdf = st.file_uploader(
            "Select your assignment PDF file",
            type=["pdf"],
            accept_multiple_files=False,
            key=f"cand_assess_pdf_{app_id}",
        )

        if st.button("✅ Submit Assignment PDF", type="primary", use_container_width=True):
            if uploaded_pdf is None:
                st.error("Please select a PDF file before clicking Submit.")
            else:
                pdf_bytes = uploaded_pdf.getvalue()
                if not pdf_bytes:
                    st.error("The uploaded PDF file is empty. Please upload a valid PDF.")
                else:
                    submission.pdf_filename = uploaded_pdf.name
                    submission.pdf_data = pdf_bytes
                    submission.status = "Submitted"
                    submission.submitted_at = datetime.utcnow()
                    db.commit()
                    st.rerun()
finally:
    db.close()