"""
resume_parser.py
------------------
Extracts plain text from an uploaded PDF or DOCX resume, then detects which
known skills (matching the tags used in data/questions.json) appear in it,
so the interview can be personalized to the candidate's background.

Wrapped in defensive try/except throughout — a malformed or unusual resume
file should never crash the app; it should just fall back to an empty/best
effort result.
"""

import os
import re

KNOWN_SKILLS = ["python", "sql", "java", "javascript", "react", "aws", "machine_learning"]

# Extra surface-form aliases so detection is a bit more forgiving.
SKILL_ALIASES = {
    "javascript": ["javascript", "js", "node.js", "nodejs"],
    "machine_learning": ["machine learning", "ml", "deep learning", "scikit-learn", "tensorflow", "pytorch"],
    "sql": ["sql", "mysql", "postgresql", "postgres", "sqlite"],
    "aws": ["aws", "amazon web services", "ec2", "s3 bucket", "lambda"],
    "react": ["react", "react.js", "reactjs"],
    "java": ["java "],
    "python": ["python"],
}


def extract_text_from_pdf(filepath: str) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(filepath)
        text_parts = []
        for page in reader.pages:
            try:
                text_parts.append(page.extract_text() or "")
            except Exception:
                continue
        return "\n".join(text_parts)
    except Exception:
        return ""


def extract_text_from_docx(filepath: str) -> str:
    try:
        import docx
        doc = docx.Document(filepath)
        return "\n".join(p.text for p in doc.paragraphs)
    except Exception:
        return ""


def extract_text(filepath: str) -> str:
    ext = filepath.rsplit(".", 1)[-1].lower() if "." in filepath else ""
    try:
        if ext == "pdf":
            return extract_text_from_pdf(filepath)
        elif ext == "docx":
            return extract_text_from_docx(filepath)
    except Exception:
        pass
    return ""


def detect_skills(resume_text: str) -> list:
    if not resume_text:
        return []
    text_lower = resume_text.lower()
    found = []
    for skill in KNOWN_SKILLS:
        aliases = SKILL_ALIASES.get(skill, [skill])
        if any(alias in text_lower for alias in aliases):
            found.append(skill)
    return found


def guess_name_or_headline(resume_text: str) -> str:
    """Best-effort: return the first non-empty line as a headline guess."""
    if not resume_text:
        return ""
    for line in resume_text.splitlines():
        clean = line.strip()
        if clean and len(clean) < 80:
            return clean
    return ""


def process_resume(filepath: str) -> dict:
    """Main entry point: returns extracted text + detected skills, never raises."""
    try:
        text = extract_text(filepath)
        skills = detect_skills(text)
        headline = guess_name_or_headline(text)
        return {
            "text": text[:8000],  # cap stored text to keep DB rows reasonable
            "skills": skills,
            "headline_guess": headline,
            "success": bool(text.strip()),
        }
    except Exception as e:
        return {"text": "", "skills": [], "headline_guess": "", "success": False, "error": str(e)}


def allowed_file(filename: str, allowed_extensions: set) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions
