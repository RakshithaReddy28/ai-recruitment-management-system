import os
import re
import json
import hmac
import hashlib
import smtplib
from urllib.parse import quote
from email.message import EmailMessage
from datetime import datetime
from dotenv import load_dotenv
from google import genai
from google.genai import types
from sqlalchemy.orm import Session
from db.models import EmailLog
from services.offer_letter_generator import generate_offer_letter_pdf

load_dotenv(override=True)

EMAIL_TYPES = [
    "Application Received Acknowledgement",
    "Shortlisted Notification",
    "Interview Invitation",
    "Interview Reschedule",
    "Offer / Selection",
    "Offer of Employment",
    "Application Status Update",
    "Rejection / Regret",
]


def _normalize_notes(raw_notes: str) -> str:
    """Standardize spacing, abbreviations, and time formatting in HR/recruiter notes."""
    text = (raw_notes or "").strip()
    if not text:
        return ""
    text = re.sub(r"\btommorow\b", "Tomorrow", text, flags=re.IGNORECASE)
    text = re.sub(r"\btomoro\b", "Tomorrow", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(\d{1,2})\s*(am|pm)\b",
        lambda m: f"{m.group(1)}:00 {m.group(2).upper()} IST",
        text,
        flags=re.IGNORECASE,
    )
    return text[0].upper() + text[1:]


def _generate_offer_token(application_id: int) -> str:
    """Create a tamper-proof verification token for the 1-click Accept Offer link."""
    load_dotenv(override=True)
    secret = os.getenv("SMTP_PASSWORD", "dentassure-offer-secret").encode("utf-8")
    msg = f"offer-accept-{application_id}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()[:24]


def verify_offer_token(application_id: int, token: str) -> bool:
    """Validate the offer acceptance token."""
    expected = _generate_offer_token(application_id)
    return hmac.compare_digest(expected, (token or "").strip())


def build_application_received_email(
    candidate_name: str,
    job_title: str,
    company_name: str,
    hr_name: str = "Ananya Sharma",
    hr_title: str = "HR Manager",
    hr_contact: str = "hr@dentassure.com | DentAssure Talent Solutions",
) -> dict:
    """Build exact structured Application Received confirmation email."""
    subject = f"Thank You for Applying to {company_name}"

    body = (
        f"Hello {candidate_name},\n\n"
        f"Thank you for applying for the {job_title} position at {company_name}. "
        f"We appreciate your interest in joining our team.\n\n"
        f"We’ve received your application and our recruitment team will review it. "
        f"We’ll contact you about the next steps once the review is complete.\n\n"
        f"Thank you again for considering {company_name}. We appreciate the time you took to apply.\n\n"
        f"Best,\n"
        f"{hr_name}\n"
        f"{hr_title} | {company_name}\n"
        f"{hr_contact}"
    )

    return {"subject": subject, "body": body}


def build_interview_email(
        candidate_name: str,
        job_title: str,
        round_name: str,
        interview_date: str,
        interview_time: str,
        meeting_link: str,
        duration_mins: int = 60,
):
    if round_name == "Assessment Round":
        subject = f"Online Assessment Invitation – {job_title} | DentAssure Talent Solutions"
        html_body = f"""
        <div style="font-family: 'Inter', Arial, sans-serif; color: #1E293B; max-width: 600px; line-height: 1.6;">
            <h2 style="color: #0F172A;">Online Assessment Invitation</h2>
            <p>Dear <strong>{candidate_name}</strong>,</p>
            <p>Thank you for applying for the <strong>{job_title}</strong> position at <strong>DentAssure Talent Solutions</strong>. As the next step in our selection process, we invite you to complete an online assessment.</p>

            <div style="background: #F8FAFC; border-left: 4px solid #2563EB; padding: 14px 18px; border-radius: 6px; margin: 18px 0;">
                <p style="margin: 4px 0;"><strong>Round:</strong> Assessment Round</p>
                <p style="margin: 4px 0;"><strong>Complete By:</strong> {interview_date} at {interview_time}</p>
                <p style="margin: 4px 0;"><strong>Duration:</strong> {duration_mins} minutes</p>
                <p style="margin: 8px 0 0 0;">
                    <a href="{meeting_link}" style="display: inline-block; background: #2563EB; color: #FFFFFF; text-decoration: none; padding: 10px 18px; border-radius: 6px; font-weight: 600;">
                        Start Assessment
                    </a>
                </p>
            </div>

            <p style="font-size: 13px; color: #475569;">
                Please ensure a stable internet connection and complete the test in a single sitting before the deadline. Reply to this email if you face any technical issues.
            </p>
            <p>Best regards,<br><strong>HR Team – DentAssure Talent Solutions</strong></p>
        </div>
        """
        return subject, html_body


