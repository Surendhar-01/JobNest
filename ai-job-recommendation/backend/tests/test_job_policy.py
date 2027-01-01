import sqlite3
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app.database.repository import Repository
from app.models.job import Job
from app.services import collection, jobs
from app.services.jobs import is_full_time, is_linkedin_job
from app.services.live_scraper import is_full_time_job


@pytest.mark.parametrize(
    ('job_type', 'expected'),
    [
        ('Full-time', True),
        ('FULL_TIME', True),
        ('fulltime', True),
        ('Permanent', False),
        ('Regular', False),
        ('Contract', False),
        ('Internship', False),
        ('', False),
        (None, False),
    ],
)
def test_full_time_requires_explicit_full_time_type(job_type, expected):
    assert is_full_time_job(title='Software Engineer', job_type=job_type) is expected


@pytest.mark.parametrize(
    'job',
    [
        {'source': 'https://www.linkedin.com'},
        {'source': 'LinkedIn'},
        {'application_url': 'https://linkedin.com/jobs/view/123'},
        {'job_url': 'https://www.linkedin.com/jobs/view/456'},
    ],
)
def test_linkedin_jobs_are_identified(job):
    assert is_linkedin_job(job)


@pytest.mark.parametrize(
    ('job', 'expected'),
    [
        ({'employment_type': 'Full-time'}, True),
        ({'employment_type': 'FULL_TIME'}, True),
        ({'employment_type': 'Part-time', 'job_type': 'Full-time'}, False),
        ({'employment_type': 'Full-time', 'job_type': 'Contract'}, False),
        ({'job_type': 'Permanent'}, False),
    ],
)
def test_job_records_require_consistent_explicit_full_time_metadata(job, expected):
    assert is_full_time(job) is expected


def test_job_type_filter_rejects_non_full_time_requests():
    row = {
        'title': 'Backend Engineer',
        'job_type': 'Full-time',
        'employment_type': 'FULL_TIME',
    }
    assert jobs.filter_rows([row], job_type='Full-time') == [row]
    assert jobs.filter_rows([row], job_type='Part-time') == []


def test_collection_persists_only_explicitly_full_time_jobs():
    now = datetime.now(timezone.utc)
    source = {
        'id': 'approved-api',
        'url': 'https://jobs.example.org/api',
        'adapter': 'json_api',
    }
    rows = [
        Job(
            id='full-time',
            title='Backend Engineer',
            company='Example',
            job_type='Full-time',
            source=source['url'],
            application_url='https://jobs.example.org/apply/1',
            collected_at=now,
        ),
        Job(
            id='unknown',
            title='Frontend Engineer',
            company='Example',
            source=source['url'],
            application_url='https://jobs.example.org/apply/2',
            collected_at=now,
        ),
        Job(
            id='contract',
            title='Contract Engineer',
            company='Example',
            job_type='Contract',
            source=source['url'],
            application_url='https://jobs.example.org/apply/3',
            collected_at=now,
        ),
    ]
    repository = SimpleNamespace(
        all=MagicMock(return_value=[]),
        write=MagicMock(return_value=[]),
        delete=MagicMock(),
        update=MagicMock(return_value=[]),
    )
    scraper = SimpleNamespace(scrape=lambda: rows)

    with patch.object(collection, 'Repository', return_value=repository), \
         patch.object(collection, 'ApprovedJSONAPI', return_value=scraper):
        collection.collect_claimed(source, 'run-1')

    written = repository.write.call_args_list[0].args[1]
    assert [row['id'] for row in written] == ['full-time']
    assert written[0]['employment_type'] == 'FULL_TIME'
    assert written[0]['job_type'] == 'Full-time'


def test_database_rejects_active_jobs_without_explicit_full_time():
    repository = Repository(privileged=True)
    try:
        with pytest.raises(sqlite3.IntegrityError, match='explicitly full-time'):
            repository.write('jobs', {
                'id': '22222222-2222-4222-8222-222222222222',
                'title': 'Unknown Role',
                'job_type': '',
                'employment_type': None,
                'source': 'https://jobs.example.org',
                'collected_at': '2026-01-01T00:00:00+00:00',
                'is_active': True,
                'is_demo': False,
            })
    finally:
        repository._local.conn.close()


def test_local_source_cooldown_is_enforced():
    source, _ = collection.claim_collection('fake-jobs')
    assert source['last_attempt']
    with pytest.raises(HTTPException) as exc_info:
        collection.claim_collection('fake-jobs')
    assert exc_info.value.status_code == 409


def test_empty_job_database_does_not_trigger_live_collection(monkeypatch):
    monkeypatch.setattr(jobs, 'Repository', lambda: SimpleNamespace(all=lambda *args, **kwargs: []))
    assert jobs.jobs_all() == []


def test_jobs_all_caches_processed_rows_until_invalidated(monkeypatch):
    repository = SimpleNamespace(all=MagicMock(return_value=[{
        'id': 'job-1',
        'title': 'Python Backend Engineer',
        'company': 'Example',
        'description': 'Full-time software development role.',
        'skills': ['Python'],
        'job_type': 'Full-time',
        'employment_type': 'FULL_TIME',
        'source': 'https://jobs.example.org',
        'is_active': True,
        'is_demo': False,
    }]))
    monkeypatch.setattr(jobs, 'Repository', lambda: repository)

    first = jobs.jobs_all()
    first[0]['title'] = 'Mutated title'
    second = jobs.jobs_all()

    assert repository.all.call_count == 1
    assert second[0]['title'] == 'Python Backend Engineer'

    jobs.invalidate_jobs_cache()
    jobs.jobs_all()
    assert repository.all.call_count == 2
