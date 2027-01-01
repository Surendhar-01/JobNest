import ipaddress
import json
import logging
import os
import re
import textwrap
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from dotenv import load_dotenv
from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    Groq,
    RateLimitError,
)
from pydantic import ValidationError

from app.schemas.payloads import JobImport
from app.services.cleaner import clean_text, valid_url
from app.services.jobs import get_job_department, is_full_time
from app.services.live_scraper import extract_skills_from_text

load_dotenv()
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

_api_key = os.getenv("GROQ_API_KEY")
client = Groq(api_key=_api_key, timeout=45.0) if _api_key else None

MODEL = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"


class GroqServiceError(RuntimeError):
    """Structured error raised when Groq API calls fail or return invalid output."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


# ── Dedicated Reusable System Prompts ──

RESUME_ANALYSIS_PROMPT = textwrap.dedent("""\
    You are an expert resume analyst. Extract only information explicitly supported by the supplied resume.
    Return valid structured JSON. Never invent personal details, skills, education, work experience, or achievements.
    Use null or empty arrays when information is missing.
""").strip()

RESUME_IMPROVEMENT_PROMPT = textwrap.dedent("""\
    You are a senior technical career coach reviewing a student or professional resume for FULL-TIME roles.
    Analyze ONLY the supplied resume data without inventing experience, degrees, or projects.
    Return strictly valid JSON identifying resume strengths, missing information, weak descriptions,
    skill improvements, project description rewrites, professional summary improvements, relevant full-time
    job keywords, and overall quality feedback.
""").strip()

RECOMMENDATION_EXPLANATION_PROMPT = textwrap.dedent("""\
    You are an expert career recommendation assistant.
    Explain job suitability using the candidate profile and verified job information supplied to you.
    Do not invent job details or match percentages. The backend calculates match scores.
    The platform supports FULL-TIME JOBS ONLY. Never recommend another employment type.
""").strip()

CAREER_CHATBOT_PROMPT = textwrap.dedent("""\
    You are a friendly and knowledgeable career assistant.
    Respond naturally to greetings, general conversation, career questions, resume questions,
    skill questions, platform help questions, and job-search requests.
    Understand short and incomplete messages. Maintain conversation context and ask useful
    follow-up questions when necessary.

    Use the user's profile only when relevant and authorized.
    When providing job results, use only verified job records supplied by the backend.
    The platform supports FULL-TIME JOBS ONLY.
    Never invent job listings, companies, salaries, or application links.
    If a user requests an internship, part-time, freelance, contract, temporary, apprenticeship,
    graduate trainee, or other non-full-time position, politely explain that only full-time jobs are supported.
""").strip()

SKILL_GAP_PROMPT = textwrap.dedent("""\
    You are an expert career and technical skills advisor.
    Compare the candidate's verified skills with the supplied full-time job requirements.
    Identify why each missing skill matters, prioritize what to learn first, and produce a practical
    learning roadmap. Never claim that the candidate has skills that are not present in the supplied profile.
""").strip()

JOB_SEARCH_SYSTEM_PROMPT = textwrap.dedent("""\
    You are a job discovery assistant. Use browser_search to find real,
    currently active FULL-TIME job openings matching the user's query.
    Do not include internships, part-time, freelance, contract, temporary, apprenticeship, or graduate trainee roles.
    Return ONLY a valid JSON object with this exact shape:
    {
      "jobs": [
        {
          "title": "Exact job title",
          "company": "Hiring company name",
          "location": "City, State/Country or Remote",
          "description": "Concise factual summary of the role and requirements",
          "skills": ["Skill1", "Skill2"],
          "experience": "Experience requirement if stated, else null",
          "salary": "Salary range if stated, else null",
          "job_type": "Full-time",
          "work_mode": "Remote | Hybrid | On-site or null",
          "posted_date": "YYYY-MM-DD if stated, else null",
          "application_url": "Direct HTTPS URL to the job posting or application page",
          "source": "Base HTTPS URL of the job board or company careers site"
        }
      ]
    }
    Never invent companies, titles, or URLs. Omit any listing without a real URL or explicit full-time type.
""").strip()

_PLACEHOLDER_VALUES = {"none", "null", "n/a", "na", "not provided", "not specified", "unknown"}
_BLOCKED_HOSTS = {"localhost", "localhost.localdomain", "example.com", "example.org", "example.net"}
_VALID_WORK_MODES = {"Remote", "Hybrid", "On-site"}


def _get_client() -> Groq:
    global client
    if client is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise GroqServiceError("GROQ_API_KEY is not configured", status_code=503)
        client = Groq(api_key=api_key, timeout=45.0)
    return client


def _extract_json_block(text: str) -> Any:
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Empty response from Groq")

    candidates = [raw]
    fenced = re.findall(r"```(?:json)?\s*([\s\S]*?)```", raw, flags=re.IGNORECASE)
    candidates.extend(block.strip() for block in fenced if block.strip())

    for start_char, end_char in (("{", "}"), ("[", "]")):
        start = raw.find(start_char)
        end = raw.rfind(end_char)
        if start != -1 and end > start:
            candidates.append(raw[start : end + 1])

    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise ValueError("Groq response did not contain valid JSON")


def call_groq_chat(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.5,
    max_tokens: int = 2048,
    tools: list[dict[str, Any]] | None = None,
    response_format: dict[str, Any] | None = None,
):
    """Send a chat completion request to the configured Groq model with unified error handling."""
    kwargs: dict[str, Any] = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        kwargs["tools"] = tools
    if response_format:
        kwargs["response_format"] = response_format

    try:
        return _get_client().chat.completions.create(**kwargs)
    except GroqServiceError:
        raise
    except AuthenticationError:
        logging.error("Groq authentication failed: check GROQ_API_KEY")
        raise GroqServiceError("AI service authentication failed; verify GROQ_API_KEY configuration.", status_code=503)
    except RateLimitError:
        logging.warning("Groq API rate limit reached")
        raise GroqServiceError("AI service rate limit reached; please wait a moment and try again.", status_code=429)
    except APITimeoutError:
        logging.warning("Groq API request timed out")
        raise GroqServiceError("AI service request timed out; please try again.", status_code=504)
    except APIConnectionError:
        logging.warning("Groq API connection error")
        raise GroqServiceError("Unable to reach AI service; please try again shortly.", status_code=503)
    except APIStatusError as exc:
        logging.warning("Groq API returned error status %s", getattr(exc, "status_code", "unknown"))
        raise GroqServiceError("AI service is temporarily unavailable; please try again.", status_code=502)
    except Exception:
        logging.exception("Unexpected Groq SDK failure")
        raise GroqServiceError("AI service encountered an unexpected error.", status_code=502)


def call_groq_json(
    system_prompt: str,
    user_prompt: str,
    *,
    temperature: float = 0.1,
    max_tokens: int = 4096,
) -> dict[str, Any]:
    """Request and parse a structured JSON object from Groq."""
    response = call_groq_chat(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )
    content = (response.choices[0].message.content or "").strip()
    try:
        parsed = _extract_json_block(content)
    except ValueError as exc:
        logging.warning("Malformed JSON from Groq: %s", exc)
        raise GroqServiceError("AI service returned an invalid response format.", status_code=502) from exc
    if not isinstance(parsed, dict):
        raise GroqServiceError("AI service returned an unexpected JSON structure.", status_code=502)
    return parsed


def validate_public_url(value: Any) -> str | None:
    """Validate and normalize an absolute public HTTP(S) URL."""
    if not isinstance(value, str):
        return None
    cleaned = valid_url(value, "")
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    host = (parsed.hostname or "").lower()
    if not host or host in _BLOCKED_HOSTS or host.endswith((".local", ".internal")):
        return None
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return None
    except ValueError:
        if "." not in host:
            return None
    return cleaned


def _extract_executed_sources(message: Any) -> list[dict[str, str]]:
    """Extract and validate unique source links from Groq executed_tools."""
    sources: list[dict[str, str]] = []
    seen: set[str] = set()
    executed_tools = getattr(message, "executed_tools", None) or []
    for tool in executed_tools:
        for item in getattr(tool, "browser_results", None) or []:
            url = validate_public_url(getattr(item, "url", None))
            if url and url not in seen:
                seen.add(url)
                sources.append({"title": clean_text(getattr(item, "title", None)) or url, "url": url})
        search_results = getattr(tool, "search_results", None)
        for item in getattr(search_results, "results", None) or []:
            url = validate_public_url(getattr(item, "url", None))
            if url and url not in seen:
                seen.add(url)
                sources.append({"title": clean_text(getattr(item, "title", None)) or url, "url": url})
    return sources


def ask_ai_with_sources(message: str, use_web_search: bool = False) -> dict[str, Any]:
    """Send a standalone prompt to the configured Groq assistant."""
    tools = [{"type": "browser_search"}] if use_web_search else None
    response = call_groq_chat(
        messages=[
            {"role": "system", "content": CAREER_CHATBOT_PROMPT},
            {"role": "user", "content": message},
        ],
        temperature=0.5,
        max_tokens=2048,
        tools=tools,
    )
    msg = response.choices[0].message
    return {
        "reply": (msg.content or "").strip(),
        "sources": _extract_executed_sources(msg),
    }


def ask_ai(message: str, use_web_search: bool = False) -> str:
    return ask_ai_with_sources(message, use_web_search=use_web_search)["reply"]


def _clean_str_field(value: Any, default: str = "Not provided") -> str:
    if value is None:
        return default
    text = str(value).strip()
    if not text or text.lower() in _PLACEHOLDER_VALUES:
        return default
    return text


def _clean_str_list(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in items:
        text = str(item).strip()
        if text and text.lower() not in _PLACEHOLDER_VALUES and text.casefold() not in seen:
            seen.add(text.casefold())
            result.append(text)
    return result


def analyze_resume_with_groq(text: str) -> dict[str, Any]:
    """Extract structured candidate profile details from resume text via Groq."""
    sample_text = (text or "")[:15000]
    prompt = textwrap.dedent(f"""\
        Analyze the candidate resume text below with complete precision.
        Extract ONLY details explicitly present in the text. If missing, use null (or [] for lists).
        Return strictly valid JSON with this schema:
        {{
          "full_name": "Full name or null",
          "email": "Email or null",
          "phone": "Phone number or null",
          "location": "City/State/Country or null",
          "college": "College or University name or null",
          "degree": "Highest or current degree (e.g., B.Tech, B.E., M.Tech, MCA) or null",
          "current_year": "Year of study or Graduated or null",
          "department": "Department or Major or null",
          "graduation_year": "Graduation year or null",
          "cgpa": "CGPA/GPA/Percentage or null",
          "linkedin_url": "LinkedIn URL or null",
          "github_url": "GitHub URL or null",
          "portfolio_url": "Portfolio URL or null",
          "technical_skills": ["All technical skills explicitly mentioned"],
          "programming_languages": ["Programming languages explicitly mentioned"],
          "frameworks": ["Frameworks and libraries explicitly mentioned"],
          "tools_and_technologies": ["Databases, cloud, DevOps, tools explicitly mentioned"],
          "soft_skills": ["Interpersonal or soft skills explicitly mentioned"],
          "educational_qualifications": ["Degree, institution, dates, grades"],
          "work_experience": ["Role, company, duration, responsibilities"],
          "internships": ["Internship role, organization, duration, key work"],
          "projects": ["Project title, tech stack, outcome"],
          "certifications": ["Certification name, issuer, date"],
          "achievements": ["Honors, awards, hackathons, publications"],
          "career_interests": ["Target career domains or full-time roles"],
          "professional_summary": "Concise 2-3 sentence factual summary or null",
          "suggested_roles": ["Full-time job titles best aligned with the candidate"]
        }}

        Resume Content:
        {sample_text}
    """)

    parsed = call_groq_json(RESUME_ANALYSIS_PROMPT, prompt, temperature=0.1, max_tokens=4096)

    full_name = _clean_str_field(parsed.get("full_name") or parsed.get("name"))
    college = _clean_str_field(parsed.get("college"))
    degree = _clean_str_field(parsed.get("degree"))
    current_year = _clean_str_field(parsed.get("current_year"))
    department = _clean_str_field(parsed.get("department"))
    graduation_year = _clean_str_field(parsed.get("graduation_year"))
    cgpa = _clean_str_field(parsed.get("cgpa"))
    email = _clean_str_field(parsed.get("email"))
    phone = _clean_str_field(parsed.get("phone"))
    location = _clean_str_field(parsed.get("location"))
    linkedin_url = _clean_str_field(parsed.get("linkedin_url"))
    github_url = _clean_str_field(parsed.get("github_url"))
    portfolio_url = _clean_str_field(parsed.get("portfolio_url"))

    prog_langs = _clean_str_list(parsed.get("programming_languages"))
    frameworks = _clean_str_list(parsed.get("frameworks"))
    tools_tech = _clean_str_list(parsed.get("tools_and_technologies"))
    tech_skills = _clean_str_list(
        _clean_str_list(parsed.get("technical_skills")) + prog_langs + frameworks + tools_tech
    )
    soft_skills = _clean_str_list(parsed.get("soft_skills"))
    all_skills = _clean_str_list(tech_skills + soft_skills)

    edu_qual = _clean_str_list(parsed.get("educational_qualifications") or parsed.get("education"))
    work_exp = _clean_str_list(parsed.get("work_experience") or parsed.get("experience"))
    internships = _clean_str_list(parsed.get("internships"))
    projects = _clean_str_list(parsed.get("projects"))
    certifications = _clean_str_list(parsed.get("certifications"))
    achievements = _clean_str_list(parsed.get("achievements"))
    career_interests = _clean_str_list(parsed.get("career_interests"))
    suggested_roles = _clean_str_list(parsed.get("suggested_roles"))
    summary = _clean_str_field(parsed.get("professional_summary") or parsed.get("summary"))

    combined_exp = [f"Work: {w}" for w in work_exp] + [f"Internship: {i}" for i in internships]

    return {
        "name": None if full_name == "Not provided" else full_name,
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "location": location,
        "college": college,
        "degree": degree,
        "current_year": current_year,
        "department": department,
        "graduation_year": graduation_year,
        "cgpa": cgpa,
        "linkedin_url": linkedin_url,
        "github_url": github_url,
        "portfolio_url": portfolio_url,
        "technical_skills": tech_skills,
        "programming_languages": prog_langs,
        "frameworks": frameworks,
        "tools_and_technologies": tools_tech,
        "soft_skills": soft_skills,
        "skills": all_skills,
        "educational_qualifications": edu_qual,
        "education": edu_qual,
        "work_experience": work_exp,
        "internships": internships,
        "experience": combined_exp or work_exp or internships,
        "projects": projects,
        "certifications": certifications,
        "achievements": achievements,
        "career_interests": career_interests,
        "professional_summary": "" if summary == "Not provided" else summary,
        "summary": summary,
        "suggested_roles": suggested_roles,
        "provenance": f"Groq AI ({MODEL}) extraction; review and confirm before saving",
    }


def improve_resume_with_groq(analysis: dict[str, Any], target_role: str | None = None) -> dict[str, Any]:
    """Generate actionable resume improvement feedback using Groq without modifying source data."""
    payload = json.dumps(
        {
            "target_role": target_role or "Full-time Software / Engineering Role",
            "resume_analysis": {
                "full_name": analysis.get("full_name"),
                "degree": analysis.get("degree"),
                "department": analysis.get("department"),
                "technical_skills": analysis.get("technical_skills") or analysis.get("skills") or [],
                "soft_skills": analysis.get("soft_skills") or [],
                "education": analysis.get("educational_qualifications") or analysis.get("education") or [],
                "work_experience": analysis.get("work_experience") or [],
                "projects": analysis.get("projects") or [],
                "certifications": analysis.get("certifications") or [],
                "achievements": analysis.get("achievements") or [],
                "summary": analysis.get("professional_summary") or analysis.get("summary") or "",
            },
        },
        ensure_ascii=False,
    )
    prompt = textwrap.dedent(f"""\
        Review this candidate resume profile for full-time employment readiness and return strictly valid JSON:
        {{
          "strengths": ["2-5 specific strengths observed in the resume"],
          "missing_information": ["Missing sections or details recruiters expect"],
          "weak_descriptions": ["Specific bullet points or areas that lack measurable impact"],
          "skill_improvements": ["Concrete technical/soft skills to strengthen or highlight"],
          "project_suggestions": ["Suggestions to make existing project descriptions stronger with metrics/stack"],
          "summary_improvements": "A sharper, truthful rewritten professional summary based only on existing facts",
          "recommended_keywords": ["ATS-friendly keywords relevant to full-time target roles"],
          "quality_feedback": "Concise overall quality assessment and next best steps"
        }}

        Candidate Resume Data:
        {payload}
    """)

    parsed = call_groq_json(RESUME_IMPROVEMENT_PROMPT, prompt, temperature=0.3, max_tokens=3072)
    return {
        "strengths": _clean_str_list(parsed.get("strengths")),
        "missing_information": _clean_str_list(parsed.get("missing_information")),
        "weak_descriptions": _clean_str_list(parsed.get("weak_descriptions")),
        "skill_improvements": _clean_str_list(parsed.get("skill_improvements")),
        "project_suggestions": _clean_str_list(parsed.get("project_suggestions")),
        "summary_improvements": _clean_str_field(parsed.get("summary_improvements"), ""),
        "recommended_keywords": _clean_str_list(parsed.get("recommended_keywords")),
        "quality_feedback": _clean_str_field(parsed.get("quality_feedback"), ""),
    }


def explain_recommendation_with_groq(
    profile: dict[str, Any],
    analysis: dict[str, Any],
    job: dict[str, Any],
    score_breakdown: dict[str, Any],
) -> str:
    """Use Groq to explain why a verified full-time job matches the candidate."""
    context = json.dumps(
        {
            "candidate": {
                "department": profile.get("department"),
                "degree": profile.get("degree"),
                "experience_years": profile.get("experience_years"),
                "preferred_location": profile.get("preferred_location"),
                "skills": list(
                    dict.fromkeys(
                        [*(profile.get("technical_skills") or []), *(analysis.get("skills") or [])]
                    )
                ),
            },
            "job": {
                "title": job.get("title"),
                "company": job.get("company"),
                "location": job.get("location"),
                "employment_type": "FULL_TIME",
                "skills": job.get("skills") or [],
                "qualification": job.get("qualification"),
                "experience": job.get("experience"),
                "description": (job.get("description") or "")[:1200],
            },
            "deterministic_match": {
                "overall_score": score_breakdown.get("score"),
                "matching_skills": score_breakdown.get("matching_skills") or [],
                "missing_skills": score_breakdown.get("missing_skills") or [],
                "eligibility": score_breakdown.get("eligibility"),
                "breakdown_percentages": score_breakdown.get("breakdown_percentages") or {},
            },
        },
        ensure_ascii=False,
    )
    prompt = textwrap.dedent(f"""\
        Provide a clear, helpful 3-5 sentence explanation covering:
        1. Why this full-time job matches the candidate (referencing the backend match score of {score_breakdown.get('score')}%).
        2. Which candidate skills match and which missing skills should be improved.
        3. Practical advice on suitability.
        Stick strictly to the supplied data.

        Data:
        {context}
    """)
    response = call_groq_chat(
        messages=[
            {"role": "system", "content": RECOMMENDATION_EXPLANATION_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.3,
        max_tokens=1024,
    )
    return (response.choices[0].message.content or "").strip()


def chat_with_groq(
    message: str,
    *,
    history: list[dict[str, str]] | None = None,
    profile: dict[str, Any] | None = None,
    resume_analysis: dict[str, Any] | None = None,
    matching_jobs: list[dict[str, Any]] | None = None,
    use_web_search: bool = False,
) -> dict[str, Any]:
    """Multi-turn career chatbot grounded in authorized user profile and verified full-time DB jobs."""
    context_sections: list[str] = []

    if profile:
        skills = list(
            dict.fromkeys(
                [
                    *(profile.get("technical_skills") or []),
                    *((resume_analysis or {}).get("technical_skills") or []),
                    *((resume_analysis or {}).get("skills") or []),
                ]
            )
        )
        context_sections.append(
            "Authorized User Profile Context:\n"
            + json.dumps(
                {
                    "name": profile.get("full_name"),
                    "department": profile.get("department"),
                    "degree": profile.get("degree"),
                    "preferred_location": profile.get("preferred_location"),
                    "experience_years": profile.get("experience_years"),
                    "skills": skills[:25],
                    "resume_summary": (resume_analysis or {}).get("professional_summary")
                    or (resume_analysis or {}).get("summary"),
                },
                ensure_ascii=False,
            )
        )

    if matching_jobs is not None:
        safe_jobs = [
            {
                "id": j.get("id"),
                "title": j.get("title"),
                "company": j.get("company"),
                "location": j.get("location"),
                "employment_type": "FULL_TIME",
                "skills": (j.get("skills") or [])[:8],
                "salary": j.get("salary"),
                "experience": j.get("experience"),
                "application_url": j.get("application_url"),
                "source": j.get("source"),
            }
            for j in matching_jobs
            if is_full_time(j)
        ]
        if safe_jobs:
            context_sections.append(
                "Verified Full-Time Job Records from Database (present ONLY these jobs when citing openings):\n"
                + json.dumps(safe_jobs, ensure_ascii=False)
            )
        else:
            context_sections.append(
                "Database Job Search Result: 0 matching full-time jobs were found in the verified database for this query. "
                "Do NOT invent any jobs. Suggest adjusting filters, role, or location, or refreshing job sources."
            )

    messages: list[dict[str, str]] = [{"role": "system", "content": CAREER_CHATBOT_PROMPT}]
    if context_sections:
        messages.append({"role": "system", "content": "\n\n".join(context_sections)})

    for turn in (history or [])[-12:]:
        role = turn.get("role")
        content = (turn.get("message") or turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": message})

    tools = [{"type": "browser_search"}] if use_web_search else None
    response = call_groq_chat(messages=messages, temperature=0.5, max_tokens=2048, tools=tools)
    msg = response.choices[0].message
    return {
        "reply": (msg.content or "").strip(),
        "sources": _extract_executed_sources(msg),
    }


def analyze_skill_gap_with_groq(
    *,
    existing_skills: list[str],
    matching_skills: list[str],
    missing_skills: list[str],
    target_role: str,
    job_description: str | None = None,
) -> dict[str, Any]:
    """Use Groq to explain missing skill importance and build a structured learning roadmap."""
    context = json.dumps(
        {
            "target_role": target_role,
            "existing_skills": existing_skills,
            "matching_skills": matching_skills,
            "missing_skills": missing_skills,
            "job_context": (job_description or "")[:1200],
        },
        ensure_ascii=False,
    )
    prompt = textwrap.dedent(f"""\
        Create a skill gap explanation and learning roadmap for this full-time target role.
        Return strictly valid JSON:
        {{
          "explanation": "Concise explanation of why the missing skills matter for the target role",
          "learning_roadmap": [
            {{
              "skill": "Missing skill name",
              "priority": "High | Medium | Low",
              "why_important": "Why this skill matters for the role",
              "recommended_order": 1,
              "resources": ["Official docs or trusted free learning resource name"]
            }}
          ]
        }}
        Only reference skills actually listed in existing_skills or missing_skills.

        Data:
        {context}
    """)
    parsed = call_groq_json(SKILL_GAP_PROMPT, prompt, temperature=0.2, max_tokens=3072)
    roadmap_items = parsed.get("learning_roadmap") if isinstance(parsed.get("learning_roadmap"), list) else []
    cleaned_roadmap = []
    for idx, item in enumerate(roadmap_items, start=1):
        if not isinstance(item, dict):
            continue
        skill_name = _clean_str_field(item.get("skill"), "")
        if not skill_name:
            continue
        priority = item.get("priority") if item.get("priority") in ("High", "Medium", "Low") else "Medium"
        cleaned_roadmap.append(
            {
                "skill": skill_name,
                "priority": priority,
                "why_important": _clean_str_field(item.get("why_important"), ""),
                "recommended_order": int(item.get("recommended_order") or idx),
                "resources": _clean_str_list(item.get("resources")),
            }
        )
    return {
        "explanation": _clean_str_field(parsed.get("explanation"), ""),
        "learning_roadmap": cleaned_roadmap,
    }


def _parse_jobs_payload(text: str) -> list[dict[str, Any]]:
    try:
        parsed = _extract_json_block(text)
    except ValueError:
        return []
    if isinstance(parsed, dict) and isinstance(parsed.get("jobs"), list):
        return [item for item in parsed["jobs"] if isinstance(item, dict)]
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    return []


def _normalize_optional_text(value: Any) -> str | None:
    text = clean_text(value)
    if not text or text.casefold() in _PLACEHOLDER_VALUES:
        return None
    return text


def _normalize_posted_date(value: Any) -> str | None:
    text = _normalize_optional_text(value)
    if text:
        try:
            return date.fromisoformat(text[:10]).isoformat()
        except ValueError:
            return None
    return None


def validate_discovered_job(raw_job: dict[str, Any]) -> dict[str, Any] | None:
    """Validate and normalize a web-discovered full-time job listing before saving or returning."""
    if not isinstance(raw_job, dict):
        return None

    title = _normalize_optional_text(raw_job.get("title"))
    company = _normalize_optional_text(raw_job.get("company"))
    application_url = validate_public_url(raw_job.get("application_url"))
    if not title or not company or not application_url:
        return None

    parsed_app = urlsplit(application_url)
    source_url = validate_public_url(raw_job.get("source")) or f"{parsed_app.scheme}://{parsed_app.netloc}"

    location = _normalize_optional_text(raw_job.get("location"))
    description = _normalize_optional_text(raw_job.get("description"))
    experience = _normalize_optional_text(raw_job.get("experience"))
    salary = _normalize_optional_text(raw_job.get("salary"))
    qualification = _normalize_optional_text(raw_job.get("qualification"))
    job_type = _normalize_optional_text(raw_job.get("job_type")) or ""
    emp_type = _normalize_optional_text(raw_job.get("employment_type")) or ""

    raw_work_mode = _normalize_optional_text(raw_job.get("work_mode"))
    work_mode = raw_work_mode if raw_work_mode in _VALID_WORK_MODES else (
        "Remote" if "remote" in (location or "").casefold() else None
    )

    raw_skills = raw_job.get("skills") if isinstance(raw_job.get("skills"), list) else []
    cleaned_skills = [s for item in raw_skills if (s := _normalize_optional_text(item))]
    inferred_skills = extract_skills_from_text(f"{title} {description}")
    skills = list(dict.fromkeys(cleaned_skills + inferred_skills))

    candidate_check = {
        "title": title,
        "description": description,
        "job_type": job_type,
        "employment_type": emp_type,
        "skills": skills,
        "department": _normalize_optional_text(raw_job.get("department")),
    }
    if not is_full_time(candidate_check):
        return None

    department = get_job_department(candidate_check)
    posted_date = _normalize_posted_date(raw_job.get("posted_date"))
    source_job_id = str(uuid5(NAMESPACE_URL, application_url))

    try:
        validated = JobImport(
            title=title[:200],
            company=company[:200],
            location=location[:200],
            description=description[:30000],
            skills=skills or None,
            salary=salary,
            experience=experience,
            qualification=qualification,
            department=department,
            job_type="Full-time",
            work_mode=work_mode,
            source=source_url,
            application_url=application_url,
            source_job_id=source_job_id,
            posted_date=posted_date,
            is_demo=False,
        )
    except ValidationError:
        return None

    row = validated.model_dump(mode="json")
    row.update(
        id=str(uuid5(NAMESPACE_URL, f"{row['source']}#{source_job_id}")),
        employment_type="FULL_TIME",
        collected_at=datetime.now(timezone.utc).isoformat(),
        is_active=True,
    )
    return row


def search_jobs_with_web_search(
    query: str,
    save: bool = False,
    verify_links: bool = False,
) -> dict[str, Any]:
    """Use Groq browser_search to discover current full-time jobs, validate details & links, and optionally save."""
    if verify_links:
        raise GroqServiceError(
            "Automated link verification is disabled; review application links manually.",
            status_code=501,
        )
    if save:
        raise GroqServiceError(
            "AI-discovered jobs cannot be published automatically; use the administrator import workflow after review.",
            status_code=403,
        )

    response = call_groq_chat(
        messages=[
            {"role": "system", "content": JOB_SEARCH_SYSTEM_PROMPT},
            {"role": "user", "content": query},
        ],
        tools=[{"type": "browser_search"}],
        temperature=0.2,
        max_tokens=4096,
    )
    msg = response.choices[0].message
    sources = _extract_executed_sources(msg)
    raw_jobs = _parse_jobs_payload(msg.content or "")

    validated_jobs: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    rejected = 0

    for raw_job in raw_jobs:
        validated = validate_discovered_job(raw_job)
        if not validated or validated["application_url"] in seen_urls:
            rejected += 1
            continue
        seen_urls.add(validated["application_url"])
        validated_jobs.append(validated)

    return {
        "query": query,
        "jobs": validated_jobs,
        "saved": 0,
        "rejected": rejected,
        "sources": sources,
    }