def build_interview_round_email(
    candidate_name: str,
    job_title: str,
    company_name: str,
    round_stage: str,
    interview_date: str = "To be confirmed",
    interview_time: str = "11:00 AM IST",
    duration: str = "45 Minutes",
    interviewer_name: str = "Hiring Panel",
    interview_format: str = "Video call",
    meeting_link_or_location: str = "Meeting link will be shared prior to the session",
    hr_name: str = "Ananya Sharma",
    hr_title: str = "HR Manager",
    hr_contact: str = "hr@dentassure.com | DentAssure Talent Solutions",
) -> dict:
    """Build exact structured interview email for Technical Round 1, Managerial Round, and Final HR Round."""
    round_descriptions = {
        "Technical Round 1": (
            "first technical interview",
            "The conversation will focus on your relevant experience and technical skills for the role.",
        ),
        "Managerial Round": (
            "managerial interview round",
            "The conversation will focus on your project ownership, problem-solving approach, and team collaboration for the role.",
        ),
        "Final HR Round": (
            "final HR discussion",
            "The conversation will focus on your career goals, role alignment, compensation expectations, and onboarding timeline.",
        ),
    }

    round_label, focus_sentence = round_descriptions.get(
        round_stage,
        (round_stage.lower(), "The conversation will focus on your relevant experience and suitability for the role."),
    )

    subject = f"Interview Invitation: {round_stage} — {job_title} at {company_name}"

    body = (
        f"Hello {candidate_name},\n\n"
        f"Thank you for applying for the {job_title} position at {company_name}. "
        f"We’ve reviewed your application and would like to invite you to the {round_label}.\n\n"
        f"Interview details\n"
        f"- Date: {interview_date}\n"
        f"- Time: {interview_time}\n"
        f"- Duration: {duration}\n"
        f"- Interviewer: {interviewer_name}\n"
        f"- Format: {interview_format}\n"
        f"- Meeting link or location: {meeting_link_or_location}\n\n"
        f"{focus_sentence} Please have a stable internet connection and join a few minutes early if the interview is online.\n\n"
        f"Please confirm your availability by replying to this email. "
        f"If the proposed time doesn’t work, let us know and we’ll try to arrange another.\n\n"
        f"We look forward to speaking with you.\n\n"
        f"Best,\n"
        f"{hr_name}\n"
        f"{hr_title} | {company_name}\n"
        f"{hr_contact}"
    )

    return {"subject": subject, "body": body}


