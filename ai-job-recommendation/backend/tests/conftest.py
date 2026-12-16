import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import settings
from app.database import sqlite_store
from app.database.repository import Repository
from app.services.jobs import invalidate_jobs_cache


@pytest.fixture(autouse=True)
def isolate_backend_state(tmp_path, monkeypatch):
    invalidate_jobs_cache()
    data_dir = tmp_path / 'data'
    monkeypatch.setattr(settings, 'SUPABASE_URL', '')
    monkeypatch.setattr(settings, 'ANON_KEY', '')
    monkeypatch.setattr(settings, 'SERVICE_KEY', '')
    monkeypatch.setattr(settings, 'DEMO_LOGIN_ENABLED', True)
    monkeypatch.setattr(settings, 'ROOT', tmp_path)
    monkeypatch.setattr(sqlite_store, 'DATA_DIR', data_dir)
    monkeypatch.setattr(sqlite_store, 'DB_PATH', data_dir / 'app.db')
    monkeypatch.setattr(sqlite_store, 'STORAGE_DIR', data_dir / 'resumes')
    monkeypatch.setattr(sqlite_store, 'SECRET_KEY', 'unit-test-signing-key-with-32-chars')

    repository = Repository(privileged=True)
    repository.write('jobs', {
        'id': '11111111-1111-4111-8111-111111111111',
        'title': 'Python Backend Engineer',
        'company': 'Test Engineering Ltd',
        'location': 'Chennai',
        'description': 'Full-time role building Python and React services.',
        'skills': ['Python', 'React', 'FastAPI'],
        'job_type': 'Full-time',
        'employment_type': 'FULL_TIME',
        'application_url': 'https://careers.example.org/jobs/python-backend',
        'source': 'https://careers.example.org',
        'collected_at': '2026-01-01T00:00:00+00:00',
        'is_active': True,
        'is_demo': False,
    })
    repository._local.conn.close()
    yield
    invalidate_jobs_cache()
