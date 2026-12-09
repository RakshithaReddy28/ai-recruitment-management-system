import os
import re
import fitz  # PyMuPDF
from pydantic import BaseModel
from google import genai
from google.genai import types

ACTIVE_GEMINI_MODEL = "gemini-2.5-flash"
FALLBACK_GEMINI_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash")


def _get_clients() -> list[genai.Client]:
    """Return initialized Gemini client(s) from environment variables."""
    try:
        from dotenv import load_dotenv
        load_dotenv(override=True)
    except Exception:
        pass

    keys = []
    for env_name in ("GEMINI_API_KEY", "GEMINI_API_KEY_2"):
        val = (os.getenv(env_name) or "").strip()
        if val and val not in keys:
            keys.append(val)

    if not keys:
        return []

    return [
        genai.Client(
            api_key=k,
            http_options=types.HttpOptions(
                timeout=20_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        for k in keys
    ]


class ExtractedResume(BaseModel):
    full_name: str
    email: str
    phone: str
    total_experience_years: float
    skills: list[str]
    summary: str


class CandidateEvaluation(BaseModel):
    match_score: float
    reasoning: str


class CombinedResumeAnalysis(BaseModel):
    full_name: str
    email: str
    phone: str
    total_experience_years: float
    skills: list[str]
    summary: str
    match_score: float
    reasoning: str


def _resolve_resume_text(resume_text: str) -> str:
    """If resume_text is a valid PDF path on disk, extract text via PyMuPDF."""
    txt = (resume_text or "").strip()
    if txt.lower().endswith(".pdf") and os.path.exists(txt):
        doc = fitz.open(txt)
        extracted = "\n".join(page.get_text("text") for page in doc).strip()
        doc.close()
        return extracted
    return txt


def _fallback_parse_and_score(
    job_title: str,
    required_keywords: list[str],
    resume_text: str,
) -> CombinedResumeAnalysis:
    """Instant local fallback if Gemini API times out or hits rate limits."""
    text = _resolve_resume_text(resume_text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    name = lines[0][:60] if lines else "Candidate"

    email_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    email = email_match.group(0) if email_match else "candidate@applicant.local"

    phone_match = re.search(r"(?:\+91[\-\s]?)?[6-9]\d{9}|\+?\d[\d\s\-]{8,14}\d", text)
    phone = phone_match.group(0).strip() if phone_match else "Not Provided"

    exp_match = re.search(r"(\d+(?:\.\d+)?)\+?\s*(?:years|yrs)", text, re.IGNORECASE)
    exp_years = float(exp_match.group(1)) if exp_match else 1.0

    lower_text = text.lower()

    matched = []
    missing = []
    for kw in required_keywords:
        kw_clean = kw.strip()
        if not kw_clean:
            continue
        kw_lower = kw_clean.lower()
        pattern = r"(?<![a-z0-9])" + re.escape(kw_lower) + r"(?![a-z0-9])"
        if kw_lower in lower_text or re.search(pattern, lower_text):
            matched.append(kw_clean)
        else:
            missing.append(kw_clean)

    total_kw = max(len([k for k in required_keywords if k.strip()]), 1)
    score = round((len(matched) / total_kw) * 100, 1)

    reasoning = (
        f"- **Matched Skills ({len(matched)}/{total_kw}):** {', '.join(matched) if matched else 'None'}\n"
        f"- **Missing Keywords:** {', '.join(missing) if missing else 'None'}\n"
        f"- **Role Fit ({job_title}):** Evaluated via DentAssure Talent Solutions local keyword & experience matcher."
    )

    return CombinedResumeAnalysis(
        full_name=name,
        email=email,
        phone=phone,
        total_experience_years=exp_years,
        skills=matched,
        summary=f"Applicant for {job_title} with {exp_years} yrs experience.",
        match_score=score,
        reasoning=reasoning,
    )


def parse_and_evaluate_resume(
    job_title: str,
    job_description: str,
    required_keywords: list[str],
    resume_text: str,
) -> CombinedResumeAnalysis:
    """Extracts candidate profile AND scores fit against the job in ONE fast call with instant fallback."""
    resolved_text = _resolve_resume_text(resume_text)
    trimmed_resume = resolved_text[:5000]
    prompt = (
        f"You are an expert technical and healthcare recruiter at DentAssure Talent Solutions.\n"
        f"Extract candidate details from the resume and evaluate their fit for the job.\n\n"
        f"Job Title: {job_title}\n"
        f"Required Keywords: {', '.join(required_keywords)}\n"
        f"Job Description: {job_description[:1200]}\n\n"
        f"Resume Text:\n{trimmed_resume}\n\n"
        f"Return full_name, email, phone, total_experience_years (float), skills (list), "
        f"a 2-sentence summary, match_score (0-100), and concise bullet-point reasoning."
    )

    clients = _get_clients()
    for client in clients:
        for model_name in FALLBACK_GEMINI_MODELS:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=CombinedResumeAnalysis,
                        temperature=0.2,
                    ),
                )
                if response.text:
                    return CombinedResumeAnalysis.model_validate_json(response.text)
            except Exception as e:
                print(f"GEMINI FALLBACK ({model_name}):", repr(e))
                continue

    return _fallback_parse_and_score(job_title, required_keywords, resolved_text)


def generate_embedding(text_content: str) -> list[float] | None:
    """Generates a 768-dimensional pgvector embedding matching Vector(768)."""
    if not (text_content or "").strip():
        return None

    clients = _get_clients()
    for client in clients:
        for embed_model in ("gemini-embedding-001", "text-embedding-004"):
            try:
                response = client.models.embed_content(
                    model=embed_model,
                    contents=text_content[:1500],
                    config=types.EmbedContentConfig(output_dimensionality=768),
                )
                values = response.embeddings[0].values
                return values[:768] if len(values) >= 768 else None
            except Exception:
                continue
    return None


def parse_resume_with_gemini(raw_text: str) -> ExtractedResume:
    res = parse_and_evaluate_resume("General Role", "", [], raw_text)
    return ExtractedResume(
        full_name=res.full_name,
        email=res.email,
        phone=res.phone,
        total_experience_years=res.total_experience_years,
        skills=res.skills,
        summary=res.summary,
    )


def evaluate_candidate_fit(
    job_title: str,
    job_description: str,
    required_keywords: list[str],
    resume_text: str,
) -> CandidateEvaluation:
    res = parse_and_evaluate_resume(job_title, job_description, required_keywords, resume_text)
    return CandidateEvaluation(match_score=res.match_score, reasoning=res.reasoning)