def build_send_offer_email(
    application_id: int,
    candidate_name: str,
    job_title: str,
    company_name: str,
    acceptance_deadline: str,
    hr_contact_info: str,
    sender_email: str,
) -> dict:
    """Build plain-text and Gmail-safe HTML Job Offer email with a clickable Accept Offer button."""
    load_dotenv(override=True)
    base_url = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    token = _generate_offer_token(application_id)

    mailto_subject = quote(f"Offer Accepted: {job_title} at {company_name} — {candidate_name} (App #{application_id})")
    mailto_body = quote(
        f"Hello HR Team,\n\n"
        f"I, {candidate_name}, formally accept the Job Offer for the {job_title} position at {company_name} "
        f"(Application ID: #{application_id}).\n\n"
        f"Best regards,\n{candidate_name}"
    )
    mailto_url = f"mailto:{sender_email}?subject={mailto_subject}&body={mailto_body}"

    # Gmail strips http://localhost links; use portal URL only if a public https:// URL is configured
    if base_url.startswith("https://"):
        primary_accept_url = (
            f"{base_url}/?accept_offer={application_id}"
            f"&token={token}&notify_to={quote(sender_email)}"
        )
        secondary_link_html = (
            f'<p style="margin: 12px 0 0 0; font-size: 12px; color: #64748B;">'
            f'Or <a href="{mailto_url}" style="color: #2563EB; text-decoration: underline;">'
            f'click here to send an acceptance email directly to {sender_email}</a>.</p>'
        )
    else:
        primary_accept_url = mailto_url
        secondary_link_html = (
            f'<p style="margin: 12px 0 0 0; font-size: 12px; color: #64748B;">'
            f'Clicking the button above opens a pre-filled acceptance email addressed directly to <strong>{sender_email}</strong>.</p>'
        )

    subject = f"Job Offer: {job_title} at {company_name}"

    plain_body = (
        f"Hello {candidate_name},\n\n"
        f"We are pleased to formally offer you the {job_title} position at {company_name}.\n\n"
        f"Please find your finalized Offer Letter attached to this email as a PDF document. "
        f"The attached offer letter contains the full terms and conditions of your employment.\n\n"
        f"How to Accept This Offer:\n"
        f"- Click here to accept immediately on or before {acceptance_deadline}: {primary_accept_url}\n"
        f"- Or reply directly to this email ({sender_email}) confirming your acceptance.\n\n"
        f"If you have any questions regarding the offer or the terms outlined in the attached document, "
        f"please feel free to contact HR directly:\n"
        f"{hr_contact_info}\n\n"
        f"We look forward to your response.\n\n"
        f"Best regards,\n"
        f"{hr_contact_info}"
    )

    hr_html_lines = hr_contact_info.replace("\n", "<br>")
    html_body = f"""<!DOCTYPE html>
<html>
  <body style="font-family: Arial, Helvetica, sans-serif; color: #0F172A; line-height: 1.6; max-width: 620px; margin: 0 auto; padding: 20px;">
    <p>Hello <strong>{candidate_name}</strong>,</p>
    <p>We are pleased to formally offer you the <strong>{job_title}</strong> position at <strong>{company_name}</strong>.</p>
    <p>Please find your finalized <strong>Offer Letter</strong> attached to this email as a PDF document. The attached offer letter contains the full terms and conditions of your employment.</p>

    <table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 10px; margin: 20px 0;">
      <tr>
        <td style="padding: 18px;">
          <p style="margin: 0 0 8px 0; font-weight: 700; font-size: 16px; color: #0F172A;">How to Accept This Offer</p>
          <p style="margin: 0 0 16px 0; font-size: 14px; color: #334155;">
            Please review the attached Offer Letter PDF carefully and confirm your acceptance on or before <strong>{acceptance_deadline}</strong>:
          </p>
          <table role="presentation" cellpadding="0" cellspacing="0">
            <tr>
              <td bgcolor="#16A34A" style="border-radius: 8px;">
                <a href="{primary_accept_url}" target="_blank"
                   style="display: inline-block; padding: 12px 26px; font-family: Arial, sans-serif; font-size: 15px;
                          font-weight: 700; color: #FFFFFF; text-decoration: none; border-radius: 8px;">
                  &#9989; Accept Offer
                </a>
              </td>
            </tr>
          </table>
          {secondary_link_html}
        </td>
      </tr>
    </table>

    <p>If you have any questions regarding the offer or the terms outlined in the attached document, please feel free to contact HR directly:</p>
    <p style="color: #334155;">{hr_html_lines}</p>
    <p>We look forward to your response.</p>
    <p>Best regards,<br>{hr_html_lines}</p>
  </body>
</html>"""

    return {"subject": subject, "body": plain_body, "html_body": html_body}


