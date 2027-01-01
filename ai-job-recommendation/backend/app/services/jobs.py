from datetime import date
from copy import deepcopy
import logging
import re
from threading import Lock
import time
from app.database.repository import Repository
from fastapi import HTTPException
from app.services.live_scraper import (
    CANONICAL_DEPARTMENTS,
    normalize_department,
    infer_department,
    is_full_time_job,
)

logger = logging.getLogger("jobs_service")
_JOBS_CACHE_TTL_SECONDS = 10
_jobs_cache_lock = Lock()
_jobs_cache: list[dict] | None = None
_jobs_cache_expires_at = 0.0


def is_linkedin_job(job) -> bool:
    values = (
        job.get('source'),
        job.get('application_url'),
        job.get('job_url'),
        job.get('url'),
    )
    return any(
        isinstance(value, str) and (
            'linkedin.com' in value.casefold()
            or value.strip().casefold() == 'linkedin'
        )
        for value in values
    )


def invalidate_jobs_cache():
    global _jobs_cache, _jobs_cache_expires_at
    with _jobs_cache_lock:
        _jobs_cache = None
        _jobs_cache_expires_at = 0.0

def is_full_time(job) -> bool:
    """
    STRICT REQUIREMENT: Only display explicitly full-time job openings.
    Rejects missing/unknown employment types as well as part-time, internship,
    freelance, contract, temporary, apprenticeship, and graduate trainee jobs.
    """
    if not job:
        return False
    title = job.get('title') or job.get('job_title') or ''
    desc = job.get('description') or ''
    emp_type = str(job.get('employment_type') or '').strip()
    if emp_type and not is_full_time_job(title=title, description=desc, job_type=emp_type):
        return False
    job_type = job.get('job_type') or emp_type
    return is_full_time_job(title=title, description=desc, job_type=job_type)


def is_expired(job) -> bool:
    expiry = str(job.get('expiry_date') or '').strip()
    if not expiry:
        return False
    try:
        return date.fromisoformat(expiry[:10]) < date.today()
    except ValueError:
        return False

def get_job_department(job) -> str:
    """
    Determines the canonical academic department for a job.
    Uses the hierarchical classifier (title -> skills -> description).
    Falls back to valid stored department if title is generic/unspecified.
    """
    title = job.get('title') or job.get('job_title') or ''
    skills = job.get('skills') or []
    desc = job.get('description') or ''

    # Check hierarchical classifier
    inferred = infer_department(title, skills, desc)

    # If inferred department is not CSE, or if title explicitly matches CSE keywords, use inferred
    t_clean = f" {title.lower()} "
    if inferred != "Computer Science & Engineering" or re.search(r'\b(software|developer|frontend|backend|full stack|fullstack|web developer|java|python|c\+\+|dotnet|\.net|react|angular|node|ios|android|mobile developer|programmer|qa|tester|test engineer)\b', t_clean):
        return inferred

    # Fallback to stored department if valid
    stored_dept = job.get('department')
    if stored_dept:
        normalized_stored = normalize_department(stored_dept)
        if normalized_stored in CANONICAL_DEPARTMENTS:
            return normalized_stored

    return inferred or "Computer Science & Engineering"

def matches_department(job, requested_department: str) -> bool:
    """
    Checks if a job belongs strictly to the requested academic department.
    Handles department abbreviations and full titles cleanly.
    """
    if not requested_department:
        return True

    target = normalize_department(requested_department)
    if not target:
        return True

    job_dept = get_job_department(job)
    return job_dept.casefold() == target.casefold()

def jobs_all():
    global _jobs_cache, _jobs_cache_expires_at
    try:
        with _jobs_cache_lock:
            now = time.monotonic()
            if _jobs_cache is not None and now < _jobs_cache_expires_at:
                return deepcopy(_jobs_cache)

            rows = Repository().all('jobs', {'is_active': 'eq.true'})
            real_rows = []
            for row in rows:
                job = dict(row)
                if job.get('is_demo') or 'fake-jobs' in (job.get('source') or ''):
                    continue
                if is_linkedin_job(job):
                    continue
                if not is_full_time(job) or is_expired(job):
                    continue
                job['department'] = get_job_department(job)
                job['job_type'] = 'Full-time'
                job['employment_type'] = 'FULL_TIME'
                real_rows.append(job)

            _jobs_cache = real_rows
            _jobs_cache_expires_at = time.monotonic() + _JOBS_CACHE_TTL_SECONDS
            return deepcopy(real_rows)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Could not load job listings")
        raise HTTPException(503, 'Job listings are temporarily unavailable') from exc

def find_job(job_id):
    for job in jobs_all():
        if str(job['id']) == str(job_id):
            return job
    raise HTTPException(404, 'Job not found')

def filter_rows(rows, q=None, title=None, company=None, location=None, skills=None, department=None,
                experience=None, job_type=None, work_mode=None, salary_min=None, source=None, sort='date'):
    def contains(value, query):
        return not query or query.casefold() in (value or '').casefold()

    filtered = []
    for job in rows:
        # STRICT REQUIREMENT 1: Only display full-time job openings
        if not is_full_time(job):
            continue

        if job_type:
            requested_type = re.sub(r'[\s_-]+', '', job_type).casefold()
            if requested_type != 'fulltime':
                continue

        # STRICT REQUIREMENT 2: When a user selects a department, display ONLY jobs related to that department
        if department and not matches_department(job, department):
            continue

        # Keyword Search across title, company, location, description, and skills
        if not contains(' '.join([job.get(k) or '' for k in ('title', 'company', 'location', 'description')] + (job.get('skills') or [])), q):
            continue

        # Standard facet filters
        if not all(contains(job.get(k), v) for k, v in [
            ('title', title),
            ('company', company),
            ('location', location),
            ('work_mode', work_mode),
            ('source', source)
        ]):
            continue

        if skills and not {s.strip().casefold() for s in skills.split(',') if s.strip()}.issubset({s.casefold() for s in job.get('skills') or []}):
            continue
        if experience is not None and (job.get('experience_min') is None or job['experience_min'] > experience):
            continue
        if salary_min is not None and (job.get('salary_max') is None or job['salary_max'] < salary_min):
            continue

        filtered.append(job)

    if sort == 'title':
        filtered.sort(key=lambda j: (j.get('title') or '').casefold())
    else:
        filtered.sort(key=lambda j: (j.get('posted_date') or '', str(j.get('id', ''))), reverse=True)
    return filtered

def paginate(rows, page=1, page_size=12):
    return {
        'items': rows[(page - 1) * page_size : page * page_size],
        'total': len(rows),
        'page': page,
        'page_size': page_size
    }
