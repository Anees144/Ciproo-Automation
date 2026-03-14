from __future__ import annotations

import os
from typing import Any

import pandas as pd

from backend.execution_engine import ExecutionEngine
from backend.platform_store import PlatformStore
from backend.security_v10 import (
    DEFAULT_ADMIN_EMAIL,
    DEFAULT_DB_URL,
    DEFAULT_JWT_SECRET,
    DEFAULT_REDIS_URL,
    SecurityServiceV10,
)


def resolve_backend_config() -> tuple[str, str, str]:
    pg = os.getenv("POSTGRES_URL", DEFAULT_DB_URL)
    redis_url = os.getenv("REDIS_URL", DEFAULT_REDIS_URL)
    jwt_secret = os.getenv("CIPROO_JWT_SECRET", DEFAULT_JWT_SECRET)
    return pg, redis_url, jwt_secret


def _normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    required = ["Test_Case_ID", "Description", "Steps", "Expected_Result"]
    aliases = {
        "testcaseid": "Test_Case_ID",
        "testcase": "Test_Case_ID",
        "testid": "Test_Case_ID",
        "description": "Description",
        "steps": "Steps",
        "step": "Steps",
        "expectedresult": "Expected_Result",
        "expected": "Expected_Result",
    }
    rename_map = {}
    for col in df.columns:
        key = "".join(ch for ch in str(col).lower() if ch.isalnum())
        if key in aliases:
            rename_map[col] = aliases[key]
    out = df.rename(columns=rename_map)
    for req in required:
        if req not in out.columns:
            out[req] = ""
    return out[required].fillna("")


def _df_to_cases(df: pd.DataFrame) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for idx, row in df.iterrows():
        rows.append(
            {
                "id": str(row.get("Test_Case_ID", f"TC{idx + 1}")),
                "description": str(row.get("Description", "")),
                "steps": str(row.get("Steps", "")),
                "expected": str(row.get("Expected_Result", "")),
            }
        )
    return rows


class SchedulerService:
    def __init__(self) -> None:
        pg, redis_url, jwt_secret = resolve_backend_config()
        self.security = SecurityServiceV10(
            db_url=pg,
            redis_url=redis_url,
            jwt_secret=jwt_secret,
            admin_email=os.getenv("CIPROO_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL),
            admin_password=os.getenv("CIPROO_ADMIN_PASSWORD", "Anees@321@Admin??"),
        )
        self.store = PlatformStore()
        self.engine = ExecutionEngine()

    def run_due_once(self) -> dict[str, Any]:
        due = self.store.get_due_schedules()
        done = 0
        failed = 0
        for schedule in due:
            ok, _ = self._run_single_schedule(schedule)
            if ok:
                done += 1
            else:
                failed += 1
        return {"due": len(due), "completed": done, "failed": failed}

    def _run_single_schedule(self, schedule: dict[str, Any]) -> tuple[bool, str]:
        cases = schedule.get("test_cases") or []
        if not cases:
            self.store.mark_schedule_run(int(schedule["id"]), status="error", message="No test cases attached")
            return False, "No test cases attached"

        df = _normalize_df(pd.DataFrame(cases))
        result, _ = self.engine.run(
            engine=str(schedule.get("engine", "selenium")).lower(),
            cases_df=df,
            base_url=str(schedule.get("target_url", "")),
            browser=str(schedule.get("browser", "chrome")),
            headless=True,
            max_workers=1,
            retries=1,
            step_delay=0.3,
            timeout_seconds=12,
        )
        result["total"] = int(result.get("passed", 0)) + int(result.get("failed", 0)) + int(result.get("skipped", 0))

        save_ok, save_msg = self.security.save_test_run(
            user_id=int(schedule["user_id"]),
            framework=f"scheduled-{schedule.get('engine', 'selenium')}",
            status=str(result.get("status", "completed")),
            target_url=str(schedule.get("target_url", "")),
            test_cases=_df_to_cases(df),
            result=result,
        )
        if not save_ok:
            self.store.mark_schedule_run(int(schedule["id"]), status="error", message=save_msg)
            return False, save_msg

        self.store.mark_schedule_run(
            int(schedule["id"]),
            status=str(result.get("status", "completed")),
            message=f"Scheduled execution completed with status {result.get('status')}",
        )
        self.store.log_event(
            actor_user_id=None,
            actor_email="scheduler@system",
            actor_role="system",
            event_type="scheduler.job_run",
            severity="INFO" if int(result.get("failed", 0)) == 0 else "WARN",
            message=f"Schedule {schedule.get('id')} finished with status {result.get('status')}",
            metadata={"schedule_id": schedule.get("id"), "failed": int(result.get("failed", 0))},
        )
        return True, "ok"


__all__ = ["SchedulerService", "resolve_backend_config"]