def generate_candidate_email_draft(
    candidate_name: str = "Candidate",
    job_title: str = "Open Role",
    company_name: str = "Client Organization",
    email_type: str | None = None,
    category: str | None = None,
    skills: list[str] | None = None,
    ai_reasoning: str = "",
    sender_role: str = "recruitment_coordinator",
    interview_details: str = "",
    extra_notes: str = "",
    application_id: int | None = None,
    **kwargs,
) -> dict:
    """Draft structured recruitment emails for AI Email Studio, Shortlisting, and Regret notices."""
    load_dotenv(override=True)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    resolved_category = email_type or category or "Application Status Update"
    resolved_notes = _normalize_notes(interview_details or extra_notes or "")
    clean_name = (candidate_name or "Candidate").strip()

    if resolved_category == "Application Received Acknowledgement":
        return build_application_received_email(
            candidate_name=clean_name,
            job_title=job_title,
            company_name=company_name,
        )

    sender_org = "DentAssure Talent Solutions"
    ref_code = f"DTS-APP-{application_id:04d}" if application_id else "DTS-TALENT"

    signature_block = (
        "Best,\n"
        "Ananya Sharma\n"
        f"HR Manager | {company_name}\n"
        "hr@dentassure.com | DentAssure Talent Solutions"
        if "hr" in (sender_role or "").lower()
        else "Best,\n"
        "Talent Acquisition Team\n"
        f"Recruitment Operations | {company_name}\n"
        "hr@dentassure.com | DentAssure Talent Solutions"
    )

    skills_list = [s.strip() for s in (skills or []) if s.strip()][:5]
    skills_str = ", ".join(skills_list) if skills_list else "your relevant professional qualifications"
    notes_str = f"\n- Specific Schedule / Compensation / HR Terms: {resolved_notes}" if resolved_notes else ""

    prompt = f"""
You are a Senior Human Resources Manager at {sender_org}. Draft a formal, clear corporate email in plain text (no Markdown asterisks, bold markers, or HTML).
Return ONLY a valid JSON object with exact keys: "subject" and "body".

Context:
- Candidate Full Name: {clean_name} (Salutation: "Hello {clean_name},")
- Application Reference: {ref_code}
- Position Title: {job_title}
- Client Organization: {company_name}
- Email Category: {resolved_category}
- Relevant Candidate Competencies: {skills_str}
- Screening Notes: {ai_reasoning}
- Required Sign-off:\n{signature_block}{notes_str}

Rules:
1. Plain text only. Use "-" for bullet lists.
2. Category-specific instructions:
   - "Offer / Selection": Congratulate the candidate on being selected for the role and outline next steps.
   - "Offer of Employment": State clearly that the candidate is being offered the {job_title} position at {company_name} and that their finalized offer letter PDF is attached with the full employment terms. Do not invent or change any offer letter terms.
   - "Rejection / Regret": Convey a polite, respectful regret notice thanking the candidate for their time and interest.
3. Keep length crisp and formal (140–210 words).
"""

    if api_key:
        client = genai.Client(api_key=api_key)
        for model_name in ["gemini-2.5-flash", "gemini-2.0-flash"]:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.25,
                    ),
                )
                parsed = json.loads((response.text or "").strip())
                if parsed.get("subject") and parsed.get("body"):
                    return {
                        "subject": parsed["subject"].strip(),
                        "body": parsed["body"].strip(),
                    }
            except Exception:
                continue

    templates = {
        "Shortlisted Notification": (
            f"Profile Shortlisted | {job_title} at {company_name}",
            f"Hello {clean_name},\n\n"
            f"Thank you for applying for the {job_title} position at {company_name}. "
            f"Following a review of your profile—particularly your experience in {skills_str}—we are pleased to inform you that your application has been shortlisted.\n\n"
            f"Next Steps:\n"
            f"- {resolved_notes if resolved_notes else 'Our HR team will shortly share your formal interview schedule.'}\n\n"
            f"{signature_block}",
        ),
        "Interview Invitation": (
            f"Interview Invitation | {job_title} at {company_name}",
            build_interview_round_email(
                candidate_name=clean_name,
                job_title=job_title,
                company_name=company_name,
                round_stage="Technical Round 1",
                meeting_link_or_location=resolved_notes or "Meeting link will be shared prior to the session",
            )["body"],
        ),
        "Offer / Selection": (
            f"Selection Confirmation | {job_title} at {company_name}",
            f"Hello {clean_name},\n\n"
            f"Following the completion of your interview evaluations, we are pleased to inform you that you have been selected for the {job_title} position at {company_name}.\n\n"
            f"{resolved_notes if resolved_notes else 'Our HR team will shortly share your formal Offer Letter with complete employment terms.'}\n\n"
            f"{signature_block}",
        ),
        "Offer of Employment": (
            f"Job Offer: {job_title} at {company_name}",
            f"Hello {clean_name},\n\n"
            f"We are pleased to formally offer you the {job_title} position at {company_name}.\n\n"
            f"Please find your finalized Offer Letter attached to this email as a PDF document containing the full employment terms.\n\n"
            f"{signature_block}",
        ),
        "Rejection / Regret": (
            f"Update on Your Application | {job_title} at {company_name}",
            f"Hello {clean_name},\n\n"
            f"Thank you for applying for the {job_title} position at {company_name} and for the time you invested in our interview process.\n\n"
            f"After careful consideration, we regret to inform you that we will not be moving forward with your application at this stage. "
            f"We appreciate your interest in {company_name} and wish you every success in your career.\n\n"
            f"{signature_block}",
        ),
    }

    default_subject = f"Application Status Update | {job_title} at {company_name}"
    default_body = (
        f"Hello {clean_name},\n\n"
        f"Thank you for your interest in the {job_title} position at {company_name}. "
        f"{resolved_notes if resolved_notes else 'Your application is currently under review and we will update you once the next steps are finalized.'}\n\n"
        f"{signature_block}"
    )

    subject, body = templates.get(resolved_category, (default_subject, default_body))
    return {"subject": subject, "body": body}


