"""Persistent SQLite database and local file storage fallback.
Enables full application functionality (Auth, Jobs, Resumes, NLP, AI Recommendations, Saved Jobs, Applications, Admin Scrapers)
both in offline/local mode and when Supabase credentials are not yet configured.
"""
import base64
import hashlib
import hmac
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from app.core import settings

DATA_DIR = Path(__file__).resolve().parents[2] / 'data'
DB_PATH = DATA_DIR / 'app.db'
STORAGE_DIR = DATA_DIR / 'resumes'
SECRET_KEY = os.getenv('JWT_SECRET', '').strip()
DEMO_EMAILS = frozenset({'admin@pathfinder.io', 'alex.student@pathfinder.io'})
PASSWORD_HASH_ITERATIONS = 600_000

JSON_FIELDS = {
    'technical_skills', 'soft_skills', 'certifications', 'projects',
    'skills', 'preferred_skills', 'analysis', 'history', 'explanation', 'config', 'details',
    'metadata', 'existing_skills', 'matching_skills', 'missing_skills', 'learning_roadmap'
}

def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS auth_users (
        id TEXT PRIMARY KEY,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'student',
        created_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS profiles (
        id TEXT PRIMARY KEY REFERENCES auth_users(id) ON DELETE CASCADE,
        full_name TEXT NOT NULL DEFAULT '',
        email TEXT,
        role TEXT NOT NULL DEFAULT 'student',
        phone TEXT,
        photo_url TEXT,
        department TEXT,
        degree TEXT,
        college TEXT,
        graduation_year INTEGER,
        current_location TEXT,
        preferred_location TEXT,
        preferred_job_type TEXT,
        expected_salary REAL,
        technical_skills TEXT NOT NULL DEFAULT '[]',
        soft_skills TEXT NOT NULL DEFAULT '[]',
        certifications TEXT NOT NULL DEFAULT '[]',
        projects TEXT NOT NULL DEFAULT '[]',
        internship_experience TEXT,
        work_experience TEXT,
        experience_years REAL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY,
        source_job_id TEXT,
        title TEXT,
        company TEXT,
        location TEXT,
        description TEXT,
        skills TEXT DEFAULT '[]',
        experience TEXT,
        salary TEXT,
        job_type TEXT,
        posted_date TEXT,
        application_url TEXT,
        source TEXT NOT NULL,
        collected_at TEXT NOT NULL,
        qualification TEXT,
        department TEXT,
        work_mode TEXT,
        experience_min REAL,
        salary_min REAL,
        salary_max REAL,
        employment_type TEXT,
        company_logo TEXT,
        preferred_skills TEXT DEFAULT '[]',
        expiry_date TEXT,
        is_active INTEGER NOT NULL DEFAULT 1,
        is_demo INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(source, source_job_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS user_skills (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        skill TEXT NOT NULL,
        category TEXT NOT NULL DEFAULT 'technical',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(user_id, skill)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS resumes (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        file_name TEXT NOT NULL,
        storage_path TEXT NOT NULL UNIQUE,
        mime_type TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'uploaded',
        extracted_text TEXT,
        analysis TEXT,
        reviewed INTEGER NOT NULL DEFAULT 0,
        error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS job_skills (
        id TEXT PRIMARY KEY,
        job_id TEXT NOT NULL,
        skill TEXT NOT NULL,
        mandatory INTEGER NOT NULL DEFAULT 0,
        evidence TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(job_id, skill)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS saved_jobs (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        job_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(user_id, job_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS applications (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        job_id TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Applied',
        notes TEXT NOT NULL DEFAULT '',
        history TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(user_id, job_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS recommendations (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        job_id TEXT NOT NULL,
        score REAL NOT NULL,
        explanation TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(user_id, job_id)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS scraping_sources (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        url TEXT NOT NULL UNIQUE,
        permission_url TEXT NOT NULL,
        adapter TEXT NOT NULL DEFAULT 'practice',
        enabled INTEGER NOT NULL DEFAULT 1,
        permitted INTEGER NOT NULL DEFAULT 1,
        interval_seconds INTEGER NOT NULL DEFAULT 3600,
        config TEXT NOT NULL DEFAULT '{}',
        access_denied INTEGER NOT NULL DEFAULT 0,
        last_attempt TEXT,
        last_success TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS scraping_logs (
        id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        status TEXT NOT NULL,
        job_count INTEGER DEFAULT 0,
        inserted_count INTEGER NOT NULL DEFAULT 0,
        updated_count INTEGER NOT NULL DEFAULT 0,
        error TEXT,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS admin_activity_logs (
        id TEXT PRIMARY KEY,
        admin_id TEXT NOT NULL,
        action TEXT NOT NULL,
        details TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS chat_conversations (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        title TEXT NOT NULL DEFAULT 'New Career Chat',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS chat_messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        role TEXT NOT NULL,
        message TEXT NOT NULL,
        metadata TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS skill_gap_analysis (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        job_id TEXT,
        target_role TEXT NOT NULL,
        existing_skills TEXT NOT NULL DEFAULT '[]',
        matching_skills TEXT NOT NULL DEFAULT '[]',
        missing_skills TEXT NOT NULL DEFAULT '[]',
        learning_roadmap TEXT NOT NULL DEFAULT '[]',
        explanation TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    # Backward compatibility column migrations
    for table, column, definition in [
        ('profiles', 'is_active', 'INTEGER NOT NULL DEFAULT 1'),
        ('jobs', 'employment_type', 'TEXT'),
        ('jobs', 'company_logo', 'TEXT'),
        ('jobs', 'preferred_skills', "TEXT DEFAULT '[]'"),
        ('jobs', 'expiry_date', 'TEXT'),
        ('scraping_logs', 'inserted_count', 'INTEGER NOT NULL DEFAULT 0'),
        ('scraping_logs', 'updated_count', 'INTEGER NOT NULL DEFAULT 0'),
    ]:
        cur.execute(f"PRAGMA table_info({table})")
        if column not in {row['name'] for row in cur.fetchall()}:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    for col, col_type in [('created_at', 'TEXT'), ('updated_at', 'TEXT')]:
        for table in ('scraping_logs', 'admin_activity_logs'):
            cur.execute(f"PRAGMA table_info({table})")
            if col not in {row['name'] for row in cur.fetchall()}:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")

    for operation in ("INSERT", "UPDATE"):
        trigger = f"jobs_require_full_time_{operation.lower()}"
        cur.execute(f"""
        CREATE TRIGGER IF NOT EXISTS {trigger}
        BEFORE {operation} ON jobs
        WHEN COALESCE(NEW.is_active, 1) = 1 AND COALESCE(NEW.is_demo, 0) = 0
         AND (
            UPPER(COALESCE(NEW.employment_type, '')) <> 'FULL_TIME'
            OR LOWER(REPLACE(REPLACE(TRIM(COALESCE(NEW.job_type, '')), '_', '-'), ' ', ''))
                NOT IN ('full-time', 'fulltime')
         )
        BEGIN
            SELECT RAISE(ABORT, 'Only explicitly full-time listings may be active');
        END
        """)
    conn.commit()

    # Pre-seed default scraping source
    cur.execute("""
    INSERT OR IGNORE INTO scraping_sources (id, name, url, permission_url, adapter, enabled, permitted, created_at, updated_at)
    VALUES ('fake-jobs', 'Real Python practice jobs', 'https://realpython.github.io/fake-jobs/',
            'https://realpython.com/beautiful-soup-web-scraper-python/', 'practice', 1, 1, datetime('now'), datetime('now'))
    """)
    conn.commit()

    # Pre-seed demo users
    cur.execute("SELECT COUNT(*) as count FROM auth_users")
    if cur.fetchone()['count'] == 0 and settings.DEMO_LOGIN_ENABLED:
        seed_users(conn)

    conn.close()

def hash_pw(password: str) -> str:
    salt = os.urandom(16)
    derived = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PASSWORD_HASH_ITERATIONS)
    salt_text = base64.urlsafe_b64encode(salt).decode('ascii').rstrip('=')
    hash_text = base64.urlsafe_b64encode(derived).decode('ascii').rstrip('=')
    return f'pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${salt_text}${hash_text}'

def verify_pw(password: str, stored_hash: str) -> bool:
    if stored_hash.startswith('pbkdf2_sha256$'):
        try:
            algorithm, iterations, salt_text, expected_text = stored_hash.split('$', 3)
            if algorithm != 'pbkdf2_sha256':
                return False
            iteration_count = int(iterations)
            if not 1 <= iteration_count <= PASSWORD_HASH_ITERATIONS:
                return False
            salt = base64.urlsafe_b64decode(salt_text + '=' * (-len(salt_text) % 4))
            expected = base64.urlsafe_b64decode(expected_text + '=' * (-len(expected_text) % 4))
            actual = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iteration_count)
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError, OverflowError):
            return False

    legacy_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()
    return hmac.compare_digest(stored_hash, legacy_hash)

def password_needs_rehash(stored_hash: str) -> bool:
    try:
        algorithm, iterations, _, _ = stored_hash.split('$', 3)
        return algorithm != 'pbkdf2_sha256' or int(iterations) < PASSWORD_HASH_ITERATIONS
    except ValueError:
        return True

def local_auth_ready() -> bool:
    return len(SECRET_KEY) >= 32

def seed_users(conn):
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    # 1. Admin
    admin_id = str(uuid4())
    cur.execute("INSERT OR IGNORE INTO auth_users VALUES (?, ?, ?, ?, ?)",
                (admin_id, 'admin@pathfinder.io', hash_pw('DemoPassword123!'), 'admin', now))
    cur.execute("""INSERT OR IGNORE INTO profiles
                   (id, full_name, email, role, department, degree, college, graduation_year, technical_skills, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (admin_id, 'System Administrator', 'admin@pathfinder.io', 'admin', 'Computer Science',
                 'M.Tech', 'K S Rangasamy College of Technology (Autonomous)', 2020, json.dumps(['Python', 'SQL', 'FastAPI', 'Docker']), now, now))

    # 2. Student
    student_id = str(uuid4())
    cur.execute("INSERT OR IGNORE INTO auth_users VALUES (?, ?, ?, ?, ?)",
                (student_id, 'alex.student@pathfinder.io', hash_pw('DemoPassword123!'), 'student', now))
    cur.execute("""INSERT OR IGNORE INTO profiles
                   (id, full_name, email, role, department, degree, college, graduation_year, current_location,
                    preferred_location, technical_skills, soft_skills, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (student_id, 'Alex Morgan', 'alex.student@pathfinder.io', 'student', 'Computer Science',
                 'B.Tech', 'K S Rangasamy College of Technology (Autonomous)', 2025, 'KSR Kalvi Nagar, Tiruchengode', 'Remote',
                 json.dumps(['Python', 'JavaScript', 'React', 'SQL', 'Git', 'FastAPI']),
                 json.dumps(['Problem Solving', 'Teamwork', 'Communication']), now, now))
    conn.commit()

def create_jwt_token(user_id: str, email: str, role: str) -> str:
    if not local_auth_ready():
        raise RuntimeError('Set JWT_SECRET to at least 32 characters before using local authentication')
    payload = {
        'sub': user_id,
        'email': email,
        'role': role,
        'exp': int(time.time()) + 86400 * 7
    }
    payload_bytes = json.dumps(payload).encode('utf-8')
    b64_payload = base64.urlsafe_b64encode(payload_bytes).decode('utf-8').rstrip('=')
    sig = hmac.new(SECRET_KEY.encode('utf-8'), b64_payload.encode('utf-8'), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"

def verify_jwt_token(token: str) -> dict | None:
    try:
        if not local_auth_ready():
            return None
        parts = token.split('.', 1)
        if len(parts) != 2:
            return None
        b64_payload, sig = parts
        expected_sig = hmac.new(SECRET_KEY.encode('utf-8'), b64_payload.encode('utf-8'), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = b64_payload + '=' * (-len(b64_payload) % 4)
        payload_bytes = base64.urlsafe_b64decode(padded)
        payload = json.loads(payload_bytes.decode('utf-8'))
        if payload.get('exp', 0) < time.time():
            return None
        return payload
    except Exception:
        return None

class SQLiteRepository:
    def __init__(self, token=None, privileged=False):
        init_db()
        self.conn = get_connection()
        self.privileged = privileged
        self.token = token

    def _parse_filter(self, key: str, val: str):
        # PostgREST format: "eq.something", "neq.something", "is.true", etc.
        if isinstance(val, str) and '.' in val:
            op, arg = val.split('.', 1)
            if op == 'eq':
                if arg.lower() == 'true': return f"{key} = 1", []
                if arg.lower() == 'false': return f"{key} = 0", []
                if arg.lower() == 'null': return f"{key} IS NULL", []
                return f"{key} = ?", [arg]
            if op == 'neq':
                return f"{key} != ?", [arg]
            if op == 'like':
                return f"{key} LIKE ?", [arg]
            if op == 'ilike':
                return f"LOWER({key}) LIKE LOWER(?)", [arg]
        return f"{key} = ?", [val]

    def _format_row(self, row):
        if not row:
            return None
        d = dict(row)
        for k in list(d.keys()):
            if k in JSON_FIELDS and isinstance(d[k], str):
                try:
                    d[k] = json.loads(d[k])
                except Exception:
                    pass
            elif k in ('is_active', 'is_demo', 'reviewed', 'enabled', 'permitted', 'access_denied', 'mandatory'):
                if d[k] is not None:
                    d[k] = bool(d[k])
        return d

    def select(self, table, filters=None, order=None, limit=500, offset=0, select='*'):
        cur = self.conn.cursor()
        where_clauses, params = [], []
        if filters:
            for k, v in filters.items():
                clause, p = self._parse_filter(k, v)
                where_clauses.append(clause)
                params.extend(p)

        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        order_sql = ""
        if order:
            parts = order.split('.')
            col = parts[0]
            direction = parts[1].upper() if len(parts) > 1 else 'ASC'
            order_sql = f" ORDER BY {col} {direction}"

        query = f"SELECT {select} FROM {table}{where_sql}{order_sql} LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        cur.execute(query, params)
        rows = cur.fetchall()
        return [self._format_row(r) for r in rows]

    def all(self, table, filters=None, order='id.asc', select='*'):
        return self.select(table, filters, order, limit=10000, offset=0, select=select)

    def _table_cols(self, table):
        cur = self.conn.cursor()
        cur.execute(f"PRAGMA table_info({table})")
        return {r['name'] for r in cur.fetchall()}

    def write(self, table, rows, conflict=None):
        if not rows:
            return []
        if isinstance(rows, dict):
            rows = [rows]

        cur = self.conn.cursor()
        now = datetime.now(timezone.utc).isoformat()
        results = []
        valid_cols = self._table_cols(table)

        for row_dict in rows:
            data = dict(row_dict)
            if 'id' not in data or not data['id']:
                data['id'] = str(uuid4())
            if 'created_at' in valid_cols and 'created_at' not in data:
                data['created_at'] = now
            if 'updated_at' in valid_cols and 'updated_at' not in data:
                data['updated_at'] = now
            if 'started_at' in valid_cols and 'started_at' not in data:
                data['started_at'] = now

            for k in list(data.keys()):
                if k not in valid_cols:
                    del data[k]
                    continue
                if k in JSON_FIELDS and not isinstance(data[k], str):
                    data[k] = json.dumps(data[k])
                elif isinstance(data[k], bool):
                    data[k] = 1 if data[k] else 0

            cols = list(data.keys())
            placeholders = ', '.join(['?'] * len(cols))
            col_names = ', '.join(cols)

            if conflict:
                conflict_cols = [c.strip() for c in conflict.split(',') if c.strip() in valid_cols]
                update_cols = [c for c in cols if c not in conflict_cols and c != 'id']
                if update_cols:
                    update_stmt = ', '.join([f"{c} = excluded.{c}" for c in update_cols])
                    sql = f"""
                    INSERT INTO {table} ({col_names})
                    VALUES ({placeholders})
                    ON CONFLICT({', '.join(conflict_cols)}) DO UPDATE SET {update_stmt}
                    """
                else:
                    sql = f"""
                    INSERT INTO {table} ({col_names})
                    VALUES ({placeholders})
                    ON CONFLICT({', '.join(conflict_cols)}) DO NOTHING
                    """
            else:
                sql = f"INSERT OR REPLACE INTO {table} ({col_names}) VALUES ({placeholders})"

            cur.execute(sql, list(data.values()))
            results.append(data['id'])

        self.conn.commit()
        if not results:
            return []
        if len(results) == 1:
            return self.select(table, {'id': f"eq.{results[0]}"})
        return [{'id': i} for i in results]

    def update(self, table, values, filters):
        cur = self.conn.cursor()
        data = dict(values)
        valid_cols = self._table_cols(table)
        if 'updated_at' in valid_cols:
            data['updated_at'] = datetime.now(timezone.utc).isoformat()

        for k in list(data.keys()):
            if k not in valid_cols:
                del data[k]
                continue
            if k in JSON_FIELDS and not isinstance(data[k], str):
                data[k] = json.dumps(data[k])
            elif isinstance(data[k], bool):
                data[k] = 1 if data[k] else 0

        set_clause = ', '.join([f"{k} = ?" for k in data.keys()])
        params = list(data.values())

        where_clauses = []
        if filters:
            for k, v in filters.items():
                clause, p = self._parse_filter(k, v)
                where_clauses.append(clause)
                params.extend(p)

        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        cur.execute(f"UPDATE {table} SET {set_clause}{where_sql}", params)
        self.conn.commit()
        return self.select(table, filters)

    def delete(self, table, filters):
        cur = self.conn.cursor()
        where_clauses, params = [], []
        if filters:
            for k, v in filters.items():
                clause, p = self._parse_filter(k, v)
                where_clauses.append(clause)
                params.extend(p)
        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        cur.execute(f"DELETE FROM {table}{where_sql}", params)
        self.conn.commit()

    def count(self, table):
        cur = self.conn.cursor()
        cur.execute(f"SELECT COUNT(*) as count FROM {table}")
        return cur.fetchone()['count']

    def claim_scrape_source(self, source_id: str):
        now = datetime.now(timezone.utc)
        self.conn.execute("BEGIN IMMEDIATE")
        row = self.conn.execute(
            "SELECT * FROM scraping_sources WHERE id = ?",
            (source_id,),
        ).fetchone()
        if not row:
            self.conn.rollback()
            return None

        source = self._format_row(row)
        if not source.get('enabled') or not source.get('permitted') or source.get('access_denied'):
            self.conn.rollback()
            return None

        interval = int(source.get('interval_seconds') or 3600)
        last_attempt = source.get('last_attempt')
        if last_attempt:
            try:
                previous = datetime.fromisoformat(str(last_attempt).replace('Z', '+00:00'))
                if previous.tzinfo is None:
                    previous = previous.replace(tzinfo=timezone.utc)
            except ValueError as exc:
                self.conn.rollback()
                raise ValueError('Source has an invalid last-attempt timestamp') from exc
            if previous + timedelta(seconds=interval) > now:
                self.conn.rollback()
                return None

        source['last_attempt'] = now.isoformat()
        self.conn.execute(
            "UPDATE scraping_sources SET last_attempt = ?, updated_at = ? WHERE id = ?",
            (source['last_attempt'], source['last_attempt'], source_id),
        )
        self.conn.commit()
        return source

    def upload(self, path, data, mime):
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        target = STORAGE_DIR / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def download(self, path):
        target = STORAGE_DIR / path
        if not target.exists():
            raise FileNotFoundError(f"Stored resume not found: {path}")
        return target.read_bytes()

    def remove_file(self, path):
        target = STORAGE_DIR / path
        if target.exists():
            target.unlink()
