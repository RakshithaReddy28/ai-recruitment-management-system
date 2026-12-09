import os
import re
import fitz  # PyMuPDF
from sqlalchemy.orm import Session
from sqlalchemy import text
from db.models import Job, Candidate, Application, Interview, Commission, EmailLog
from services.resume_parser import save_uploaded_resume, extract_text_from_resume
from services.gemini_service import (
    parse_resume_with_gemini,
    parse_and_evaluate_resume,
    generate_embedding,
)
from services.email_ai_service import trigger_application_received_email


def _extract_email_from_text(raw_text: str) -> str:
    """Fallback regex to find the first valid email address in resume text."""
    if not raw_text:
        return ""
    match = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", raw_text)
    return match.group(0).strip() if match else ""


def _is_valid_real_email(email: str) -> bool:
    clean = (email or "").strip().lower()
    return (
        bool(clean)
        and "@" in clean
        and not clean.endswith("@applicant.local")
        and not clean.endswith("@example.com")
    )


def create_job_posting(
    db: Session,
    hr_user_id: int,
    company_name: str,
    title: str,
    description: str,
    required_keywords: list[str],
    package_min_lpa: float,
    package_max_lpa: float,
    commission_percentage: float,
) -> Job:
    jd_text = (
        f"Title: {title}. Company: {company_name}. "
        f"Skills: {', '.join(required_keywords)}. {description}"
    )
    jd_embedding = generate_embedding(jd_text)
    job = Job(
        hr_user_id=hr_user_id,
        company_name=company_name,
        title=title,
        description=description,
        required_keywords=required_keywords,
        min_salary_lpa=package_min_lpa,
        max_salary_lpa=package_max_lpa,
        commission_percentage=commission_percentage,
        status="Open",
        embedding=jd_embedding,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def submit_candidate_application(
    db: Session,
    uploaded_file,
    job: Job,
    consultancy_user_id: int,
    applicant_name: str = "",
    applicant_email: str = "",
    applicant_phone: str = "",
) -> Application:
    file_path = save_uploaded_resume(uploaded_file)
    raw_text = extract_text_from_resume(file_path)
    extracted = parse_resume_with_gemini(raw_text)

    final_name = applicant_name.strip() or extracted.full_name
    final_email = (
        applicant_email.strip()
        or (extracted.email if _is_valid_real_email(extracted.email) else "")
        or _extract_email_from_text(raw_text)
        or extracted.email
    )
    final_phone = applicant_phone.strip() or extracted.phone

    profile_text = (
        f"{extracted.summary} Skills: {', '.join(extracted.skills)} "
        f"Experience: {extracted.total_experience_years} years"
    )
    cand_embedding = generate_embedding(profile_text)

    candidate = db.query(Candidate).filter(Candidate.email == final_email).first()
    if not candidate:
        candidate = Candidate(
            consultancy_user_id=consultancy_user_id,
            full_name=final_name,
            email=final_email,
            phone=final_phone,
            total_experience_years=extracted.total_experience_years,
            skills=extracted.skills,
            summary=extracted.summary,
            raw_resume_text=raw_text,
            resume_file_path=file_path,
            embedding=cand_embedding,
        )
        db.add(candidate)
        db.commit()
        db.refresh(candidate)
    else:
        if final_name and not final_name.lower().endswith("resume"):
            candidate.full_name = final_name
        candidate.raw_resume_text = raw_text
        candidate.resume_file_path = file_path
        candidate.embedding = cand_embedding
        db.commit()

    application = Application(
        job_id=job.id,
        candidate_id=candidate.id,
        consultancy_user_id=consultancy_user_id,
        ai_match_score=0.0,
        ai_match_reasoning="Pending DentAssure Talent Solutions AI & RAG evaluation.",
        status="Submitted",
    )
    db.add(application)
    db.commit()
    db.refresh(application)

    # Trigger Application Received email immediately upon submission
    if _is_valid_real_email(candidate.email):
        try:
            trigger_application_received_email(
                db=db,
                application_id=application.id,
                candidate_name=candidate.full_name or "Candidate",
                candidate_email=candidate.email,
                job_title=job.title or "Open Position",
                company_name=job.company_name or "Client Organization",
            )
        except Exception as mail_err:
            print(f"[Application Received Email Error]: {mail_err}")

    return application


def analyze_submitted_application(
    db: Session,
    application: Application,
    custom_keywords: list[str],
    min_score_threshold: float = 60.0,
    auto_forward_threshold: float = 80.0,
) -> Application:
    job = application.job
    candidate = application.candidate

    # 1. Extract resume text from disk if raw_resume_text in DB is empty
    raw_text = (getattr(candidate, "raw_resume_text", None) or "").strip()
    if not raw_text:
        file_path = getattr(candidate, "resume_file_path", None)
        if file_path and os.path.exists(file_path):
            if file_path.lower().endswith(".pdf"):
                doc = fitz.open(file_path)
                raw_text = "\n".join(page.get_text("text") for page in doc).strip()
                doc.close()
            if not raw_text:
                raw_text = (extract_text_from_resume(file_path) or "").strip()
            if raw_text:
                candidate.raw_resume_text = raw_text

    # 2. Safely handle required_keywords (whether stored as a string or a list)
    raw_job_kws = job.required_keywords or []
    if isinstance(raw_job_kws, str):
        raw_job_kws = [k.strip() for k in raw_job_kws.split(",") if k.strip()]

    all_keywords = list({k.strip() for k in (list(raw_job_kws) + custom_keywords) if k.strip()})

    result = parse_and_evaluate_resume(
        job_title=job.title or "Open Position",
        job_description=job.description or "",
        required_keywords=all_keywords,
        resume_text=raw_text,
    )

    if result.full_name and candidate.full_name.lower().endswith("resume"):
        candidate.full_name = result.full_name

    extracted_real_email = (
        result.email if _is_valid_real_email(result.email) else _extract_email_from_text(raw_text)
    )
    if extracted_real_email and not _is_valid_real_email(candidate.email):
        candidate.email = extracted_real_email

    if result.phone and candidate.phone in ("Not Provided", "+91-9876543210"):
        candidate.phone = result.phone

    candidate.total_experience_years = result.total_experience_years
    candidate.skills = result.skills
    candidate.summary = result.summary
    profile_text = (
        f"{result.summary} Skills: {', '.join(result.skills)} "
        f"Experience: {result.total_experience_years} years"
    )
    emb = generate_embedding(profile_text)
    if emb:
        candidate.embedding = emb

    if result.match_score >= auto_forward_threshold:
        new_status = "Forwarded to HR"
    elif result.match_score >= min_score_threshold:
        new_status = "Shortlisted (Agency)"
    else:
        new_status = "Rejected"

    application.ai_match_score = result.match_score
    application.ai_match_reasoning = result.reasoning
    application.status = new_status
    db.commit()
    db.refresh(application)

    # Safety check: send Application Received email if it wasn't sent yet (e.g., email parsed during analysis)
    # Note: Interview invitation emails are NOT auto-sent; HR reviews Forwarded to HR profiles manually
    # and dispatches interview invites through the HR Portal AI Mail Composer.
    if _is_valid_real_email(candidate.email):
        already_ack = (
            db.query(EmailLog)
            .filter(
                EmailLog.application_id == application.id,
                EmailLog.email_category == "Application Received Acknowledgement",
            )
            .first()
        )
        if not already_ack:
            try:
                trigger_application_received_email(
                    db=db,
                    application_id=application.id,
                    candidate_name=candidate.full_name or "Candidate",
                    candidate_email=candidate.email,
                    job_title=job.title or "Open Position",
                    company_name=job.company_name or "Client Organization",
                )
            except Exception as mail_err:
                print(f"[Application Received Fallback Error]: {mail_err}")

    return application


def process_and_match_resume(
    db: Session,
    uploaded_file,
    job: Job,
    consultancy_user_id: int,
    custom_keywords: list[str],
    min_score_threshold: float = 60.0,
    auto_forward_threshold: float = 80.0,
) -> Application:
    app = submit_candidate_application(db, uploaded_file, job, consultancy_user_id)
    return analyze_submitted_application(
        db, app, custom_keywords, min_score_threshold, auto_forward_threshold
    )


def forward_candidate_to_hr(db: Session, application_id: int) -> Application:
    app = db.query(Application).filter(Application.id == application_id).first()
    if app:
        app.status = "Forwarded to HR"
        db.commit()
        db.refresh(app)
    return app


def rag_search_candidates_for_job(db: Session, job_id: int, top_k: int = 5):
    sql = text("""
        SELECT c.id, c.full_name, c.email, c.total_experience_years, c.skills,
               1 - (c.embedding <=> j.embedding) AS similarity
        FROM candidates c
        JOIN jobs j ON j.id = :job_id
        WHERE c.embedding IS NOT NULL AND j.embedding IS NOT NULL
        ORDER BY c.embedding <=> j.embedding
        LIMIT :top_k
    """)
    return db.execute(sql, {"job_id": job_id, "top_k": top_k}).fetchall()


def log_interview_round(
    db: Session,
    application_id: int,
    round_name: str,
    interviewer_name: str = "",
    status: str = "Scheduled",
    feedback_notes: str = "",
) -> Interview:
    existing_count = db.query(Interview).filter(Interview.application_id == application_id).count()
    notes_with_interviewer = (
        f"[Interviewer: {interviewer_name}] {feedback_notes}".strip()
        if interviewer_name
        else feedback_notes
    )
    interview = Interview(
        application_id=application_id,
        round_number=existing_count + 1,
        round_name=round_name,
        feedback=notes_with_interviewer,
        outcome=status,
    )
    db.add(interview)
    app = db.query(Application).filter(Application.id == application_id).first()
    if app and app.status == "Forwarded to HR":
        app.status = "Interview Scheduled"
    db.commit()
    db.refresh(interview)
    return interview


def finalize_selection_and_commission(
    db: Session,
    application_id: int,
    decision: str,
    offered_ctc_lpa: float = 0.0,
) -> Application:
    app = db.query(Application).filter(Application.id == application_id).first()
    if not app:
        raise ValueError("Application not found")
    app.status = decision
    if decision == "Selected":
        job = app.job
        pkg_lpa = float(offered_ctc_lpa or getattr(job, "max_salary_lpa", None) or 10.0)
        comm_pct = float(getattr(job, "commission_percentage", None) or 8.33)
        comm_lakhs = round(pkg_lpa * (comm_pct / 100.0), 4)
        default_contract_lpa = round(pkg_lpa + comm_lakhs, 4)

        existing_comm = db.query(Commission).filter(Commission.application_id == app.id).first()
        if not existing_comm:
            new_comm = Commission(
                application_id=app.id,
                consultancy_user_id=app.consultancy_user_id,
                annual_package_lpa=pkg_lpa,
                commission_percentage=comm_pct,
                commission_amount_lakhs=comm_lakhs,
                payment_status="Pending",
            )
            db.add(new_comm)
            db.flush()
            try:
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
            except Exception:
                pass
    db.commit()
    db.refresh(app)
    return app