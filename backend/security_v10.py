from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


DEFAULT_ADMIN_EMAIL = os.getenv("CIPROO_ADMIN_EMAIL", "aneesch435@gmail.com")
DEFAULT_ADMIN_PASSWORD = os.getenv("CIPROO_ADMIN_PASSWORD", "Anees@321@Admin??")
DEFAULT_DB_URL = os.getenv("POSTGRES_URL", "postgresql://postgres:securepass@localhost:5432/ciproodb")
DEFAULT_REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
DEFAULT_JWT_SECRET = os.getenv("CIPROO_JWT_SECRET", "ciproo-enterprise-super-secure-key-2026-v10")


def _shared_data_root() -> Path:
    override = os.getenv("CIPROO_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "ciproo_data")
    else:
        candidates.append(Path(__file__).resolve().parent)
    candidates.append(Path.home() / ".ciproo")
    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return candidate
        except Exception:
            continue
    return candidates[0]


def _default_sqlite_path() -> str:
    data_dir = _shared_data_root() / "data"
    preferred = data_dir / "ciproo_auth_shared.db"
    legacy_candidates = [
        data_dir / "ciproo_auth_v10.db",
        Path(__file__).resolve().parent / "ciproo_auth_v10.db",
    ]
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        if not preferred.exists():
            for legacy in legacy_candidates:
                if legacy.exists():
                    shutil.copyfile(str(legacy), str(preferred))
                    break
        if preferred.exists():
            os.chmod(str(preferred), 0o666)
    except Exception:
        pass
    return str(preferred)


DEFAULT_SQLITE_PATH = os.getenv("CIPROO_SQLITE_PATH", _default_sqlite_path())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(slots=True)
class BackendStatus:
    db_connected: bool
    db_message: str
    redis_connected: bool
    redis_message: str


class SecurityServiceV10:
    """JWT + RBAC + PostgreSQL user/run store with optional Redis rate limiting."""

    def __init__(
        self,
        db_url: str,
        redis_url: str,
        jwt_secret: str,
        *,
        admin_email: str,
        admin_password: str,
    ) -> None:
        self.db_url = (db_url or "").strip()
        self.redis_url = (redis_url or "").strip()
        self.jwt_secret = (jwt_secret or "").strip()
        self.admin_email = (admin_email or "").strip().lower()
        self.admin_password = admin_password or ""

        self.db_connected = False
        self.db_message = "DB not configured"
        self.db_backend = "none"
        self.db_active_url = ""
        self.redis_connected = False
        self.redis_message = "Redis not configured"

        self.engine = None
        self.SessionLocal = None

        self.Base = None
        self.User = None
        self.TestRun = None

        self.redis_client = None
        self.sqlite_conn = None

        self._init_db()
        self._init_redis()
        self._bootstrap_admin()

    def _init_db(self) -> None:
        try:
            from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
            from sqlalchemy.orm import declarative_base, relationship, sessionmaker

            Base = declarative_base()

            class User(Base):  # type: ignore[misc]
                __tablename__ = "users_v10"
                id = Column(Integer, primary_key=True, autoincrement=True)
                email = Column(String(255), unique=True, nullable=False, index=True)
                password_hash = Column(Text, nullable=False)
                role = Column(String(20), nullable=False, default="user", index=True)
                is_approved = Column(Boolean, nullable=False, default=False, index=True)
                access_expires = Column(DateTime(timezone=True), nullable=True)
                created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
                last_login = Column(DateTime(timezone=True), nullable=True)
                runs = relationship("TestRun", back_populates="user")

            class TestRun(Base):  # type: ignore[misc]
                __tablename__ = "test_runs_v10"
                id = Column(Integer, primary_key=True, autoincrement=True)
                user_id = Column(Integer, ForeignKey("users_v10.id"), nullable=False, index=True)
                framework = Column(String(50), nullable=False, default="selenium", index=True)
                status = Column(String(20), nullable=False, default="queued", index=True)
                total = Column(Integer, nullable=False, default=0)
                passed = Column(Integer, nullable=False, default=0)
                failed = Column(Integer, nullable=False, default=0)
                skipped = Column(Integer, nullable=False, default=0)
                duration_seconds = Column(Float, nullable=False, default=0.0)
                target_url = Column(Text, nullable=False, default="")
                test_cases = Column(JSON, nullable=False, default=list)
                results = Column(JSON, nullable=False, default=dict)
                created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
                user = relationship("User", back_populates="runs")

            self.Base = Base
            self.User = User
            self.TestRun = TestRun
        except Exception as exc:
            self._init_sqlite_native(f"SQLAlchemy unavailable ({exc})")
            return

        sqlite_path = Path(DEFAULT_SQLITE_PATH).expanduser().resolve()
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        sqlite_url = f"sqlite:///{sqlite_path.as_posix()}"

        candidates: list[tuple[str, str]] = []
        if self.db_url:
            candidates.append(("postgresql", self.db_url))
        candidates.append(("sqlite", sqlite_url))

        errors: list[str] = []
        for backend, db_url in candidates:
            try:
                connect_args = {"check_same_thread": False} if backend == "sqlite" else {}
                if backend == "sqlite":
                    engine = create_engine(db_url, future=True, connect_args=connect_args)
                else:
                    engine = create_engine(db_url, pool_pre_ping=True, pool_recycle=1800, future=True)

                self.Base.metadata.create_all(engine)
                SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
                with engine.connect() as conn:
                    conn.exec_driver_sql("SELECT 1")

                self.engine = engine
                self.SessionLocal = SessionLocal
                self.db_connected = True
                self.db_backend = backend
                self.db_active_url = db_url
                if backend == "sqlite":
                    self.db_message = f"Connected (SQLite fallback at {sqlite_path})"
                else:
                    self.db_message = "Connected (PostgreSQL)"
                return
            except Exception as exc:
                errors.append(f"{backend}: {exc}")

        # Final fallback when SQLAlchemy is present but DB URLs are not reachable.
        self._init_sqlite_native("SQLAlchemy DB connect failed")
        if not self.db_connected:
            self.db_connected = False
            self.db_backend = "none"
            self.db_active_url = ""
            self.db_message = " | ".join(errors) if errors else "Database unavailable"

    def _init_sqlite_native(self, reason: str = "") -> None:
        try:
            import sqlite3

            sqlite_path = Path(DEFAULT_SQLITE_PATH).expanduser().resolve()
            sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(sqlite_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users_v10 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user',
                    is_approved INTEGER NOT NULL DEFAULT 0,
                    access_expires TEXT NULL,
                    created_at TEXT NOT NULL,
                    last_login TEXT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS test_runs_v10 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    framework TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total INTEGER NOT NULL DEFAULT 0,
                    passed INTEGER NOT NULL DEFAULT 0,
                    failed INTEGER NOT NULL DEFAULT 0,
                    skipped INTEGER NOT NULL DEFAULT 0,
                    duration_seconds REAL NOT NULL DEFAULT 0.0,
                    target_url TEXT NOT NULL DEFAULT '',
                    test_cases TEXT NOT NULL DEFAULT '[]',
                    results TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

            self.sqlite_conn = conn
            self.db_connected = True
            self.db_backend = "sqlite-native"
            self.db_active_url = str(sqlite_path)
            prefix = f"{reason}. " if reason else ""
            self.db_message = f"{prefix}Connected (SQLite fallback at {sqlite_path})"
        except Exception as exc:
            self.db_connected = False
            self.db_backend = "none"
            self.db_active_url = ""
            prefix = f"{reason}. " if reason else ""
            self.db_message = f"{prefix}SQLite fallback failed: {exc}"

    def _is_native_sqlite(self) -> bool:
        return self.db_backend == "sqlite-native" and self.sqlite_conn is not None

    def _sqlite_exec(
        self,
        query: str,
        params: tuple[Any, ...] = (),
        *,
        fetchone: bool = False,
        fetchall: bool = False,
        commit: bool = False,
    ) -> Any:
        if not self.sqlite_conn:
            raise RuntimeError("SQLite connection unavailable")
        cur = self.sqlite_conn.cursor()
        cur.execute(query, params)
        data = None
        if fetchone:
            data = cur.fetchone()
        elif fetchall:
            data = cur.fetchall()
        if commit:
            self.sqlite_conn.commit()
        cur.close()
        return data

    def _init_redis(self) -> None:
        if not self.redis_url:
            self.redis_message = "REDIS_URL missing"
            return
        try:
            import redis

            client = redis.from_url(self.redis_url, decode_responses=True)
            client.ping()
            self.redis_client = client
            self.redis_connected = True
            self.redis_message = "Connected"
        except Exception as exc:
            self.redis_connected = False
            self.redis_message = str(exc)

    def _hash_password(self, plain: str) -> str:
        try:
            import bcrypt

            return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        except Exception:
            # Fallback only if bcrypt is unavailable.
            import hashlib

            return "sha256$" + hashlib.sha256(plain.encode("utf-8")).hexdigest()

    def _verify_password(self, plain: str, hashed: str) -> bool:
        try:
            import bcrypt

            if hashed.startswith("sha256$"):
                import hashlib

                return hashed == "sha256$" + hashlib.sha256(plain.encode("utf-8")).hexdigest()
            return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
        except Exception:
            if hashed.startswith("sha256$"):
                import hashlib

                return hashed == "sha256$" + hashlib.sha256(plain.encode("utf-8")).hexdigest()
            return False

    def _is_access_expired(self, access_expires: Any) -> bool:
        if not access_expires:
            return False
        try:
            if isinstance(access_expires, str):
                access_expires = datetime.fromisoformat(access_expires.replace("Z", "+00:00"))
            if access_expires.tzinfo is None:
                access_expires = access_expires.replace(tzinfo=timezone.utc)
            return access_expires <= _utcnow()
        except Exception:
            return False

    def _bootstrap_admin(self) -> None:
        if not self.admin_email or not self.admin_password:
            return
        if self._is_native_sqlite():
            try:
                existing = self._sqlite_exec(
                    "SELECT id, role, is_approved, password_hash FROM users_v10 WHERE email = ?",
                    (self.admin_email,),
                    fetchone=True,
                )
                now_iso = _utcnow().isoformat()
                if existing:
                    role = str(existing["role"] or "user")
                    approved = int(existing["is_approved"] or 0)
                    pwd_hash = str(existing["password_hash"] or "")
                    if role != "admin" or approved != 1 or not pwd_hash:
                        self._sqlite_exec(
                            """
                            UPDATE users_v10
                            SET role = ?, is_approved = ?, password_hash = ?
                            WHERE email = ?
                            """,
                            ("admin", 1, self._hash_password(self.admin_password), self.admin_email),
                            commit=True,
                        )
                    return
                self._sqlite_exec(
                    """
                    INSERT INTO users_v10
                    (email, password_hash, role, is_approved, access_expires, created_at, last_login)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        self.admin_email,
                        self._hash_password(self.admin_password),
                        "admin",
                        1,
                        None,
                        now_iso,
                        None,
                    ),
                    commit=True,
                )
            except Exception:
                return
            return
        if not self.db_connected or not self.SessionLocal or not self.User:
            return
        try:
            with self.SessionLocal() as session:
                existing = session.query(self.User).filter(self.User.email == self.admin_email).first()
                if existing:
                    if existing.role != "admin":
                        existing.role = "admin"
                    if not existing.is_approved:
                        existing.is_approved = True
                    if not existing.password_hash:
                        existing.password_hash = self._hash_password(self.admin_password)
                    session.commit()
                    return

                admin = self.User(
                    email=self.admin_email,
                    password_hash=self._hash_password(self.admin_password),
                    role="admin",
                    is_approved=True,
                    access_expires=None,
                    created_at=_utcnow(),
                )
                session.add(admin)
                session.commit()
        except Exception:
            return

    def backend_status(self) -> BackendStatus:
        return BackendStatus(
            db_connected=self.db_connected,
            db_message=self.db_message,
            redis_connected=self.redis_connected,
            redis_message=self.redis_message,
        )

    def issue_token(self, user_id: int, role: str, days: int = 30) -> tuple[bool, str]:
        if not self.jwt_secret:
            return False, "JWT secret missing"
        try:
            import jwt

            payload = {
                "user_id": int(user_id),
                "role": str(role),
                "exp": datetime.utcnow() + timedelta(days=max(1, int(days))),
                "iat": datetime.utcnow(),
            }
            token = jwt.encode(payload, self.jwt_secret, algorithm="HS256")
            return True, token
        except Exception as exc:
            # Fallback when PyJWT is unavailable in runtime (for example frozen builds).
            try:
                import base64
                import hashlib
                import hmac

                issued_at = int(datetime.utcnow().timestamp())
                expires_at = int((datetime.utcnow() + timedelta(days=max(1, int(days)))).timestamp())
                header = {"alg": "HS256", "typ": "JWT"}
                payload = {
                    "user_id": int(user_id),
                    "role": str(role),
                    "exp": expires_at,
                    "iat": issued_at,
                }

                def _b64(data: bytes) -> str:
                    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")

                header_b64 = _b64(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
                payload_b64 = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
                signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
                signature = hmac.new(self.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
                signature_b64 = _b64(signature)
                return True, f"{header_b64}.{payload_b64}.{signature_b64}"
            except Exception:
                return False, str(exc)

    def decode_token(self, token: str) -> tuple[bool, dict[str, Any] | None, str]:
        if not self.jwt_secret:
            return False, None, "JWT secret missing"
        try:
            import jwt

            payload = jwt.decode(token, self.jwt_secret, algorithms=["HS256"])
            return True, payload, "ok"
        except Exception as exc:
            # Fallback parser when PyJWT is unavailable.
            try:
                import base64
                import hashlib
                import hmac

                parts = str(token or "").split(".")
                if len(parts) != 3:
                    return False, None, str(exc)

                header_b64, payload_b64, signature_b64 = parts

                def _b64d(value: str) -> bytes:
                    padded = value + "=" * (-len(value) % 4)
                    return base64.urlsafe_b64decode(padded.encode("ascii"))

                signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
                expected_sig = hmac.new(self.jwt_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
                actual_sig = _b64d(signature_b64)
                if not hmac.compare_digest(expected_sig, actual_sig):
                    return False, None, "Invalid token signature"

                payload_raw = _b64d(payload_b64).decode("utf-8")
                payload = json.loads(payload_raw)
                exp = int(payload.get("exp", 0) or 0)
                if exp and exp <= int(datetime.utcnow().timestamp()):
                    return False, None, "Signature has expired"
                return True, payload, "ok"
            except Exception:
                return False, None, str(exc)

    def check_rate_limit(self, key: str, *, max_per_minute: int = 30) -> tuple[bool, str]:
        """Returns (allowed, message). Works only when Redis is connected."""
        if not self.redis_connected or not self.redis_client:
            return True, "redis-disabled"
        try:
            minute_key = f"ciproo:v10:rate:{key}:{datetime.utcnow().strftime('%Y%m%d%H%M')}"
            current = self.redis_client.incr(minute_key)
            if int(current) == 1:
                self.redis_client.expire(minute_key, 70)
            if int(current) > int(max_per_minute):
                return False, "rate-limit-exceeded"
            return True, "ok"
        except Exception:
            return True, "redis-error-bypass"

    def signup_request(self, email: str, password: str) -> tuple[bool, str]:
        clean_email = (email or "").strip().lower()
        if not clean_email or "@" not in clean_email:
            return False, "Invalid email"
        if len(password or "") < 8:
            return False, "Password must be at least 8 characters"
        if self._is_native_sqlite():
            try:
                existing = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE email = ?",
                    (clean_email,),
                    fetchone=True,
                )
                if existing:
                    return False, "Email already registered"
                self._sqlite_exec(
                    """
                    INSERT INTO users_v10
                    (email, password_hash, role, is_approved, access_expires, created_at, last_login)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean_email,
                        self._hash_password(password),
                        "user",
                        0,
                        None,
                        _utcnow().isoformat(),
                        None,
                    ),
                    commit=True,
                )
                return True, "Signup request submitted. Waiting for admin approval."
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"

        try:
            with self.SessionLocal() as session:
                existing = session.query(self.User).filter(self.User.email == clean_email).first()
                if existing:
                    return False, "Email already registered"

                user = self.User(
                    email=clean_email,
                    password_hash=self._hash_password(password),
                    role="user",
                    is_approved=False,
                    access_expires=None,
                    created_at=_utcnow(),
                )
                session.add(user)
                session.commit()
                return True, "Signup request submitted. Waiting for admin approval."
        except Exception as exc:
            return False, str(exc)

    def authenticate(self, email: str, password: str) -> tuple[bool, dict[str, Any] | None, str]:
        clean_email = (email or "").strip().lower()
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    """
                    SELECT id, email, role, is_approved, access_expires, password_hash
                    FROM users_v10
                    WHERE email = ?
                    """,
                    (clean_email,),
                    fetchone=True,
                )
                if not user:
                    return False, None, "Invalid credentials"
                if str(user["role"] or "user") == "blocked":
                    return False, None, "User is blocked by admin"
                if not self._verify_password(password or "", str(user["password_hash"] or "")):
                    return False, None, "Invalid credentials"
                if int(user["is_approved"] or 0) != 1:
                    return False, None, "User not approved yet"
                if self._is_access_expired(user["access_expires"]):
                    return False, None, "Access expired"

                self._sqlite_exec(
                    "UPDATE users_v10 SET last_login = ? WHERE id = ?",
                    (_utcnow().isoformat(), int(user["id"])),
                    commit=True,
                )
                return True, {
                    "id": int(user["id"]),
                    "email": str(user["email"]),
                    "role": str(user["role"] or "user"),
                    "is_approved": True,
                    "access_expires": str(user["access_expires"] or "Unlimited"),
                }, "ok"
            except Exception as exc:
                return False, None, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, None, "Database unavailable"

        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.email == clean_email).first()
                if not user:
                    return False, None, "Invalid credentials"
                if str(user.role or "user") == "blocked":
                    return False, None, "User is blocked by admin"
                if not self._verify_password(password or "", user.password_hash or ""):
                    return False, None, "Invalid credentials"
                if not user.is_approved:
                    return False, None, "User not approved yet"
                if self._is_access_expired(user.access_expires):
                    return False, None, "Access expired"

                user.last_login = _utcnow()
                session.commit()

                return True, {
                    "id": user.id,
                    "email": user.email,
                    "role": user.role,
                    "is_approved": user.is_approved,
                    "access_expires": user.access_expires.isoformat() if user.access_expires else "Unlimited",
                }, "ok"
        except Exception as exc:
            return False, None, str(exc)

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    """
                    SELECT id, email, role, is_approved, access_expires, created_at, last_login
                    FROM users_v10
                    WHERE id = ?
                    """,
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return None
                return {
                    "id": int(user["id"]),
                    "email": str(user["email"]),
                    "role": str(user["role"] or "user"),
                    "is_approved": int(user["is_approved"] or 0) == 1,
                    "access_expires": str(user["access_expires"] or "Unlimited"),
                    "created_at": str(user["created_at"] or ""),
                    "last_login": str(user["last_login"] or ""),
                }
            except Exception:
                return None
        if not self.db_connected or not self.SessionLocal or not self.User:
            return None
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return None
                return {
                    "id": user.id,
                    "email": user.email,
                    "role": user.role,
                    "is_approved": user.is_approved,
                    "access_expires": user.access_expires.isoformat() if user.access_expires else "Unlimited",
                    "created_at": user.created_at.isoformat() if user.created_at else "",
                    "last_login": user.last_login.isoformat() if user.last_login else "",
                }
        except Exception:
            return None

    def list_users(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self._is_native_sqlite():
            try:
                users = self._sqlite_exec(
                    """
                    SELECT id, email, role, is_approved, access_expires, created_at, last_login
                    FROM users_v10
                    ORDER BY datetime(created_at) DESC
                    """,
                    fetchall=True,
                )
                for u in users or []:
                    out.append(
                        {
                            "id": int(u["id"]),
                            "email": str(u["email"]),
                            "role": str(u["role"] or "user"),
                            "is_approved": int(u["is_approved"] or 0) == 1,
                            "access_expires": str(u["access_expires"] or "Unlimited"),
                            "created_at": str(u["created_at"] or ""),
                            "last_login": str(u["last_login"] or ""),
                        }
                    )
            except Exception:
                return []
            return out
        if not self.db_connected or not self.SessionLocal or not self.User:
            return []
        try:
            with self.SessionLocal() as session:
                users = session.query(self.User).order_by(self.User.created_at.desc()).all()
                for u in users:
                    out.append(
                        {
                            "id": u.id,
                            "email": u.email,
                            "role": u.role,
                            "is_approved": u.is_approved,
                            "access_expires": u.access_expires.isoformat() if u.access_expires else "Unlimited",
                            "created_at": u.created_at.isoformat() if u.created_at else "",
                            "last_login": u.last_login.isoformat() if u.last_login else "",
                        }
                    )
        except Exception:
            return []
        return out

    def list_pending_requests(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self._is_native_sqlite():
            try:
                users = self._sqlite_exec(
                    """
                    SELECT id, email, role, created_at, access_expires
                    FROM users_v10
                    WHERE is_approved = 0 AND role <> 'blocked'
                    ORDER BY datetime(created_at) ASC
                    """,
                    fetchall=True,
                )
                for u in users or []:
                    out.append(
                        {
                            "id": int(u["id"]),
                            "email": str(u["email"]),
                            "role": str(u["role"] or "user"),
                            "created_at": str(u["created_at"] or ""),
                            "access_expires": str(u["access_expires"] or "Not Set"),
                        }
                    )
            except Exception:
                return []
            return out
        if not self.db_connected or not self.SessionLocal or not self.User:
            return []
        try:
            with self.SessionLocal() as session:
                users = (
                    session.query(self.User)
                    .filter(self.User.is_approved.is_(False), self.User.role != "blocked")
                    .order_by(self.User.created_at.asc())
                    .all()
                )
                for u in users:
                    out.append(
                        {
                            "id": u.id,
                            "email": u.email,
                            "role": u.role,
                            "created_at": u.created_at.isoformat() if u.created_at else "",
                            "access_expires": u.access_expires.isoformat() if u.access_expires else "Not Set",
                        }
                    )
        except Exception:
            return []
        return out

    def approve_user(self, user_id: int, *, days: int = 30, role: str = "user") -> tuple[bool, str]:
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                assigned_role = role if role in ("admin", "user") else "user"
                access_expires = (_utcnow() + timedelta(days=max(1, int(days)))).isoformat()
                self._sqlite_exec(
                    """
                    UPDATE users_v10
                    SET is_approved = 1, role = ?, access_expires = ?
                    WHERE id = ?
                    """,
                    (assigned_role, access_expires, int(user_id)),
                    commit=True,
                )
                return True, "User approved"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                user.is_approved = True
                user.role = role if role in ("admin", "user") else "user"
                user.access_expires = _utcnow() + timedelta(days=max(1, int(days)))
                session.commit()
                return True, "User approved"
        except Exception as exc:
            return False, str(exc)

    def revoke_user(self, user_id: int) -> tuple[bool, str]:
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                self._sqlite_exec(
                    """
                    UPDATE users_v10
                    SET is_approved = 0, access_expires = ?
                    WHERE id = ?
                    """,
                    ((_utcnow() - timedelta(seconds=1)).isoformat(), int(user_id)),
                    commit=True,
                )
                return True, "User access revoked"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                user.is_approved = False
                user.access_expires = _utcnow() - timedelta(seconds=1)
                session.commit()
                return True, "User access revoked"
        except Exception as exc:
            return False, str(exc)

    def block_user(self, user_id: int) -> tuple[bool, str]:
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                self._sqlite_exec(
                    """
                    UPDATE users_v10
                    SET role = 'blocked', is_approved = 0, access_expires = ?
                    WHERE id = ?
                    """,
                    ((_utcnow() - timedelta(seconds=1)).isoformat(), int(user_id)),
                    commit=True,
                )
                return True, "User blocked"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                user.role = "blocked"
                user.is_approved = False
                user.access_expires = _utcnow() - timedelta(seconds=1)
                session.commit()
                return True, "User blocked"
        except Exception as exc:
            return False, str(exc)

    def unblock_user(self, user_id: int, *, role: str = "user") -> tuple[bool, str]:
        safe_role = role if role in ("user", "admin") else "user"
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                self._sqlite_exec(
                    """
                    UPDATE users_v10
                    SET role = ?, is_approved = 1
                    WHERE id = ?
                    """,
                    (safe_role, int(user_id)),
                    commit=True,
                )
                return True, "User unblocked"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                user.role = safe_role
                user.is_approved = True
                session.commit()
                return True, "User unblocked"
        except Exception as exc:
            return False, str(exc)

    def set_user_access(self, user_id: int, *, hours: int) -> tuple[bool, str]:
        hrs = max(1, int(hours))
        expiry = _utcnow() + timedelta(hours=hrs)
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                self._sqlite_exec(
                    "UPDATE users_v10 SET access_expires = ? WHERE id = ?",
                    (expiry.isoformat(), int(user_id)),
                    commit=True,
                )
                return True, "Access updated"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                user.access_expires = expiry
                session.commit()
                return True, "Access updated"
        except Exception as exc:
            return False, str(exc)

    def set_user_access_until(self, user_id: int, *, expires_at: str) -> tuple[bool, str]:
        try:
            parsed = datetime.fromisoformat(str(expires_at).strip().replace("Z", "+00:00"))
        except Exception:
            return False, "Invalid datetime format"
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        if parsed <= _utcnow():
            return False, "Expiry must be in the future"

        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                self._sqlite_exec(
                    "UPDATE users_v10 SET access_expires = ? WHERE id = ?",
                    (parsed.isoformat(), int(user_id)),
                    commit=True,
                )
                return True, "Custom access expiry updated"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                user.access_expires = parsed
                session.commit()
                return True, "Custom access expiry updated"
        except Exception as exc:
            return False, str(exc)

    def update_user_role(self, user_id: int, *, role: str) -> tuple[bool, str]:
        safe_role = role if role in ("user", "admin", "blocked") else "user"
        if safe_role == "blocked":
            return self.block_user(user_id)

        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                self._sqlite_exec(
                    "UPDATE users_v10 SET role = ? WHERE id = ?",
                    (safe_role, int(user_id)),
                    commit=True,
                )
                return True, "Role updated"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                user.role = safe_role
                session.commit()
                return True, "Role updated"
        except Exception as exc:
            return False, str(exc)

    def delete_user(self, user_id: int) -> tuple[bool, str]:
        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id, email FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                if str(user["email"] or "").lower() == self.admin_email:
                    return False, "Default bootstrap admin cannot be deleted"
                self._sqlite_exec("DELETE FROM test_runs_v10 WHERE user_id = ?", (int(user_id),), commit=True)
                self._sqlite_exec("DELETE FROM users_v10 WHERE id = ?", (int(user_id),), commit=True)
                return True, "User deleted"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User or not self.TestRun:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                if str(user.email or "").lower() == self.admin_email:
                    return False, "Default bootstrap admin cannot be deleted"
                session.query(self.TestRun).filter(self.TestRun.user_id == int(user_id)).delete()
                session.delete(user)
                session.commit()
                return True, "User deleted"
        except Exception as exc:
            return False, str(exc)

    def change_password(
        self,
        *,
        user_id: int,
        current_password: str,
        new_password: str,
        admin_override: bool = False,
    ) -> tuple[bool, str]:
        if len(new_password or "") < 8:
            return False, "New password must be at least 8 characters"
        new_hash = self._hash_password(new_password)

        if self._is_native_sqlite():
            try:
                user = self._sqlite_exec(
                    "SELECT id, password_hash FROM users_v10 WHERE id = ?",
                    (int(user_id),),
                    fetchone=True,
                )
                if not user:
                    return False, "User not found"
                if not admin_override and not self._verify_password(current_password or "", str(user["password_hash"] or "")):
                    return False, "Current password is invalid"
                self._sqlite_exec(
                    "UPDATE users_v10 SET password_hash = ? WHERE id = ?",
                    (new_hash, int(user_id)),
                    commit=True,
                )
                return True, "Password updated"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                user = session.query(self.User).filter(self.User.id == int(user_id)).first()
                if not user:
                    return False, "User not found"
                if not admin_override and not self._verify_password(current_password or "", user.password_hash or ""):
                    return False, "Current password is invalid"
                user.password_hash = new_hash
                session.commit()
                return True, "Password updated"
        except Exception as exc:
            return False, str(exc)

    def create_user(
        self,
        *,
        email: str,
        password: str,
        role: str = "user",
        approve: bool = True,
        hours: int = 24 * 30,
    ) -> tuple[bool, str]:
        clean_email = (email or "").strip().lower()
        if not clean_email or "@" not in clean_email:
            return False, "Invalid email"
        if len(password or "") < 8:
            return False, "Password must be at least 8 characters"
        safe_role = role if role in ("user", "admin") else "user"
        expiry = _utcnow() + timedelta(hours=max(1, int(hours)))
        pwd_hash = self._hash_password(password)

        if self._is_native_sqlite():
            try:
                existing = self._sqlite_exec(
                    "SELECT id FROM users_v10 WHERE email = ?",
                    (clean_email,),
                    fetchone=True,
                )
                if existing:
                    return False, "Email already registered"
                self._sqlite_exec(
                    """
                    INSERT INTO users_v10
                    (email, password_hash, role, is_approved, access_expires, created_at, last_login)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean_email,
                        pwd_hash,
                        safe_role,
                        1 if approve else 0,
                        expiry.isoformat() if approve else None,
                        _utcnow().isoformat(),
                        None,
                    ),
                    commit=True,
                )
                return True, "User created"
            except Exception as exc:
                return False, str(exc)

        if not self.db_connected or not self.SessionLocal or not self.User:
            return False, "Database unavailable"
        try:
            with self.SessionLocal() as session:
                existing = session.query(self.User).filter(self.User.email == clean_email).first()
                if existing:
                    return False, "Email already registered"
                user = self.User(
                    email=clean_email,
                    password_hash=pwd_hash,
                    role=safe_role,
                    is_approved=bool(approve),
                    access_expires=expiry if approve else None,
                    created_at=_utcnow(),
                )
                session.add(user)
                session.commit()
                return True, "User created"
        except Exception as exc:
            return False, str(exc)

    def save_test_run(
        self,
        *,
        user_id: int,
        framework: str,
        status: str,
        target_url: str,
        test_cases: list[dict[str, Any]],
        result: dict[str, Any],
    ) -> tuple[bool, str]:
        duration_seconds = 0.0
        duration = str(result.get("duration", ""))
        try:
            if "m" in duration and "s" in duration:
                mins = float(duration.split("m")[0].strip())
                secs = float(duration.split("m")[1].replace("s", "").strip())
                duration_seconds = mins * 60 + secs
            elif duration:
                duration_seconds = float(duration)
        except Exception:
            duration_seconds = 0.0
        if self._is_native_sqlite():
            try:
                self._sqlite_exec(
                    """
                    INSERT INTO test_runs_v10
                    (
                        user_id, framework, status, total, passed, failed, skipped,
                        duration_seconds, target_url, test_cases, results, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(user_id),
                        str(framework),
                        str(status),
                        int(result.get("total", len(test_cases))),
                        int(result.get("passed", 0)),
                        int(result.get("failed", 0)),
                        int(result.get("skipped", 0)),
                        float(duration_seconds),
                        str(target_url),
                        json.dumps(test_cases),
                        json.dumps(result),
                        _utcnow().isoformat(),
                    ),
                    commit=True,
                )
                return True, "Saved"
            except Exception as exc:
                return False, str(exc)
        if not self.db_connected or not self.SessionLocal or not self.TestRun:
            return False, "Database unavailable"

        try:
            with self.SessionLocal() as session:
                run = self.TestRun(
                    user_id=int(user_id),
                    framework=str(framework),
                    status=str(status),
                    total=int(result.get("total", len(test_cases))),
                    passed=int(result.get("passed", 0)),
                    failed=int(result.get("failed", 0)),
                    skipped=int(result.get("skipped", 0)),
                    duration_seconds=float(duration_seconds),
                    target_url=str(target_url),
                    test_cases=test_cases,
                    results=result,
                    created_at=_utcnow(),
                )
                session.add(run)
                session.commit()
                return True, "Saved"
        except Exception as exc:
            return False, str(exc)

    def list_test_runs(self, *, user_id: int | None = None, limit: int = 100) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self._is_native_sqlite():
            try:
                if user_id is None:
                    rows = self._sqlite_exec(
                        """
                        SELECT id, user_id, framework, status, total, passed, failed, skipped,
                               duration_seconds, target_url, created_at
                        FROM test_runs_v10
                        ORDER BY datetime(created_at) DESC
                        LIMIT ?
                        """,
                        (int(limit),),
                        fetchall=True,
                    )
                else:
                    rows = self._sqlite_exec(
                        """
                        SELECT id, user_id, framework, status, total, passed, failed, skipped,
                               duration_seconds, target_url, created_at
                        FROM test_runs_v10
                        WHERE user_id = ?
                        ORDER BY datetime(created_at) DESC
                        LIMIT ?
                        """,
                        (int(user_id), int(limit)),
                        fetchall=True,
                    )
                for r in rows or []:
                    out.append(
                        {
                            "id": int(r["id"]),
                            "user_id": int(r["user_id"]),
                            "framework": str(r["framework"] or ""),
                            "status": str(r["status"] or ""),
                            "total": int(r["total"] or 0),
                            "passed": int(r["passed"] or 0),
                            "failed": int(r["failed"] or 0),
                            "skipped": int(r["skipped"] or 0),
                            "duration_seconds": float(r["duration_seconds"] or 0.0),
                            "target_url": str(r["target_url"] or ""),
                            "created_at": str(r["created_at"] or ""),
                        }
                    )
            except Exception:
                return []
            return out
        if not self.db_connected or not self.SessionLocal or not self.TestRun:
            return []
        try:
            with self.SessionLocal() as session:
                query = session.query(self.TestRun)
                if user_id is not None:
                    query = query.filter(self.TestRun.user_id == int(user_id))
                rows = query.order_by(self.TestRun.created_at.desc()).limit(int(limit)).all()
                for r in rows:
                    out.append(
                        {
                            "id": r.id,
                            "user_id": r.user_id,
                            "framework": r.framework,
                            "status": r.status,
                            "total": r.total,
                            "passed": r.passed,
                            "failed": r.failed,
                            "skipped": r.skipped,
                            "duration_seconds": r.duration_seconds,
                            "target_url": r.target_url,
                            "created_at": r.created_at.isoformat() if r.created_at else "",
                        }
                    )
        except Exception:
            return []
        return out


__all__ = [
    "SecurityServiceV10",
    "BackendStatus",
    "DEFAULT_ADMIN_EMAIL",
    "DEFAULT_ADMIN_PASSWORD",
    "DEFAULT_DB_URL",
    "DEFAULT_REDIS_URL",
    "DEFAULT_JWT_SECRET",
]
