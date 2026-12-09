import os
import re
import fitz  # PyMuPDF
from docx import Document

STORAGE_DIR = "uploads/resumes"
os.makedirs(STORAGE_DIR, exist_ok=True)


def save_uploaded_resume(uploaded_file) -> str:
    """Save an uploaded PDF or DOCX resume to disk and return its path."""
    os.makedirs(STORAGE_DIR, exist_ok=True)
    safe_name = os.path.basename(uploaded_file.name)
    file_path = os.path.join(STORAGE_DIR, safe_name)
    uploaded_file.seek(0)
    with open(file_path, "wb") as f:
        f.write(uploaded_file.read())
    uploaded_file.seek(0)
    return file_path


def extract_text_from_resume(file_path: str) -> str:
    """Extract clean text from a PDF or DOCX resume file."""
    if not file_path or not os.path.exists(file_path):
        return ""

    lower_path = file_path.lower()
    if lower_path.endswith(".pdf"):
        try:
            doc = fitz.open(file_path)
            text = "\n".join(page.get_text("text") for page in doc).strip()
            doc.close()
            return text
        except Exception:
            return ""

    if lower_path.endswith(".docx"):
        try:
            doc = Document(file_path)
            parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_vals = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_vals:
                        parts.append(" | ".join(row_vals))
            return "\n".join(parts).strip()
        except Exception:
            return ""

    return ""


def extract_contact_details(raw_text: str) -> dict:
    """Extract primary email and Indian/international phone number from resume text."""
    email_pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    phone_pattern = r"(?:\+91[\-\s]?)?[6-9]\d{9}|\+?\d[\d\-\s]{8,14}\d"

    emails = re.findall(email_pattern, raw_text or "")
    phones = re.findall(phone_pattern, raw_text or "")

    clean_email = emails[0].strip().lower() if emails else ""
    clean_phone = re.sub(r"\s+", " ", phones[0]).strip() if phones else ""

    return {"email": clean_email, "phone": clean_phone}