def _dispatch_smtp_email(
    recipient_email: str,
    subject: str,
    body: str,
    attachment_path: str | None = None,
    html_body: str | None = None,
    reply_to_email: str | None = None,
) -> tuple[bool, str]:
    """Send plain-text + optional HTML email via Brevo SMTP relay, with optional PDF attachment."""
    load_dotenv(override=True)
    host = os.getenv("SMTP_HOST", "smtp-relay.brevo.com").strip()
    port = int(os.getenv("SMTP_PORT", "587").strip() or 587)
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASSWORD", "").strip()
    from_email = os.getenv("SMTP_FROM_EMAIL", "").strip() or smtp_user

    if not host or not smtp_user or not smtp_pass:
        return False, "Failed: SMTP missing in .env"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"DentAssure Talent Solutions <{from_email}>"
    msg["To"] = recipient_email
    msg["Reply-To"] = (reply_to_email or from_email).strip()
    msg.set_content(body)

    if html_body:
        msg.add_alternative(html_body, subtype="html")

    if attachment_path:
        abs_pdf_path = os.path.abspath(attachment_path)
        if not os.path.exists(abs_pdf_path) or os.path.getsize(abs_pdf_path) == 0:
            return False, "Failed: Offer PDF missing"
        with open(abs_pdf_path, "rb") as f:
            pdf_bytes = f.read()
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=os.path.basename(abs_pdf_path),
        )

    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True, "Sent via Brevo (PDF Attached)" if attachment_path else "Sent via Brevo"
    except Exception as exc:
        return False, f"Failed: {str(exc)[:30]}"


def send_and_log_email(
    db: Session,
    application_id: int,
    sender_role: str = "recruitment_coordinator",
    recipient_email: str = "",
    email_type: str | None = None,
    category: str | None = None,
    subject: str = "",
    body: str = "",
    send_via_smtp: bool = True,
    attachment_path: str | None = None,
    html_body: str | None = None,
    reply_to_email: str | None = None,
    **kwargs,
) -> EmailLog:
    """Send email via Brevo SMTP (with optional HTML + PDF attachment) and log full audit record in PostgreSQL."""
    resolved_category = email_type or category or "Application Status Update"

    if send_via_smtp:
        ok, status = _dispatch_smtp_email(
            recipient_email,
            subject,
            body,
            attachment_path=attachment_path,
            html_body=html_body,
            reply_to_email=reply_to_email,
        )
        sent_at = datetime.utcnow() if ok else None
    else:
        status = "Sent (Demo Mode)"
        sent_at = datetime.utcnow()

    log_entry = EmailLog(
        application_id=application_id,
        sender_role=sender_role,
        recipient_email=recipient_email,
        email_category=resolved_category,
        subject=subject,
        body=body,
        delivery_status=(status or "Pending")[:40],
        sent_at=sent_at,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)
    return log_entry


def trigger_application_received_email(
    db: Session,
    application_id: int,
    candidate_name: str,
    candidate_email: str,
    job_title: str,
    company_name: str,
    hr_name: str = "Ananya Sharma",
    hr_title: str = "HR Manager",
    hr_contact: str = "hr@dentassure.com | DentAssure Talent Solutions",
    sender_role: str = "recruitment_coordinator",
) -> EmailLog:
    """Send the exact Application Received email immediately upon candidate submission."""
    draft = build_application_received_email(
        candidate_name=candidate_name,
        job_title=job_title,
        company_name=company_name,
        hr_name=hr_name,
        hr_title=hr_title,
        hr_contact=hr_contact,
    )
    return send_and_log_email(
        db=db,
        application_id=application_id,
        sender_role=sender_role,
        recipient_email=candidate_email,
        email_type="Application Received Acknowledgement",
        subject=draft["subject"],
        body=draft["body"],
        send_via_smtp=True,
    )


def trigger_auto_interview_invitation(
    db: Session,
    application_id: int,
    candidate_name: str,
    candidate_email: str,
    job_title: str,
    company_name: str,
    skills: list[str] | None = None,
    ai_reasoning: str = "",
    interview_details: str = "",
    sender_role: str = "recruitment_coordinator",
) -> EmailLog:
    """Send a Shortlisted Notification when AI screening shortlists a candidate."""
    draft = generate_candidate_email_draft(
        candidate_name=candidate_name,
        job_title=job_title,
        company_name=company_name,
        email_type="Shortlisted Notification",
        skills=skills or [],
        ai_reasoning=ai_reasoning or "",
        sender_role=sender_role,
        interview_details=interview_details,
        application_id=application_id,
    )
    return send_and_log_email(
        db=db,
        application_id=application_id,
        sender_role=sender_role,
        recipient_email=candidate_email,
        email_type="Shortlisted Notification",
        subject=draft["subject"],
        body=draft["body"],
        send_via_smtp=True,
    )


