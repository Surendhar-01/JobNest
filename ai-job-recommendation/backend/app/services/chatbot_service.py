import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import HTTPException

from app.database.repository import Repository
from app.services.groq_service import chat_with_groq
from app.services.jobs import filter_rows, is_full_time, jobs_all

UNSUPPORTED_JOB_TYPE_PATTERN = re.compile(
    r"\b(internships?|interns?|part[\s-]?time|freelance|freelancer|contract|contractor|contractual|temporary|temp\s+jobs?|apprenticeships?|apprentice|graduate\s+trainee)\b",
    re.IGNORECASE,
)

JOB_QUERY_HINT_PATTERN = re.compile(
    r"\b(jobs?|openings?|vacancies|hirings?|roles?|positions?|careers?|developer|engineer|analyst|manager|designer|python|java|react|sql|chennai|bangalore|bengaluru|hyderabad|remote|mumbai|pune|coimbatore)\b",
    re.IGNORECASE,
)

GREETING_OR_SHORT_PATTERN = re.compile(
    r"^(hi+|hello+|hey+|good\s+(morning|afternoon|evening)|thanks?|thank\s+you|how\s+are\s+you\??|what\s+can\s+you\s+do\??)$",
    re.IGNORECASE,
)


def _own(user, **filters):
    return {"user_id": "eq." + user.id, **filters}


def _latest_resume_analysis(user) -> dict[str, Any]:
    rows = Repository(user.token).select("resumes", _own(user, status="eq.analyzed"), "updated_at.desc", 1)
    return (rows[0].get("analysis") or {}) if rows else {}


def list_conversations(user) -> list[dict[str, Any]]:
    return Repository(user.token).all("chat_conversations", _own(user), "updated_at.desc")


def create_conversation(user, title: str | None = None) -> dict[str, Any]:
    clean_title = (title or "").strip()[:120] or "New Career Chat"
    row = {
        "id": str(uuid4()),
        "user_id": user.id,
        "title": clean_title,
    }
    res = Repository(user.token).write("chat_conversations", row)
    return res[0] if res else row


def get_conversation(user, conversation_id: str) -> dict[str, Any]:
    repo = Repository(user.token)
    convs = repo.select("chat_conversations", _own(user, id="eq." + str(conversation_id)), limit=1)
    if not convs:
        raise HTTPException(404, "Conversation not found")
    messages = repo.all(
        "chat_messages",
        {"conversation_id": "eq." + str(conversation_id), "user_id": "eq." + user.id},
        "created_at.asc",
    )
    return {"conversation": convs[0], "messages": messages}


def delete_conversation(user, conversation_id: str) -> None:
    repo = Repository(user.token)
    convs = repo.select("chat_conversations", _own(user, id="eq." + str(conversation_id)), limit=1)
    if not convs:
        raise HTTPException(404, "Conversation not found")
    repo.delete("chat_messages", {"conversation_id": "eq." + str(conversation_id), "user_id": "eq." + user.id})
    repo.delete("chat_conversations", _own(user, id="eq." + str(conversation_id)))


def _find_matching_full_time_jobs(
    query_text: str,
    profile: dict[str, Any],
    resume_analysis: dict[str, Any],
    limit: int = 5,
) -> list[dict[str, Any]]:
    all_jobs = [j for j in jobs_all() if is_full_time(j)]
    if not all_jobs:
        return []

    tokens = [
        t for t in re.findall(r"[a-zA-Z0-9+#.]{2,}", query_text.lower())
        if t not in {"find", "show", "me", "jobs", "job", "full", "time", "fulltime", "for", "with", "need", "want", "looking", "please", "the", "and", "current", "latest"}
    ]

    if "my profile" in query_text.lower() or "my skills" in query_text.lower() or "match my" in query_text.lower():
        user_skills = list(
            dict.fromkeys(
                [*(profile.get("technical_skills") or []), *(resume_analysis.get("skills") or [])]
            )
        )
        tokens.extend(s.lower() for s in user_skills[:5])

    if not tokens:
        return all_jobs[:limit]

    scored: list[tuple[int, dict[str, Any]]] = []
    for job in all_jobs:
        haystack = " ".join(
            [
                job.get("title") or "",
                job.get("company") or "",
                job.get("location") or "",
                job.get("department") or "",
                job.get("description") or "",
                " ".join(job.get("skills") or []),
            ]
        ).lower()
        hits = sum(1 for tok in tokens if tok in haystack)
        if hits > 0:
            scored.append((hits, job))

    scored.sort(key=lambda pair: (pair[0], pair[1].get("posted_date") or ""), reverse=True)
    return [job for _, job in scored[:limit]]


