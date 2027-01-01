from typing import Any

from fastapi import HTTPException

from app.services.groq_service import GroqServiceError, improve_resume_with_groq
from app.services.resumes import latest_resume


def generate_resume_improvements(
    user,
    resume_id: str | None = None,
    target_role: str | None = None,
) -> dict[str, Any]:
    resume = latest_resume(user, resume_id)
    analysis = resume.get("analysis") or {}
    if not analysis:
        raise HTTPException(422, "Analyze your uploaded resume first before requesting improvement suggestions")

    try:
        feedback = improve_resume_with_groq(analysis, target_role=target_role)
    except GroqServiceError as exc:
        raise HTTPException(exc.status_code, str(exc))

    return {
        "resume_id": resume["id"],
        "file_name": resume.get("file_name"),
        "target_role": target_role or "Full-time Role",
        **feedback,
    }