def trigger_stage_transition_email(
    db,
    application_id: int,
    candidate_name: str,
    candidate_email: str,
    job_title: str,
    company_name: str,
    stage: str,
    skills: list = None,
    ai_reasoning: str = "",
    schedule_notes: str = "",
    sender_role: str = "HR Manager",
    offered_ctc_lpa: float = 0.0,
    joining_date: str = "",
    work_location: str = "",
    acceptance_deadline: str = "",
    offer_pdf_path: str = "",
    interview_date: str = "",
    interview_time: str = "",
    duration: str = "45 Minutes",
    interviewer_name: str = "Hiring Panel",
    interview_format: str = "Video call",
    meeting_link_or_location: str = "",
    hr_name: str = "Ananya Sharma",
    hr_title: str = "HR Manager",
    hr_contact: str = "hr@dentassure.com | DentAssure Talent Solutions",
):
    interview_rounds = {"Technical Round 1", "Managerial Round", "Final HR Round"}

    if stage == "Assessment Round":
        resolved_date = interview_date.strip() if interview_date and interview_date.strip() else "To be confirmed"
        resolved_time = interview_time.strip() if interview_time and interview_time.strip() else "06:00 PM IST"
        resolved_link = (
            meeting_link_or_location.strip()
            if meeting_link_or_location and meeting_link_or_location.strip()
            else "#"
        )
        subject, html_body = build_interview_email(
            candidate_name=candidate_name,
            job_title=job_title,
            round_name="Assessment Round",
            interview_date=resolved_date,
            interview_time=resolved_time,
            meeting_link=resolved_link,
        )
        plain_body = (
                f"Hello {candidate_name},\n\n"
                f"Thank you for applying for the {job_title} position at {company_name}. "
                f"As the next step in our selection process, please complete your online assessment before the deadline.\n\n"
                f"- Round: Assessment Round\n"
                f"- Complete By: {resolved_date} at {resolved_time}\n"
                f"- Assessment Link: {resolved_link}\n"
                + (f"- Instructions: {schedule_notes.strip()}\n" if schedule_notes and schedule_notes.strip() else "")
                + f"\nBest,\n{hr_name}\n{hr_title} | {company_name}\n{hr_contact}"
        )
        return send_and_log_email(
            db=db,
            application_id=application_id,
            sender_role=sender_role,
            recipient_email=candidate_email,
            email_type="Interview Invitation",
            subject=subject,
            body=plain_body,
            html_body=html_body,
            send_via_smtp=True,
        )

    interview_rounds = {"Technical Round 1", "Managerial Round", "Final HR Round"}

    if stage in interview_rounds:
        resolved_date = interview_date.strip() if interview_date and interview_date.strip() else "To be confirmed"
        resolved_time = interview_time.strip() if interview_time and interview_time.strip() else "11:00 AM IST"
        resolved_location = (
            meeting_link_or_location.strip()
            if meeting_link_or_location and meeting_link_or_location.strip()
            else (
                "DentAssure Talent Solutions Office, Hyderabad"
                if "in person" in interview_format.lower()
                else "Meeting link will be shared prior to the interview"
            )
        )
        draft = build_interview_round_email(
            candidate_name=candidate_name,
            job_title=job_title,
            company_name=company_name,
            round_stage=stage,
            interview_date=resolved_date,
            interview_time=resolved_time,
            duration=duration.strip() or "45 Minutes",
            interviewer_name=interviewer_name.strip() or "Hiring Panel",
            interview_format=interview_format.strip() or "Video call",
            meeting_link_or_location=resolved_location,
            hr_name=hr_name,
            hr_title=hr_title,
            hr_contact=hr_contact,
        )
        return send_and_log_email(
            db=db,
            application_id=application_id,
            sender_role=sender_role,
            recipient_email=candidate_email,
            email_type="Interview Invitation",
            subject=draft["subject"],
            body=draft["body"],
            send_via_smtp=True,
        )

    if stage in ("Send Offer", "Selected"):
        resolved_pdf = (
            offer_pdf_path.strip()
            if offer_pdf_path and offer_pdf_path.strip()
            else generate_offer_letter_pdf(
                application_id=application_id,
                candidate_name=candidate_name,
                candidate_email=candidate_email,
                job_title=job_title,
                company_name=company_name,
                offered_ctc_lpa=offered_ctc_lpa,
                joining_date=joining_date,
                work_location=work_location,
                additional_terms=schedule_notes,
            )
        )

        # Hard guard: Do NOT send email unless the finalized offer letter PDF exists and is non-empty
        if not resolved_pdf or not os.path.exists(resolved_pdf) or os.path.getsize(resolved_pdf) == 0:
            raise FileNotFoundError(
                "Finalized Offer Letter PDF is missing or unavailable. Offer email was not sent."
            )

        resolved_deadline = (
            acceptance_deadline.strip()
            if acceptance_deadline and acceptance_deadline.strip()
            else "Within 3 business days of receiving this email"
        )
        load_dotenv(override=True)
        sender_email = (
            os.getenv("SMTP_FROM_EMAIL", "").strip()
            or os.getenv("SMTP_USER", "").strip()
            or "hr@dentassure.com"
        )
        hr_contact_block = f"{hr_name} — {hr_title} | {company_name}\n{hr_contact}"

        draft = build_send_offer_email(
            application_id=application_id,
            candidate_name=candidate_name,
            job_title=job_title,
            company_name=company_name,
            acceptance_deadline=resolved_deadline,
            hr_contact_info=hr_contact_block,
            sender_email=sender_email,
        )
        return send_and_log_email(
            db=db,
            application_id=application_id,
            sender_role=sender_role,
            recipient_email=candidate_email,
            email_type="Offer of Employment",
            subject=draft["subject"],
            body=draft["body"],
            html_body=draft["html_body"],
            reply_to_email=sender_email,
            send_via_smtp=True,
            attachment_path=resolved_pdf,
        )

    if stage == "Rejected":
        draft = generate_candidate_email_draft(
            candidate_name=candidate_name,
            job_title=job_title,
            company_name=company_name,
            email_type="Rejection / Regret",
            skills=skills or [],
            ai_reasoning=ai_reasoning or "",
            sender_role=sender_role,
            interview_details=schedule_notes.strip() if schedule_notes else "",
            application_id=application_id,
        )
        return send_and_log_email(
            db=db,
            application_id=application_id,
            sender_role=sender_role,
            recipient_email=candidate_email,
            email_type="Rejection / Regret",
            subject=draft["subject"],
            body=draft["body"],
            send_via_smtp=True,
        )

    return None