def send_message(
    user,
    message: str,
    conversation_id: str | None = None,
    use_web_search: bool = False,
) -> dict[str, Any]:
    text = (message or "").strip()
    if not text:
        raise HTTPException(422, "Message cannot be empty")

    repo = Repository(user.token)
    if conversation_id:
        conv_data = get_conversation(user, conversation_id)
        conv = conv_data["conversation"]
        history = conv_data["messages"]
    else:
        conv = create_conversation(user, title=text[:60])
        conversation_id = conv["id"]
        history = []

    # Save user message first
    user_msg_row = {
        "id": str(uuid4()),
        "conversation_id": str(conversation_id),
        "user_id": user.id,
        "role": "user",
        "message": text,
        "metadata": {},
    }
    repo.write("chat_messages", user_msg_row)

    # Auto-update title if still default
    if conv.get("title") == "New Career Chat" and len(history) == 0:
        repo.update("chat_conversations", {"title": text[:60]}, _own(user, id="eq." + str(conversation_id)))
        conv["title"] = text[:60]

    resume_analysis = _latest_resume_analysis(user)

    # Strict full-time enforcement when user asks for unsupported job types
    unsupported_match = UNSUPPORTED_JOB_TYPE_PATTERN.search(text)
    if unsupported_match and not re.search(r"\bfull[\s-]?time\b", text, re.IGNORECASE):
        requested = unsupported_match.group(0)
        reply_text = (
            f"I can only help with **full-time job opportunities**—this platform does not support {requested.lower()} "
            "or other non-full-time positions. If you'd like, tell me your preferred full-time role, skills, or city "
            "and I can search matching full-time openings for you!"
        )
        assistant_jobs: list[dict[str, Any]] = []
        sources: list[dict[str, str]] = []
    else:
        combined_context = " ".join([*(h.get("message") or "" for h in history[-4:] if h.get("role") == "user"), text])
        should_search_jobs = (
            not GREETING_OR_SHORT_PATTERN.match(text)
            and bool(JOB_QUERY_HINT_PATTERN.search(text))
            and len(text.split()) >= 2
        )
        matching_jobs = (
            _find_matching_full_time_jobs(combined_context, user.profile, resume_analysis, limit=5)
            if should_search_jobs
            else None
        )

        result = chat_with_groq(
            text,
            history=history,
            profile=user.profile,
            resume_analysis=resume_analysis,
            matching_jobs=matching_jobs,
            use_web_search=use_web_search,
        )
        reply_text = result["reply"] or "I'm here to help with your career, resume, skills, and full-time job search. How can I assist you?"
        sources = result.get("sources") or []
        assistant_jobs = [
            {
                "id": j["id"],
                "title": j.get("title"),
                "company": j.get("company"),
                "location": j.get("location"),
                "job_type": "Full-time",
                "employment_type": "FULL_TIME",
                "salary": j.get("salary"),
                "application_url": j.get("application_url"),
                "source": j.get("source"),
            }
            for j in (matching_jobs or [])
            if is_full_time(j)
        ]

    assistant_msg_row = {
        "id": str(uuid4()),
        "conversation_id": str(conversation_id),
        "user_id": user.id,
        "role": "assistant",
        "message": reply_text,
        "metadata": {"jobs": assistant_jobs, "sources": sources},
    }
    saved_assistant = repo.write("chat_messages", assistant_msg_row)
    repo.update(
        "chat_conversations",
        {"updated_at": datetime.now(timezone.utc).isoformat()},
        _own(user, id="eq." + str(conversation_id)),
    )

    return {
        "conversation": conv,
        "user_message": user_msg_row,
        "assistant_message": saved_assistant[0] if saved_assistant else assistant_msg_row,
        "reply": reply_text,
        "jobs": assistant_jobs,
        "sources": sources,
    }
