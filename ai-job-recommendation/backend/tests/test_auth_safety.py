import hashlib
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core import settings
from app.database import sqlite_store
from app.main import app


client = TestClient(app)


def test_demo_login_is_disabled_without_explicit_opt_in(monkeypatch):
    monkeypatch.setattr(settings, 'DEMO_LOGIN_ENABLED', False)
    response = client.post('/api/auth/demo-login', json={'role': 'admin'})
    assert response.status_code == 403


def test_local_signup_requires_a_configured_signing_secret(monkeypatch):
    monkeypatch.setattr(sqlite_store, 'SECRET_KEY', '')
    response = client.post('/api/auth/signup', json={
        'full_name': 'Test User',
        'email': 'new-user@example.org',
        'password': 'long-enough-password',
    })
    assert response.status_code == 503


def test_local_password_recovery_does_not_claim_to_send_email():
    response = client.post('/api/auth/forgot-password', json={'email': 'user@example.org'})
    assert response.status_code == 503


def test_supabase_signup_without_session_reports_confirmation_required(monkeypatch):
    monkeypatch.setattr(settings, 'SUPABASE_URL', 'https://project.supabase.co')
    monkeypatch.setattr(settings, 'ANON_KEY', 'test-anon-key')
    auth = SimpleNamespace(sign_up=lambda payload: SimpleNamespace(
        user=SimpleNamespace(id='user-id'),
        session=None,
    ))
    with patch('app.database.repository.auth_client', return_value=SimpleNamespace(auth=auth)):
        response = client.post('/api/auth/signup', json={
            'full_name': 'Test User',
            'email': 'new-user@example.org',
            'password': 'long-enough-password',
        })

    assert response.status_code == 202
    assert response.json()['requires_email_confirmation'] is True
    assert 'token' not in response.json()


def test_local_password_hash_uses_salted_pbkdf2_and_verifies_legacy_hashes():
    password = 'correct horse battery staple'
    first = sqlite_store.hash_pw(password)
    second = sqlite_store.hash_pw(password)
    assert first.startswith('pbkdf2_sha256$')
    assert first != second
    assert sqlite_store.verify_pw(password, first)
    assert not sqlite_store.verify_pw('wrong password', first)
    legacy_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()
    assert sqlite_store.verify_pw(password, legacy_hash)

