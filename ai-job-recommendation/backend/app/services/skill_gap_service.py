from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from app.ai.resume import detect_skills
from app.database.repository import Repository
from app.services.groq_service import GroqServiceError, analyze_skill_gap_with_groq
from app.services.jobs import find_job, is_full_time, jobs_all

ROLE_SKILL_BASELINES: dict[str, list[str]] = {
    "java developer": ["Java", "Spring Boot", "SQL", "REST API", "Git", "Docker"],
    "python developer": ["Python", "FastAPI", "Django", "SQL", "Git", "Docker"],
    "frontend developer": ["JavaScript", "TypeScript", "React", "HTML", "CSS", "Git"],
    "full stack developer": ["JavaScript", "TypeScript", "React", "Node.js", "Python", "SQL", "Docker"],
    "data analyst": ["Python", "SQL", "Excel", "Pandas", "Power BI", "Tableau"],
    "machine learning engineer": ["Python", "Machine Learning", "PyTorch", "TensorFlow", "Scikit-Learn", "SQL"],
}


def _own(user, **filters):
    return {"user_id": "eq." + user.id, **filters}


def _candidate_verified_skills(user) -> list[str]:
    repo = Repository(user.token)
    rows = repo.select("resumes", _own(user, status="eq.analyzed"), "updated_at.desc", 1)
    analysis = (rows[0].get("analysis") or {}) if rows else {}
    raw = [
        *(user.profile.get("technical_skills") or []),
        *(user.profile.get("soft_skills") or []),
        *(analysis.get("technical_skills") or []),
        *(analysis.get("skills") or []),
    ]
    deduped: list[str] = []
    seen: set[str] = set()
    for skill in raw:
        text = str(skill).strip()
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            deduped.append(text)
    return deduped


def _fallback_roadmap(missing_skills: list[str], target_role: str) -> dict[str, Any]:
    roadmap = [
        {
            "skill": skill,
            "priority": "High" if idx <= 2 else "Medium",
            "why_important": f"Commonly required for full-time {target_role} roles.",
            "recommended_order": idx,
            "resources": [f"Official {skill} documentation", f"Hands-on {skill} project practice"],
        }
        for idx, skill in enumerate(missing_skills, start=1)
    ]
    explanation = (
        f"Compared your verified profile skills against full-time {target_role} requirements. "
        + (f"Focus on building {len(missing_skills)} missing skill(s) in priority order." if missing_skills else "Your verified skills cover all listed requirements!")
    )
    return {"explanation": explanation, "learning_roadmap": roadmap}


def analyze_skill_gap(user, job_id: str | None = None, target_role: str | None = None) -> dict[str, Any]:
    existing_skills = _candidate_verified_skills(user)
    existing_lower = {s.casefold() for s in existing_skills}

    job_desc = None
    required_skills: list[str] = []
    resolved_role = (target_role or "").strip()

    if job_id:
        job = find_job(str(job_id))
        if not is_full_time(job):
            raise HTTPException(422, "Skill gap analysis is only available for full-time jobs")
        resolved_role = resolved_role or f"{job.get('title') or 'Full-Time Role'} at {job.get('company') or 'Employer'}"
        job_desc = job.get("description") or ""
        required_skills = list(dict.fromkeys((job.get("skills") or []) + detect_skills(job_desc)))
    else:
        if not resolved_role:
            raise HTTPException(422, "Provide either a full-time job_id or a target_role")
        # Gather requirements from matching full-time DB jobs first, then role baseline
        role_lower = resolved_role.casefold()
        db_jobs = [
            j for j in jobs_all()
            if is_full_time(j) and role_lower in f"{j.get('title') or ''} {j.get('department') or ''}".casefold()
        ]
        skill_pool: list[str] = []
        for j in db_jobs[:5]:
            skill_pool.extend(j.get("skills") or [])
        for key, baseline in ROLE_SKILL_BASELINES.items():
            if key in role_lower or role_lower in key:
                skill_pool.extend(baseline)
                break
        required_skills = list(dict.fromkeys(skill_pool)) or ["Python", "SQL", "Git"]

    matching_skills = [s for s in required_skills if s.casefold() in existing_lower]
    missing_skills = [s for s in required_skills if s.casefold() not in existing_lower]

    try:
        ai_result = analyze_skill_gap_with_groq(
            existing_skills=existing_skills,
            matching_skills=matching_skills,
            missing_skills=missing_skills,
            target_role=resolved_role,
            job_description=job_desc,
        )
    except GroqServiceError:
        ai_result = _fallback_roadmap(missing_skills, resolved_role)

    roadmap = ai_result.get("learning_roadmap") or _fallback_roadmap(missing_skills, resolved_role)["learning_roadmap"]
    explanation = ai_result.get("explanation") or _fallback_roadmap(missing_skills, resolved_role)["explanation"]

    row = {
        "id": str(uuid4()),
        "user_id": user.id,
        "job_id": str(job_id) if job_id else None,
        "target_role": resolved_role,
        "existing_skills": existing_skills,
        "matching_skills": matching_skills,
        "missing_skills": missing_skills,
        "learning_roadmap": roadmap,
        "explanation": explanation,
    }
    saved = Repository(user.token).write("skill_gap_analysis", row)
    return saved[0] if saved else row


def list_skill_gap_analyses(user) -> list[dict[str, Any]]:
    return Repository(user.token).all("skill_gap_analysis", _own(user), "created_at.desc")