def process_candidate_offer_acceptance(
    db: Session,
    application_id: int,
    token: str,
    notify_to: str = "",
) -> tuple[bool, str]:
    """Handle candidate clicking Accept Offer: update status and email the offer sender immediately."""
    from db.models import Application

    if not verify_offer_token(application_id, token):
        return False, "Invalid or expired offer acceptance link."

    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if not app_obj:
        return False, "Application record not found."

    candidate_name = app_obj.candidate.full_name if app_obj.candidate else "Candidate"
    candidate_email = app_obj.candidate.email if app_obj.candidate else ""
    job_title = app_obj.job.title if app_obj.job else "Open Role"
    company_name = app_obj.job.company_name if app_obj.job else "Client Organization"

    load_dotenv(override=True)
    target_hr_email = (
        notify_to.strip()
        or os.getenv("SMTP_FROM_EMAIL", "").strip()
        or os.getenv("SMTP_USER", "").strip()
    )

    if app_obj.status == "Offer Accepted":
        return True, f"You have already accepted the offer for {job_title} at {company_name}."

    app_obj.status = "Offer Accepted"
    db.commit()

    subject = f"Offer Accepted: {candidate_name} — {job_title} at {company_name}"
    body = (
        f"Hello HR Team,\n\n"
        f"{candidate_name} ({candidate_email}) has officially accepted the Job Offer for the "
        f"{job_title} position at {company_name} (Application ID: #{application_id}).\n\n"
        f"Accepted At: {datetime.now().strftime('%d %b %Y, %I:%M %p IST')}\n"
        f"Pipeline Status Updated To: Offer Accepted\n\n"
        f"Regards,\n"
        f"DentAssure Talent Solutions Automated Offer Portal"
    )

    if target_hr_email:
        send_and_log_email(
            db=db,
            application_id=application_id,
            sender_role="candidate_portal",
            recipient_email=target_hr_email,
            email_type="Offer Accepted Confirmation",
            subject=subject,
            body=body,
            reply_to_email=candidate_email or target_hr_email,
            send_via_smtp=True,
        )

    return True, (
        f"Thank you, {candidate_name}! Your acceptance for {job_title} at {company_name} "
        f"has been recorded and sent immediately to {target_hr_email}."
    )