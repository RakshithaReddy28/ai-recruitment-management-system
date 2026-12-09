from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey, DateTime, JSON, LargeBinary
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from db.connection import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(120), unique=True, index=True, nullable=False)
    password = Column(String(100), nullable=False)
    role = Column(String(20), nullable=False)       # 'hr' or 'consultancy'
    organization_name = Column(String(150), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    hr_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    company_name = Column(String(150), nullable=False)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    required_keywords = Column(JSON, nullable=False)  # e.g. ["Python", "FastAPI", "PostgreSQL"]
    min_salary_lpa = Column(Float, nullable=True)
    max_salary_lpa = Column(Float, nullable=True)
    commission_percentage = Column(Float, default=8.33, nullable=False)
    status = Column(String(20), default="Open")       # 'Open' or 'Closed'
    embedding = Column(Vector(768), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    applications = relationship(
        "Application",
        back_populates="job",
        cascade="all, delete-orphan",
    )


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True, index=True)
    consultancy_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    full_name = Column(String(120), nullable=False)
    email = Column(String(120), unique=True, index=True, nullable=False)
    phone = Column(String(30), nullable=True)
    total_experience_years = Column(Float, default=0.0)
    skills = Column(JSON, nullable=True)              # Extracted list of skills
    summary = Column(Text, nullable=True)
    raw_resume_text = Column(Text, nullable=False)
    resume_file_path = Column(String(255), nullable=False)
    embedding = Column(Vector(768), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    applications = relationship(
        "Application",
        back_populates="candidate",
        cascade="all, delete-orphan",
    )


class Application(Base):
    __tablename__ = "applications"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    candidate_id = Column(Integer, ForeignKey("candidates.id"), nullable=False)
    consultancy_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    ai_match_score = Column(Float, default=0.0)       # 0 to 100
    ai_match_reasoning = Column(Text, nullable=True)  # Gemini explanation
    status = Column(String(30), default="Submitted")  # Submitted, Shortlisted (Agency), Forwarded to HR, Selected, Rejected
    offered_salary_lpa = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    job = relationship("Job", back_populates="applications")
    candidate = relationship("Candidate", back_populates="applications")
    interviews = relationship(
        "Interview",
        back_populates="application",
        cascade="all, delete-orphan",
    )
    commission = relationship(
        "Commission",
        back_populates="application",
        uselist=False,
        cascade="all, delete-orphan",
    )
    email_logs = relationship(
        "EmailLog",
        back_populates="application",
        cascade="all, delete-orphan",
    )


class Interview(Base):
    __tablename__ = "interviews"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=False)
    round_number = Column(Integer, nullable=False)
    round_name = Column(String(100), nullable=False)  # e.g., "Technical Round 1"
    feedback = Column(Text, nullable=True)
    outcome = Column(String(20), nullable=False)      # 'Scheduled', 'Pass', 'Fail', 'Pending'
    conducted_at = Column(DateTime, default=datetime.utcnow)

    application = relationship("Application", back_populates="interviews")


class Commission(Base):
    __tablename__ = "commissions"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), unique=True, nullable=False)
    consultancy_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    client_contract_lpa = Column(Float, default=0.0)
    annual_package_lpa = Column(Float, nullable=False)
    commission_mode = Column(String(20), default="Percentage")  # 'Percentage' or 'Fixed'
    commission_percentage = Column(Float, nullable=False)
    fixed_commission_lakhs = Column(Float, default=0.0)
    commission_amount_lakhs = Column(Float, nullable=False)
    recruitment_expenses_lakhs = Column(Float, default=0.0)
    amount_received_lakhs = Column(Float, default=0.0)
    payment_status = Column(String(20), default="Pending")      # 'Pending', 'Invoice Sent', 'Paid'
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    application = relationship("Application", back_populates="commission")
    invoice = relationship(
        "Invoice",
        back_populates="commission",
        uselist=False,
        cascade="all, delete-orphan",
    )


class EmailLog(Base):
    __tablename__ = "email_logs"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=False)
    sender_role = Column(String(50), nullable=False)          # "recruitment_coordinator" or "hr_manager"
    recipient_email = Column(String(255), nullable=False)
    email_category = Column(String(80), nullable=False)       # Shortlisted, Interview Invite, Reschedule, Offer/Selection, Rejection
    subject = Column(String(300), nullable=False)
    body = Column(Text, nullable=False)
    delivery_status = Column(String(40), default="Draft")     # Draft, Sent (Demo Mode), Sent via Brevo, Failed
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    application = relationship("Application", back_populates="email_logs")


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, index=True)
    commission_id = Column(Integer, ForeignKey("commissions.id"), unique=True, nullable=False)
    invoice_number = Column(String(50), unique=True, nullable=False)   # e.g., DTS-INV-2026-0001
    client_company = Column(String(255), nullable=False)
    base_amount_inr = Column(Float, nullable=False)
    gst_percentage = Column(Float, default=18.0)                       # Standard 18% GST for Indian recruitment services
    gst_amount_inr = Column(Float, nullable=False)
    total_amount_inr = Column(Float, nullable=False)
    issued_date = Column(DateTime, default=datetime.utcnow)
    due_date = Column(DateTime, nullable=True)
    pdf_file_path = Column(String(500), nullable=True)

    commission = relationship("Commission", back_populates="invoice")
class AssessmentSubmission(Base):
    __tablename__ = "assessment_submissions"

    id = Column(Integer, primary_key=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), unique=True, nullable=False)
    role_title = Column(String(150), nullable=False)
    task_prompt = Column(Text, nullable=False)
    pdf_filename = Column(String(255), nullable=True)
    pdf_data = Column(LargeBinary, nullable=True)
    tab_switch_count = Column(Integer, default=0)
    status = Column(String(30), default="Pending")  # 'Pending', 'Submitted'
    submitted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)