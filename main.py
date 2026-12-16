from fastapi import FastAPI, HTTPException, Query
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
import io
import csv
from fastapi.responses import StreamingResponse

from job_scraper import CANONICAL_DEPARTMENTS, matches_department, is_full_time_job

# Retained only for compatibility with the retired legacy API.
jobs_cache: List[Dict[str, Any]] = []
last_refresh: float = 0.0
is_scraping = False


async def refresh_jobs(force: bool = False, sources: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    raise HTTPException(
        status_code=410,
        detail="The legacy direct-scraping service is retired; use administrator-approved sources in the primary backend.",
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Retired Legacy Job Scraper",
    description="Direct scraping is disabled; use the primary backend's administrator-approved source collection.",
    version="2.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {
        "service": "Retired Legacy Job Scraper",
        "status": "retired",
        "data_source": "disabled",
        "csv_dataset_used": False,
        "total_jobs_in_cache": len(jobs_cache),
        "last_refresh_utc": datetime.fromtimestamp(last_refresh, tz=timezone.utc).isoformat() if last_refresh else None,
        "is_currently_scraping": is_scraping
    }


@app.get("/sources")
def list_sources():
    """Return no sources from the retired legacy service."""
    return {
        "supported_portals": [],
        "status": "Legacy direct scraping is disabled; configure approved sources in the primary backend."
    }


@app.get("/departments")
def get_canonical_departments():
    """Returns the 14 canonical academic departments."""
    return {
        "departments": CANONICAL_DEPARTMENTS,
        "count": len(CANONICAL_DEPARTMENTS)
    }


@app.get("/jobs")
async def get_all_jobs(
    source: Optional[str] = Query(None, description="Filter by portal: LinkedIn, Naukri, Instahyre, RemoteOK, Arbeitnow, Jobicy, Remotive"),
    search: Optional[str] = Query(None, description="Search query across job title, company, or skills"),
    location: Optional[str] = Query(None, description="Filter by job location"),
    department: Optional[str] = Query(None, description="Filter by academic department (14 departments)"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of jobs to return"),
    page: int = Query(1, ge=1, description="Page number for pagination")
):
    """Legacy route retained for compatibility; direct scraping is disabled."""
    # If cache is empty and not currently scraping, populate from live portals
    if not jobs_cache:
        await refresh_jobs(force=True)

    results = jobs_cache

    # Strict Full-time only enforcement across all listings
    results = [
        j for j in results
        if is_full_time_job(
            title=j.get("job_title") or j.get("title") or "",
            description=j.get("description") or "",
            job_type=j.get("job_type") or ""
        )
    ]

    # Department filter (14 canonical departments)
    if department and isinstance(department, str):
        results = [j for j in results if matches_department(j, department)]

    # Source filter
    if source and isinstance(source, str):
        src_lower = source.strip().lower()
        results = [j for j in results if src_lower in j.get("source", "").lower()]

    # Keyword / Search filter
    if search and isinstance(search, str):
        q_lower = search.strip().lower()
        def matches_query(j):
            title = (j.get("job_title") or j.get("title") or "").lower()
            comp = (j.get("company") or "").lower()
            skills_val = j.get("skills", [])
            skills_text = " ".join(skills_val).lower() if isinstance(skills_val, list) else str(skills_val).lower()
            return q_lower in title or q_lower in comp or q_lower in skills_text
        results = [j for j in results if matches_query(j)]

    # Location filter
    if location and isinstance(location, str):
        loc_lower = location.strip().lower()
        results = [j for j in results if loc_lower in j.get("location", "").lower()]

    limit_val = limit if isinstance(limit, int) else 50
    page_val = page if isinstance(page, int) else 1

    total_matched = len(results)
    start_idx = (page_val - 1) * limit_val
    end_idx = start_idx + limit_val
    paginated_jobs = results[start_idx:end_idx]

    return {
        "status": "success",
        "data_source": "Live Recruitment Portals",
        "total_jobs": total_matched,
        "page": page_val,
        "page_size": limit_val,
        "jobs": paginated_jobs
    }


@app.post("/refresh")
@app.post("/scrape")
async def manual_refresh(
    sources: Optional[List[str]] = Query(None, description="Specific portals to scrape (e.g. ['LinkedIn', 'Instahyre'])")
):
    """
    Triggers an immediate live web scraping cycle directly against recruitment websites.
    """
    refreshed_jobs = await refresh_jobs(force=True, sources=sources)
    return {
        "message": "Live web scraping completed successfully from recruitment websites",
        "data_source": "Direct Web Scraping",
        "total_jobs_scraped": len(refreshed_jobs),
        "timestamp_utc": datetime.fromtimestamp(last_refresh, tz=timezone.utc).isoformat()
    }


@app.get("/stats")
def get_stats():
    """Returns portal and department distribution statistics of the live scraped jobs."""
    distribution: Dict[str, int] = {}
    dept_distribution: Dict[str, int] = {dept: 0 for dept in CANONICAL_DEPARTMENTS}

    full_time_jobs = [
        j for j in jobs_cache
        if is_full_time_job(
            title=j.get("job_title") or j.get("title") or "",
            description=j.get("description") or "",
            job_type=j.get("job_type") or ""
        )
    ]

    for j in full_time_jobs:
        src = j.get("source", "Unknown")
        distribution[src] = distribution.get(src, 0) + 1
        dept = j.get("department")
        if dept and dept in dept_distribution:
            dept_distribution[dept] += 1

    return {
        "total_live_jobs": len(full_time_jobs),
        "last_refresh_utc": datetime.fromtimestamp(last_refresh, tz=timezone.utc).isoformat() if last_refresh else None,
        "distribution_by_portal": distribution,
        "distribution_by_department": dept_distribution
    }


@app.get("/jobs/export-csv")
def export_scraped_csv():
    """
    Exports currently scraped in-memory jobs to a downloadable CSV stream.
    NOTE: This generates fresh CSV output from live scraped data; it never reads
    from any pre-existing CSV datasets.
    """
    if not jobs_cache:
        raise HTTPException(status_code=404, detail="No scraped jobs in memory to export.")

    output = io.StringIO()
    fieldnames = ["job_title", "company", "location", "skills", "job_url", "source", "posted_date", "collected_at"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for job in jobs_cache:
        row = dict(job)
        if isinstance(row.get("skills"), list):
            row["skills"] = ", ".join(row["skills"])
        writer.writerow({k: row.get(k, "") for k in fieldnames})

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=live_scraped_jobs.csv"}
    )
