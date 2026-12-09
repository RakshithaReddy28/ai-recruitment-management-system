import pandas as pd
import streamlit as st
from sqlalchemy.orm import Session
from db.connection import SessionLocal
from db.models import EmailLog
from services.email_ai_service import (
    EMAIL_TYPES,
    generate_candidate_email_draft,
    send_and_log_email,
)


def render_ai_email_composer(
    app_id: int,
    candidate_name: str,
    candidate_email: str,
    job_title: str,
    company_name: str,
    skills: list[str] | None = None,
    ai_reasoning: str = "",
    sender_role: str = "recruitment_coordinator",
    db: Session | None = None,
    **kwargs,
):
    """Render Gemini AI Email Studio with 1-click automatic background sending."""
    with st.container(border=True):
        st.markdown(
            """
            <div style="display: flex; justify-content: space-between; align-items: center;
                        padding-bottom: 10px; margin-bottom: 12px; border-bottom: 1px solid #E2E8F0;">
                <div>
                    <span style="font-size: 1.05rem; font-weight: 700; color: #0F172A;">
                        ✉️ AI Email Studio
                    </span>
                    <span style="color: #64748B; font-size: 0.88rem; margin-left: 6px;">
                        &mdash; DentAssure Talent Solutions
                    </span>
                </div>
                <span style="background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE;
                             font-size: 0.72rem; font-weight: 700; padding: 2px 10px; border-radius: 999px;">
                    GEMINI AI DRAFTING
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        owns_session = db is None
        session = db if db is not None else SessionLocal()

        try:
            prefix = f"{sender_role}_{app_id}"
            recip_key = f"recip_{prefix}"
            subj_key = f"subj_{prefix}"
            body_key = f"body_{prefix}"
            pending_key = f"pending_draft_{prefix}"

            if recip_key not in st.session_state:
                st.session_state[recip_key] = candidate_email or ""
            if subj_key not in st.session_state:
                st.session_state[subj_key] = ""
            if body_key not in st.session_state:
                st.session_state[body_key] = ""

            # Apply newly generated draft BEFORE widgets are instantiated
            if pending_key in st.session_state:
                pending_draft = st.session_state.pop(pending_key)
                st.session_state[subj_key] = pending_draft.get("subject", "")
                st.session_state[body_key] = pending_draft.get("body", "")

            col1, col2 = st.columns([2, 3])
            with col1:
                selected_type = st.selectbox(
                    "Email Category",
                    options=EMAIL_TYPES,
                    key=f"email_type_{prefix}",
                )
            with col2:
                extra_context = st.text_input(
                    "Interview / Additional Details (Optional)",
                    placeholder="e.g., Tomorrow at 11:00 AM IST via Google Meet",
                    key=f"email_notes_{prefix}",
                )

            recipient_input = st.text_input("Recipient Email", key=recip_key)
            subject_input = st.text_input("Email Subject", key=subj_key)
            body_input = st.text_area("Email Body", height=210, key=body_key)

            btn_col1, btn_col2 = st.columns(2)
            with btn_col1:
                if st.button(
                    "✨ Generate Executive Draft",
                    key=f"gen_btn_{prefix}",
                    use_container_width=True,
                ):
                    with st.spinner("Drafting executive email with Gemini..."):
                        draft = generate_candidate_email_draft(
                            candidate_name=candidate_name,
                            job_title=job_title,
                            company_name=company_name,
                            email_type=selected_type,
                            skills=skills or [],
                            ai_reasoning=ai_reasoning or "",
                            sender_role=sender_role,
                            interview_details=extra_context,
                            application_id=app_id,
                        )
                        st.session_state[pending_key] = {
                            "subject": draft.get("subject", ""),
                            "body": draft.get("body", ""),
                        }
                        st.rerun()

            with btn_col2:
                if st.button(
                    "📤 Send Email Automatically",
                    key=f"send_btn_{prefix}",
                    type="primary",
                    use_container_width=True,
                ):
                    if not recipient_input.strip() or not subject_input.strip() or not body_input.strip():
                        st.warning("Please generate or fill in the recipient, subject, and body first.")
                    else:
                        with st.spinner("Sending email automatically..."):
                            log_entry = send_and_log_email(
                                db=session,
                                application_id=app_id,
                                sender_role=sender_role,
                                recipient_email=recipient_input.strip(),
                                email_type=selected_type,
                                subject=subject_input.strip(),
                                body=body_input.strip(),
                                send_via_smtp=True,
                            )
                        if "Failed" in (log_entry.delivery_status or ""):
                            st.error(f"Delivery error: {log_entry.delivery_status}")
                        else:
                            st.success(f"Email sent automatically & logged ({log_entry.delivery_status})")

            logs = (
                session.query(EmailLog)
                .filter(EmailLog.application_id == app_id)
                .order_by(EmailLog.id.desc())
                .all()
            )
            if logs:
                st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
                st.markdown("**📜 Communication History**")
                history_rows = [
                    {
                        "Time": (l.sent_at.strftime("%d %b %Y, %H:%M") if l.sent_at else "Pending"),
                        "Sender": l.sender_role,
                        "Category": l.email_category,
                        "To": l.recipient_email,
                        "Subject": l.subject,
                        "Status": l.delivery_status,
                    }
                    for l in logs
                ]
                st.dataframe(pd.DataFrame(history_rows), use_container_width=True, hide_index=True)

        finally:
            if owns_session:
                session.close()