from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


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


def _default_ops_db_path() -> str:
    data_dir = _shared_data_root() / "data"
    preferred = data_dir / "ciproo_ops_shared.db"
    legacy_candidates = [
        data_dir / "ciproo_ops_v10.db",
        Path(__file__).resolve().parent / "ciproo_ops_v10.db",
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


DEFAULT_OPS_DB_PATH = os.getenv("CIPROO_OPS_DB_PATH", _default_ops_db_path())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PlatformStore:
    """Operational storage for logs, schedules, and bug reports."""

    def __init__(self, db_path: str | None = None) -> None:
        path = Path(db_path or DEFAULT_OPS_DB_PATH).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db_path = path
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS audit_logs_v10 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    actor_user_id INTEGER NULL,
                    actor_email TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    message TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs_v10(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_audit_logs_event ON audit_logs_v10(event_type);
                CREATE INDEX IF NOT EXISTS idx_audit_logs_severity ON audit_logs_v10(severity);

                CREATE TABLE IF NOT EXISTS schedules_v10 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    engine TEXT NOT NULL,
                    browser TEXT NOT NULL,
                    target_url TEXT NOT NULL,
                    test_cases_json TEXT NOT NULL DEFAULT '[]',
                    frequency TEXT NOT NULL,
                    run_time TEXT NOT NULL DEFAULT '09:00',
                    weekdays TEXT NOT NULL DEFAULT '',
                    cron_expr TEXT NOT NULL DEFAULT '',
                    email_to TEXT NOT NULL DEFAULT '',
                    timezone TEXT NOT NULL DEFAULT 'UTC',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    next_run_at TEXT NULL,
                    last_run_at TEXT NULL,
                    last_status TEXT NULL,
                    last_message TEXT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_schedules_user ON schedules_v10(user_id);
                CREATE INDEX IF NOT EXISTS idx_schedules_next ON schedules_v10(next_run_at);
                CREATE INDEX IF NOT EXISTS idx_schedules_active ON schedules_v10(is_active);

                CREATE TABLE IF NOT EXISTS bug_reports_v10 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    user_id INTEGER NULL,
                    run_id INTEGER NULL,
                    test_case_name TEXT NOT NULL,
                    failure_step TEXT NOT NULL,
                    expected_result TEXT NOT NULL,
                    actual_result TEXT NOT NULL,
                    screenshot_path TEXT NOT NULL DEFAULT '',
                    environment_json TEXT NOT NULL DEFAULT '{}',
                    status TEXT NOT NULL DEFAULT 'open'
                );
                CREATE INDEX IF NOT EXISTS idx_bug_reports_created ON bug_reports_v10(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_bug_reports_user ON bug_reports_v10(user_id);
                """
            )
            # Backward-compatible migration for existing databases.
            cols = self.conn.execute("PRAGMA table_info(schedules_v10)").fetchall()
            names = {str(c[1]) for c in cols}
            if "test_cases_json" not in names:
                self.conn.execute("ALTER TABLE schedules_v10 ADD COLUMN test_cases_json TEXT NOT NULL DEFAULT '[]'")
            self.conn.commit()

    def _exec(
        self,
        sql: str,
        params: tuple[Any, ...] = (),
        *,
        fetchone: bool = False,
        fetchall: bool = False,
        commit: bool = False,
    ) -> Any:
        with self._lock:
            cur = self.conn.cursor()
            cur.execute(sql, params)
            payload = None
            if fetchone:
                payload = cur.fetchone()
            elif fetchall:
                payload = cur.fetchall()
            if commit:
                self.conn.commit()
            cur.close()
            return payload

    def log_event(
        self,
        *,
        actor_user_id: int | None,
        actor_email: str,
        actor_role: str,
        event_type: str,
        message: str,
        severity: str = "INFO",
        metadata: dict[str, Any] | None = None,
    ) -> tuple[bool, str]:
        try:
            self._exec(
                """
                INSERT INTO audit_logs_v10
                (created_at, actor_user_id, actor_email, actor_role, event_type, severity, message, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now().isoformat(),
                    actor_user_id if actor_user_id is not None else None,
                    str(actor_email or "unknown"),
                    str(actor_role or "unknown"),
                    str(event_type or "general"),
                    str(severity or "INFO").upper(),
                    str(message or ""),
                    json.dumps(metadata or {}, ensure_ascii=True),
                ),
                commit=True,
            )
            return True, "logged"
        except Exception as exc:
            return False, str(exc)

    def list_logs(
        self,
        *,
        limit: int = 300,
        severity: str = "",
        event_type: str = "",
        search: str = "",
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if severity:
            clauses.append("severity = ?")
            params.append(severity.upper())
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if search:
            clauses.append("(message LIKE ? OR actor_email LIKE ? OR metadata_json LIKE ?)")
            like = f"%{search.strip()}%"
            params.extend([like, like, like])

        where_sql = "WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._exec(
            f"""
            SELECT id, created_at, actor_user_id, actor_email, actor_role, event_type, severity, message, metadata_json
            FROM audit_logs_v10
            {where_sql}
            ORDER BY datetime(created_at) DESC
            LIMIT ?
            """,
            tuple(params + [max(1, int(limit))]),
            fetchall=True,
        )
        out: list[dict[str, Any]] = []
        for r in rows or []:
            meta_text = str(r["metadata_json"] or "{}")
            try:
                meta = json.loads(meta_text)
            except Exception:
                meta = {"raw": meta_text}
            out.append(
                {
                    "id": int(r["id"]),
                    "created_at": str(r["created_at"] or ""),
                    "actor_user_id": int(r["actor_user_id"]) if r["actor_user_id"] is not None else None,
                    "actor_email": str(r["actor_email"] or ""),
                    "actor_role": str(r["actor_role"] or ""),
                    "event_type": str(r["event_type"] or ""),
                    "severity": str(r["severity"] or ""),
                    "message": str(r["message"] or ""),
                    "metadata": meta,
                }
            )
        return out

    def _parse_hhmm(self, value: str) -> tuple[int, int]:
        text = str(value or "09:00").strip()
        parts = text.split(":")
        if len(parts) != 2:
            return 9, 0
        try:
            hh = min(23, max(0, int(parts[0])))
            mm = min(59, max(0, int(parts[1])))
            return hh, mm
        except Exception:
            return 9, 0

    def _compute_next_run(
        self,
        *,
        frequency: str,
        run_time: str,
        weekdays: str,
        cron_expr: str,
        now: datetime | None = None,
    ) -> str:
        now_utc = now or utc_now()
        freq = str(frequency or "daily").strip().lower()
        hh, mm = self._parse_hhmm(run_time)

        if freq == "once":
            candidate = now_utc.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if candidate <= now_utc:
                candidate = now_utc + timedelta(minutes=1)
            return candidate.isoformat()

        if freq == "daily":
            candidate = now_utc.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if candidate <= now_utc:
                candidate += timedelta(days=1)
            return candidate.isoformat()

        if freq == "weekly":
            day_map = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
            tokens = [t.strip().lower()[:3] for t in str(weekdays or "").split(",") if t.strip()]
            selected = sorted({day_map[t] for t in tokens if t in day_map}) or [0]
            base = now_utc.replace(hour=hh, minute=mm, second=0, microsecond=0)
            for offset in range(0, 8):
                probe = base + timedelta(days=offset)
                if probe.weekday() in selected and probe > now_utc:
                    return probe.isoformat()
            return (base + timedelta(days=7)).isoformat()

        if freq == "monthly":
            candidate = now_utc.replace(day=1, hour=hh, minute=mm, second=0, microsecond=0)
            if candidate <= now_utc:
                month = candidate.month + 1
                year = candidate.year
                if month > 12:
                    month = 1
                    year += 1
                candidate = candidate.replace(year=year, month=month)
            return candidate.isoformat()

        if freq == "cron":
            try:
                from croniter import croniter  # type: ignore

                itr = croniter(str(cron_expr or "0 * * * *"), now_utc)
                return itr.get_next(datetime).replace(tzinfo=timezone.utc).isoformat()
            except Exception:
                # Safe fallback when croniter is not available.
                return (now_utc + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0).isoformat()

        return (now_utc + timedelta(hours=1)).isoformat()

    def create_schedule(
        self,
        *,
        user_id: int,
        name: str,
        engine: str,
        browser: str,
        target_url: str,
        test_cases: list[dict[str, Any]] | None = None,
        frequency: str,
        run_time: str = "09:00",
        weekdays: str = "",
        cron_expr: str = "",
        email_to: str = "",
        timezone_name: str = "UTC",
        is_active: bool = True,
    ) -> tuple[bool, str]:
        created = utc_now().isoformat()
        next_run = self._compute_next_run(
            frequency=frequency,
            run_time=run_time,
            weekdays=weekdays,
            cron_expr=cron_expr,
        )
        try:
            self._exec(
                """
                INSERT INTO schedules_v10
                (user_id, name, engine, browser, target_url, test_cases_json, frequency, run_time, weekdays, cron_expr, email_to, timezone, is_active,
                 next_run_at, last_run_at, last_status, last_message, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(user_id),
                    str(name or "Scheduled Run"),
                    str(engine or "selenium"),
                    str(browser or "chrome"),
                    str(target_url or ""),
                    json.dumps(test_cases or [], ensure_ascii=True),
                    str(frequency or "daily"),
                    str(run_time or "09:00"),
                    str(weekdays or ""),
                    str(cron_expr or ""),
                    str(email_to or ""),
                    str(timezone_name or "UTC"),
                    1 if is_active else 0,
                    next_run,
                    None,
                    None,
                    None,
                    created,
                    created,
                ),
                commit=True,
            )
            return True, "Schedule created"
        except Exception as exc:
            return False, str(exc)

    def list_schedules(self, *, user_id: int | None = None, active_only: bool = False) -> list[dict[str, Any]]:
        where_clauses: list[str] = []
        params: list[Any] = []
        if user_id is not None:
            where_clauses.append("user_id = ?")
            params.append(int(user_id))
        if active_only:
            where_clauses.append("is_active = 1")
        where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
        rows = self._exec(
            f"""
            SELECT id, user_id, name, engine, browser, target_url, test_cases_json, frequency, run_time, weekdays, cron_expr, email_to,
                   timezone, is_active, next_run_at, last_run_at, last_status, last_message, created_at, updated_at
            FROM schedules_v10
            {where_sql}
            ORDER BY datetime(created_at) DESC
            """,
            tuple(params),
            fetchall=True,
        )
        out: list[dict[str, Any]] = []
        for r in rows or []:
            out.append(
                {
                    "id": int(r["id"]),
                    "user_id": int(r["user_id"]),
                    "name": str(r["name"] or ""),
                    "engine": str(r["engine"] or ""),
                    "browser": str(r["browser"] or ""),
                    "target_url": str(r["target_url"] or ""),
                    "test_cases": json.loads(str(r["test_cases_json"] or "[]")),
                    "frequency": str(r["frequency"] or ""),
                    "run_time": str(r["run_time"] or ""),
                    "weekdays": str(r["weekdays"] or ""),
                    "cron_expr": str(r["cron_expr"] or ""),
                    "email_to": str(r["email_to"] or ""),
                    "timezone": str(r["timezone"] or ""),
                    "is_active": int(r["is_active"] or 0) == 1,
                    "next_run_at": str(r["next_run_at"] or ""),
                    "last_run_at": str(r["last_run_at"] or ""),
                    "last_status": str(r["last_status"] or ""),
                    "last_message": str(r["last_message"] or ""),
                    "created_at": str(r["created_at"] or ""),
                    "updated_at": str(r["updated_at"] or ""),
                }
            )
        return out

    def update_schedule(
        self,
        schedule_id: int,
        *,
        name: str | None = None,
        engine: str | None = None,
        browser: str | None = None,
        target_url: str | None = None,
        test_cases: list[dict[str, Any]] | None = None,
        frequency: str | None = None,
        run_time: str | None = None,
        weekdays: str | None = None,
        cron_expr: str | None = None,
        email_to: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[bool, str]:
        row = self._exec(
            """
            SELECT id, name, engine, browser, target_url, test_cases_json, frequency, run_time, weekdays, cron_expr, email_to, is_active
            FROM schedules_v10
            WHERE id = ?
            """,
            (int(schedule_id),),
            fetchone=True,
        )
        if not row:
            return False, "Schedule not found"

        merged = {
            "name": str(name if name is not None else row["name"]),
            "engine": str(engine if engine is not None else row["engine"]),
            "browser": str(browser if browser is not None else row["browser"]),
            "target_url": str(target_url if target_url is not None else row["target_url"]),
            "test_cases_json": json.dumps(
                test_cases if test_cases is not None else json.loads(str(row["test_cases_json"] or "[]")),
                ensure_ascii=True,
            ),
            "frequency": str(frequency if frequency is not None else row["frequency"]),
            "run_time": str(run_time if run_time is not None else row["run_time"]),
            "weekdays": str(weekdays if weekdays is not None else row["weekdays"]),
            "cron_expr": str(cron_expr if cron_expr is not None else row["cron_expr"]),
            "email_to": str(email_to if email_to is not None else row["email_to"]),
            "is_active": 1 if (is_active if is_active is not None else int(row["is_active"] or 0) == 1) else 0,
        }

        next_run = self._compute_next_run(
            frequency=merged["frequency"],
            run_time=merged["run_time"],
            weekdays=merged["weekdays"],
            cron_expr=merged["cron_expr"],
        )
        try:
            self._exec(
                """
                UPDATE schedules_v10
                SET name = ?, engine = ?, browser = ?, target_url = ?, test_cases_json = ?, frequency = ?, run_time = ?, weekdays = ?, cron_expr = ?,
                    email_to = ?, is_active = ?, next_run_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    merged["name"],
                    merged["engine"],
                    merged["browser"],
                    merged["target_url"],
                    merged["test_cases_json"],
                    merged["frequency"],
                    merged["run_time"],
                    merged["weekdays"],
                    merged["cron_expr"],
                    merged["email_to"],
                    merged["is_active"],
                    next_run if merged["is_active"] == 1 else None,
                    utc_now().isoformat(),
                    int(schedule_id),
                ),
                commit=True,
            )
            return True, "Schedule updated"
        except Exception as exc:
            return False, str(exc)

    def delete_schedule(self, schedule_id: int) -> tuple[bool, str]:
        try:
            self._exec("DELETE FROM schedules_v10 WHERE id = ?", (int(schedule_id),), commit=True)
            return True, "Schedule deleted"
        except Exception as exc:
            return False, str(exc)

    def get_due_schedules(self) -> list[dict[str, Any]]:
        now_text = utc_now().isoformat()
        rows = self._exec(
            """
            SELECT id, user_id, name, engine, browser, target_url, test_cases_json, frequency, run_time, weekdays, cron_expr, email_to,
                   timezone, is_active, next_run_at
            FROM schedules_v10
            WHERE is_active = 1 AND next_run_at IS NOT NULL AND next_run_at <= ?
            ORDER BY datetime(next_run_at) ASC
            """,
            (now_text,),
            fetchall=True,
        )
        out: list[dict[str, Any]] = []
        for r in rows or []:
            out.append(
                {
                    "id": int(r["id"]),
                    "user_id": int(r["user_id"]),
                    "name": str(r["name"] or ""),
                    "engine": str(r["engine"] or ""),
                    "browser": str(r["browser"] or ""),
                    "target_url": str(r["target_url"] or ""),
                    "test_cases": json.loads(str(r["test_cases_json"] or "[]")),
                    "frequency": str(r["frequency"] or ""),
                    "run_time": str(r["run_time"] or ""),
                    "weekdays": str(r["weekdays"] or ""),
                    "cron_expr": str(r["cron_expr"] or ""),
                    "email_to": str(r["email_to"] or ""),
                    "timezone": str(r["timezone"] or ""),
                    "is_active": int(r["is_active"] or 0) == 1,
                    "next_run_at": str(r["next_run_at"] or ""),
                }
            )
        return out

    def mark_schedule_run(
        self,
        schedule_id: int,
        *,
        status: str,
        message: str,
        next_run_at: str | None = None,
    ) -> tuple[bool, str]:
        row = self._exec(
            """
            SELECT frequency, run_time, weekdays, cron_expr, is_active
            FROM schedules_v10
            WHERE id = ?
            """,
            (int(schedule_id),),
            fetchone=True,
        )
        if not row:
            return False, "Schedule not found"
        try:
            computed_next = None
            if int(row["is_active"] or 0) == 1:
                computed_next = next_run_at or self._compute_next_run(
                    frequency=str(row["frequency"] or ""),
                    run_time=str(row["run_time"] or ""),
                    weekdays=str(row["weekdays"] or ""),
                    cron_expr=str(row["cron_expr"] or ""),
                )
            self._exec(
                """
                UPDATE schedules_v10
                SET last_run_at = ?, last_status = ?, last_message = ?, next_run_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    utc_now().isoformat(),
                    str(status or ""),
                    str(message or ""),
                    computed_next,
                    utc_now().isoformat(),
                    int(schedule_id),
                ),
                commit=True,
            )
            return True, "Schedule run updated"
        except Exception as exc:
            return False, str(exc)

    def create_bug_report(
        self,
        *,
        user_id: int | None,
        run_id: int | None,
        test_case_name: str,
        failure_step: str,
        expected_result: str,
        actual_result: str,
        screenshot_path: str = "",
        environment: dict[str, Any] | None = None,
        status: str = "open",
    ) -> tuple[bool, str]:
        try:
            self._exec(
                """
                INSERT INTO bug_reports_v10
                (created_at, user_id, run_id, test_case_name, failure_step, expected_result, actual_result, screenshot_path, environment_json, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now().isoformat(),
                    int(user_id) if user_id is not None else None,
                    int(run_id) if run_id is not None else None,
                    str(test_case_name or ""),
                    str(failure_step or ""),
                    str(expected_result or ""),
                    str(actual_result or ""),
                    str(screenshot_path or ""),
                    json.dumps(environment or {}, ensure_ascii=True),
                    str(status or "open"),
                ),
                commit=True,
            )
            return True, "Bug report created"
        except Exception as exc:
            return False, str(exc)

    def list_bug_reports(
        self,
        *,
        user_id: int | None = None,
        status: str = "",
        limit: int = 400,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if user_id is not None:
            clauses.append("user_id = ?")
            params.append(int(user_id))
        if status:
            clauses.append("status = ?")
            params.append(status)
        where_sql = "WHERE " + " AND ".join(clauses) if clauses else ""
        rows = self._exec(
            f"""
            SELECT id, created_at, user_id, run_id, test_case_name, failure_step, expected_result, actual_result, screenshot_path, environment_json, status
            FROM bug_reports_v10
            {where_sql}
            ORDER BY datetime(created_at) DESC
            LIMIT ?
            """,
            tuple(params + [max(1, int(limit))]),
            fetchall=True,
        )
        out: list[dict[str, Any]] = []
        for r in rows or []:
            env_text = str(r["environment_json"] or "{}")
            try:
                env = json.loads(env_text)
            except Exception:
                env = {"raw": env_text}
            out.append(
                {
                    "id": int(r["id"]),
                    "created_at": str(r["created_at"] or ""),
                    "user_id": int(r["user_id"]) if r["user_id"] is not None else None,
                    "run_id": int(r["run_id"]) if r["run_id"] is not None else None,
                    "test_case_name": str(r["test_case_name"] or ""),
                    "failure_step": str(r["failure_step"] or ""),
                    "expected_result": str(r["expected_result"] or ""),
                    "actual_result": str(r["actual_result"] or ""),
                    "screenshot_path": str(r["screenshot_path"] or ""),
                    "environment": env,
                    "status": str(r["status"] or "open"),
                }
            )
        return out

    def update_bug_status(self, bug_id: int, *, status: str) -> tuple[bool, str]:
        safe = str(status or "open").strip().lower()
        if safe not in {"open", "in_progress", "resolved", "closed"}:
            return False, "Invalid bug status"
        try:
            self._exec(
                "UPDATE bug_reports_v10 SET status = ? WHERE id = ?",
                (safe, int(bug_id)),
                commit=True,
            )
            return True, "Bug status updated"
        except Exception as exc:
            return False, str(exc)


__all__ = ["PlatformStore", "DEFAULT_OPS_DB_PATH", "utc_now"]
