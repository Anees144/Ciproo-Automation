from __future__ import annotations

import io
import json
import os
import smtplib
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

if not os.getenv("CIPROO_DATA_DIR", "").strip():
    if getattr(sys, "frozen", False):
        _storage_base = Path(sys.executable).resolve().parent
    else:
        _storage_base = Path(__file__).resolve().parent
    _storage_root = _storage_base / "ciproo_data"
    os.environ.setdefault("CIPROO_DATA_DIR", str(_storage_root))
    os.environ.setdefault("CIPROO_SESSION_DIR", str(_storage_root / "sessions"))

from backend.execution_engine import ExecutionEngine
from backend.platform_store import PlatformStore
from backend.session_store import clear_session, load_session, save_session
from backend.security_v10 import (
    DEFAULT_ADMIN_EMAIL,
    DEFAULT_DB_URL,
    DEFAULT_JWT_SECRET,
    DEFAULT_REDIS_URL,
    SecurityServiceV10,
)
from ui.design_system import apply_global_theme, hero, shell_close, shell_open
from ui.test_execution_enhanced import render_test_execution_enhanced
from ui.script_display_utility import ScriptDisplayUtility


st.set_page_config(page_title="Ciproo User Bot", page_icon="C", layout="wide")
apply_global_theme()

REQUIRED_COLUMNS = ["Test_Case_ID", "Description", "Steps", "Expected_Result"]
SUPPORTED_ENGINES = ["Selenium", "Playwright", "Cypress"]
SUPPORTED_BROWSERS = ["chrome", "firefox", "edge"]
MOBILE_PRESETS = {
    "iPhone 12": (390, 844),
    "Pixel 5": (393, 851),
    "Galaxy S20": (412, 915),
    "iPad Mini": (768, 1024),
}


@st.cache_resource
def get_security_service(db_url: str, redis_url: str, jwt_secret: str) -> SecurityServiceV10:
    return SecurityServiceV10(
        db_url=db_url,
        redis_url=redis_url,
        jwt_secret=jwt_secret,
        admin_email=os.getenv("CIPROO_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL),
        admin_password=os.getenv("CIPROO_ADMIN_PASSWORD", "Anees@321@Admin??"),
    )


@st.cache_resource
def get_ops_store() -> PlatformStore:
    return PlatformStore()


@st.cache_resource
def get_execution_engine() -> ExecutionEngine:
    return ExecutionEngine()


def resolve_backend_config() -> tuple[str, str, str]:
    try:
        secret_pg = st.secrets.get("POSTGRES_URL", "")
    except Exception:
        secret_pg = ""
    try:
        secret_redis = st.secrets.get("REDIS_URL", "")
    except Exception:
        secret_redis = ""
    try:
        secret_jwt = st.secrets.get("CIPROO_JWT_SECRET", "")
    except Exception:
        secret_jwt = ""

    pg = secret_pg or os.getenv("POSTGRES_URL", DEFAULT_DB_URL)
    redis_url = secret_redis or os.getenv("REDIS_URL", DEFAULT_REDIS_URL)
    jwt_secret = secret_jwt or os.getenv("CIPROO_JWT_SECRET", DEFAULT_JWT_SECRET)
    return pg, redis_url, jwt_secret


def init_state() -> None:
    defaults: dict[str, Any] = {
        "bot_token": "",
        "bot_user": None,
        "bot_auth_mode": "login",
        "bot_df": pd.DataFrame(columns=REQUIRED_COLUMNS),
        "bot_url": "https://demoqa.com/automation-practice-form",
        "bot_engine": "Selenium",
        "bot_browser": "chrome",
        "bot_headless": False,
        "bot_generated_code": "",
        "bot_run_result": None,
        "bot_selected_run_id": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def log_event(
    store: PlatformStore,
    *,
    user: dict[str, Any] | None,
    event_type: str,
    message: str,
    severity: str = "INFO",
    metadata: dict[str, Any] | None = None,
) -> None:
    actor_id = int(user["id"]) if user and user.get("id") is not None else None
    actor_email = str(user.get("email", "guest")) if user else "guest"
    actor_role = str(user.get("role", "guest")) if user else "guest"
    store.log_event(
        actor_user_id=actor_id,
        actor_email=actor_email,
        actor_role=actor_role,
        event_type=event_type,
        message=message,
        severity=severity,
        metadata=metadata or {},
    )


def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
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
    for req in REQUIRED_COLUMNS:
        if req not in out.columns:
            out[req] = ""
    return out[REQUIRED_COLUMNS].fillna("")


def validate_df(df: pd.DataFrame) -> tuple[bool, str]:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        return False, "Missing required columns: " + ", ".join(missing)
    if df.empty:
        return False, "No test cases found in file."
    return True, "ok"


def df_to_cases(df: pd.DataFrame) -> list[dict[str, Any]]:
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


def template_excel_bytes() -> bytes:
    sample = pd.DataFrame(
        [
            {
                "Test_Case_ID": "TC001",
                "Description": "Open page and verify form",
                "Steps": "Navigate to page. Verify form is visible.",
                "Expected_Result": "Form should be visible",
            },
            {
                "Test_Case_ID": "TC002",
                "Description": "Fill and submit",
                "Steps": "Enter first name 'John'. Enter email 'john@example.com'. Click submit.",
                "Expected_Result": "Submission should complete",
            },
        ]
    )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        sample.to_excel(writer, sheet_name="TestCases", index=False)
    return buf.getvalue()


def html_report(result: dict[str, Any], user: dict[str, Any], target_url: str) -> str:
    failures = result.get("failures") or []
    rows = ""
    for item in failures:
        rows += (
            "<tr>"
            f"<td>{item.get('testcase', '')}</td>"
            f"<td>{item.get('reason_short', '')}</td>"
            f"<td>{str(item.get('reason', ''))[:240]}</td>"
            "</tr>"
        )
    if not rows:
        rows = "<tr><td colspan='3'>No failures</td></tr>"
    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <title>Ciproo Report</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; }}
    .grid {{ display:grid; grid-template-columns:repeat(4, minmax(120px, 1fr)); gap: 12px; margin:16px 0; }}
    .card {{ border:1px solid #d9d9d9; border-radius:10px; padding: 10px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ border:1px solid #ddd; padding:8px; text-align:left; }}
    th {{ background:#f5f5f5; }}
  </style>
</head>
<body>
  <h2>Ciproo QA Report</h2>
  <p>User: {user.get('email', '')}</p>
  <p>Target URL: {target_url}</p>
  <div class="grid">
    <div class="card"><b>Status</b><br>{result.get("status", "")}</div>
    <div class="card"><b>Passed</b><br>{result.get("passed", 0)}</div>
    <div class="card"><b>Failed</b><br>{result.get("failed", 0)}</div>
    <div class="card"><b>Duration</b><br>{result.get("duration", "")}</div>
  </div>
  <h3>Failure Details</h3>
  <table>
    <thead><tr><th>Test Case</th><th>Reason</th><th>Message</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</body>
</html>"""


def simple_pdf_bytes(lines: list[str]) -> bytes:
    safe_lines = [line.replace("(", "[").replace(")", "]") for line in lines][:45]
    content_stream = "BT /F1 11 Tf 50 780 Td 14 TL " + " ".join(f"({line}) Tj T*" for line in safe_lines) + " ET"
    content_bytes = content_stream.encode("latin-1", errors="replace")
    objects = []
    objects.append(b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\\n")
    objects.append(b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\\n")
    objects.append(
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\\n"
    )
    objects.append(b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\\n")
    objects.append(f"5 0 obj << /Length {len(content_bytes)} >> stream\\n".encode("ascii") + content_bytes + b"\\nendstream endobj\\n")

    pdf = bytearray(b"%PDF-1.4\\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\\n0 {len(offsets)}\\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \\n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \\n".encode("ascii"))
    pdf.extend(
        (
            "trailer\\n"
            f"<< /Size {len(offsets)} /Root 1 0 R >>\\n"
            "startxref\\n"
            f"{xref_pos}\\n"
            "%%EOF\\n"
        ).encode("ascii")
    )
    return bytes(pdf)


def send_report_email(to_email: str, subject: str, html_body: str) -> tuple[bool, str]:
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "ciproo@localhost")

    if not smtp_host:
        return False, "SMTP_HOST is not configured"

    try:
        # Avoid optional email.mime packaging issues in frozen builds.
        message = (
            f"From: {smtp_from}\r\n"
            f"To: {to_email}\r\n"
            f"Subject: {subject}\r\n"
            "MIME-Version: 1.0\r\n"
            "Content-Type: text/html; charset=utf-8\r\n"
            "\r\n"
            f"{html_body}"
        )

        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.starttls()
            if smtp_user:
                server.login(smtp_user, smtp_password)
            server.sendmail(smtp_from, [to_email], message.encode("utf-8"))
        return True, "Email sent"
    except Exception as exc:
        return False, str(exc)


def parse_access_expires(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text or text.lower() in {"unlimited", "none", "not set", "null"}:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


def has_active_access(user: dict[str, Any]) -> bool:
    expiry = parse_access_expires(user.get("access_expires"))
    if not expiry:
        return True
    return expiry > datetime.now(timezone.utc)


def access_remaining_text(user: dict[str, Any]) -> str:
    expiry = parse_access_expires(user.get("access_expires"))
    if not expiry:
        return "Unlimited"
    delta = expiry - datetime.now(timezone.utc)
    if delta.total_seconds() <= 0:
        return "Expired"
    days = delta.days
    hours = int((delta.seconds % 86400) / 3600)
    if days > 0:
        return f"{days}d {hours}h"
    mins = int((delta.seconds % 3600) / 60)
    return f"{hours}h {mins}m"


def auth_gate(security: SecurityServiceV10, store: PlatformStore) -> dict[str, Any] | None:
    if not st.session_state.get("bot_token"):
        saved = load_session("user")
        if saved and saved.get("token"):
            st.session_state["bot_token"] = str(saved.get("token", ""))
            if isinstance(saved.get("user"), dict):
                st.session_state["bot_user"] = saved.get("user")

    token = st.session_state.get("bot_token", "")
    if token:
        ok, payload, _ = security.decode_token(token)
        if ok and payload:
            user = security.get_user_by_id(int(payload.get("user_id", 0)))
            if user and user.get("is_approved") and str(user.get("role", "user")) == "user" and has_active_access(user):
                st.session_state["bot_user"] = user
                save_session("user", token, user)
                return user
        st.session_state["bot_token"] = ""
        st.session_state["bot_user"] = None
        clear_session("user")

    hero("CIPROO USER BOT", "Enterprise QA automation workspace")
    shell_open()
    st.markdown("<div class='ciproo-label'>Secure login is required. User accounts only.</div>", unsafe_allow_html=True)
    mode = st.session_state.get("bot_auth_mode", "login")

    if mode == "login":
        email = st.text_input("Email", key="bot_login_email")
        password = st.text_input("Password", type="password", key="bot_login_password")
        left, right = st.columns(2)
        with left:
            if st.button("Login", type="primary", use_container_width=True):
                allowed, _ = security.check_rate_limit(f"bot-login:{email}", max_per_minute=25)
                if not allowed:
                    st.error("Too many attempts. Please wait one minute.")
                    log_event(store, user=None, event_type="auth.rate_limited", message=f"Rate limit for {email}", severity="WARN")
                else:
                    ok, user, msg = security.authenticate(email, password)
                    if not ok or not user:
                        st.error(msg)
                        log_event(store, user=None, event_type="auth.login_failed", message=f"Login failed for {email}", severity="WARN")
                    elif str(user.get("role", "user")) != "user":
                        st.error("This account is not allowed in User Bot.")
                        log_event(store, user=user, event_type="auth.login_denied_role", message="Non-user role tried user bot", severity="WARN")
                    else:
                        tok_ok, token_or_msg = security.issue_token(int(user["id"]), "user", days=30)
                        if tok_ok:
                            st.session_state["bot_token"] = token_or_msg
                            st.session_state["bot_user"] = user
                            save_session("user", token_or_msg, user)
                            log_event(store, user=user, event_type="auth.login_success", message="User logged in")
                            st.rerun()
                        else:
                            st.error(token_or_msg)
        with right:
            if st.button("Create Account", use_container_width=True):
                st.session_state["bot_auth_mode"] = "signup"
                st.rerun()
    else:
        email = st.text_input("New Email", key="bot_signup_email")
        password = st.text_input("New Password", type="password", key="bot_signup_password")
        left, right = st.columns(2)
        with left:
            if st.button("Submit Signup Request", type="primary", use_container_width=True):
                ok, msg = security.signup_request(email, password)
                if ok:
                    st.success(msg)
                    log_event(store, user=None, event_type="auth.signup_requested", message=f"Signup requested for {email}")
                    st.session_state["bot_auth_mode"] = "login"
                else:
                    st.error(msg)
        with right:
            if st.button("Back to Login", use_container_width=True):
                st.session_state["bot_auth_mode"] = "login"
                st.rerun()
    shell_close()
    return None


def render_dashboard(current_user: dict[str, Any], security: SecurityServiceV10, store: PlatformStore) -> None:
    runs = security.list_test_runs(user_id=int(current_user["id"]), limit=300)
    bug_reports = store.list_bug_reports(user_id=int(current_user["id"]), limit=300)

    total_runs = len(runs)
    passed_runs = sum(1 for r in runs if int(r.get("failed", 0)) == 0)
    failed_runs = total_runs - passed_runs
    success_rate = round((passed_runs / total_runs) * 100, 2) if total_runs else 0.0
    total_cases = sum(int(r.get("total", 0)) for r in runs)
    total_duration = sum(float(r.get("duration_seconds", 0.0)) for r in runs)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Runs", total_runs)
    m2.metric("Success Rate", f"{success_rate}%")
    m3.metric("Failed Runs", failed_runs)
    m4.metric("Open Bugs", len([b for b in bug_reports if b.get("status") in {"open", "in_progress"}]))

    m5, m6 = st.columns(2)
    m5.metric("Executed Test Cases", total_cases)
    m6.metric("Total Execution Time", f"{round(total_duration, 1)}s")

    if runs:
        df = pd.DataFrame(runs)
        if "created_at" in df.columns:
            df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce")
        trend = (
            df.groupby(df["created_at"].dt.date, dropna=True)["failed"].sum().reset_index().rename(columns={"created_at": "date"})
            if "created_at" in df.columns
            else pd.DataFrame()
        )
        c1, c2 = st.columns(2)
        with c1:
            by_engine = px.histogram(df, x="framework", color="status", barmode="group", title="Runs by Engine")
            st.plotly_chart(by_engine, use_container_width=True)
        with c2:
            if not trend.empty:
                line = px.line(trend, x="created_at", y="failed", title="Failure Trend by Day")
                st.plotly_chart(line, use_container_width=True)
            else:
                st.info("No trend data available yet.")
        st.dataframe(df.head(50), use_container_width=True, height=240)
    else:
        st.info("No runs yet. Start by creating and executing a test suite.")


def render_test_creation(current_user: dict[str, Any], store: PlatformStore) -> None:
    left, right = st.columns([2, 1])
    with left:
        st.download_button(
            "Download Excel Template",
            data=template_excel_bytes(),
            file_name="ciproo_test_template.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        uploaded = st.file_uploader("Upload Test Cases (XLSX/XLS/CSV/JSON)", type=["xlsx", "xls", "csv", "json"])
        if uploaded is not None:
            try:
                raw = uploaded.getvalue()
                name = uploaded.name.lower()
                if name.endswith(".csv"):
                    df = pd.read_csv(io.BytesIO(raw))
                elif name.endswith(".json"):
                    payload = json.loads(raw.decode("utf-8"))
                    if isinstance(payload, dict):
                        payload = [payload]
                    df = pd.DataFrame(payload)
                else:
                    df = pd.read_excel(io.BytesIO(raw))
                normalized = normalize_df(df)
                ok, msg = validate_df(normalized)
                if not ok:
                    st.error(msg)
                else:
                    st.session_state["bot_df"] = normalized
                    st.success(f"Loaded {len(normalized)} test cases from file.")
                    log_event(
                        store,
                        user=current_user,
                        event_type="tests.uploaded",
                        message=f"Uploaded {len(normalized)} test cases",
                        metadata={"file": uploaded.name},
                    )
            except Exception as exc:
                st.error(f"Upload failed: {exc}")

        df = st.session_state.get("bot_df")
        if isinstance(df, pd.DataFrame) and not df.empty:
            st.dataframe(df, use_container_width=True, height=280)
    with right:
        st.markdown("### Test Configuration")
        st.session_state["bot_url"] = st.text_input("Target URL", value=st.session_state.get("bot_url", ""))
        st.session_state["bot_engine"] = st.selectbox(
            "Default Engine",
            SUPPORTED_ENGINES,
            index=SUPPORTED_ENGINES.index(st.session_state.get("bot_engine", "Selenium")),
        )
        st.session_state["bot_browser"] = st.selectbox(
            "Default Browser",
            SUPPORTED_BROWSERS,
            index=SUPPORTED_BROWSERS.index(st.session_state.get("bot_browser", "chrome")),
        )
        if st.button("Load Demo Test Cases", use_container_width=True):
            st.session_state["bot_df"] = pd.DataFrame(
                [
                    {
                        "Test_Case_ID": "TC001",
                        "Description": "Open page and verify form header",
                        "Steps": "Navigate to page. Verify form visible.",
                        "Expected_Result": "Form should be visible",
                    },
                    {
                        "Test_Case_ID": "TC002",
                        "Description": "Fill and submit form",
                        "Steps": "Enter first name 'John'. Enter email 'john@example.com'. Click submit.",
                        "Expected_Result": "Submission should complete",
                    },
                ]
            )
            log_event(store, user=current_user, event_type="tests.demo_loaded", message="Loaded demo test cases")
            st.rerun()

    with st.expander("Manual Test Case Entry"):
        with st.form("manual_case_form"):
            c1, c2 = st.columns(2)
            with c1:
                tc_id = st.text_input("Test Case ID")
                description = st.text_input("Description")
            with c2:
                steps = st.text_area("Steps", height=120)
                expected = st.text_input("Expected Result")
            submitted = st.form_submit_button("Add Test Case")
            if submitted:
                if not tc_id.strip():
                    st.error("Test Case ID is required.")
                else:
                    df = st.session_state.get("bot_df")
                    if not isinstance(df, pd.DataFrame):
                        df = pd.DataFrame(columns=REQUIRED_COLUMNS)
                    new_row = pd.DataFrame(
                        [{"Test_Case_ID": tc_id, "Description": description, "Steps": steps, "Expected_Result": expected}]
                    )
                    st.session_state["bot_df"] = pd.concat([normalize_df(df), new_row], ignore_index=True)
                    st.success("Test case added.")


def render_test_execution(
    current_user: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
    engine: ExecutionEngine,
) -> None:
    df = st.session_state.get("bot_df")
    if not isinstance(df, pd.DataFrame) or df.empty:
        st.info("Please upload or create test cases first.")
        return

    left, right = st.columns(2)
    with left:
        selected_engine = st.selectbox("Execution Engine", SUPPORTED_ENGINES, index=SUPPORTED_ENGINES.index(st.session_state["bot_engine"]))
        selected_browser = st.selectbox("Browser", SUPPORTED_BROWSERS, index=SUPPORTED_BROWSERS.index(st.session_state["bot_browser"]))
        headless = st.checkbox("Headless Execution", value=st.session_state.get("bot_headless", False))
    with right:
        workers = st.slider("Parallel Workers", 1, 10, 2)
        retries = st.slider("Retries", 0, 5, 1)
        step_delay = st.slider("Step Delay (seconds)", 0.0, 2.5, 0.4, 0.1)
        timeout_seconds = st.slider("Element Timeout (seconds)", 5, 40, 12)

    if st.button("Run Test Suite", type="primary", use_container_width=True):
        with st.spinner(f"Executing {selected_engine} suite..."):
            result, generated_code = engine.run(
                engine=selected_engine.lower(),
                cases_df=df,
                base_url=st.session_state["bot_url"],
                browser=selected_browser,
                headless=headless,
                max_workers=workers,
                retries=retries,
                step_delay=step_delay,
                timeout_seconds=timeout_seconds,
            )
        result["total"] = int(result.get("passed", 0)) + int(result.get("failed", 0)) + int(result.get("skipped", 0))
        st.session_state["bot_generated_code"] = generated_code
        st.session_state["bot_run_result"] = result
        st.session_state["bot_engine"] = selected_engine
        st.session_state["bot_browser"] = selected_browser
        st.session_state["bot_headless"] = headless

        cases = df_to_cases(df)
        save_ok, save_msg = security.save_test_run(
            user_id=int(current_user["id"]),
            framework=selected_engine.lower(),
            status=str(result.get("status", "completed")),
            target_url=st.session_state["bot_url"],
            test_cases=cases,
            result=result,
        )
        run_id = None
        if save_ok:
            latest = security.list_test_runs(user_id=int(current_user["id"]), limit=1)
            if latest:
                run_id = int(latest[0]["id"])
                st.session_state["bot_selected_run_id"] = run_id

        for failure in result.get("failures", []) or []:
            store.create_bug_report(
                user_id=int(current_user["id"]),
                run_id=run_id,
                test_case_name=str(failure.get("testcase", "unknown")),
                failure_step=str(failure.get("reason_short", "failure")),
                expected_result="Expected step to pass",
                actual_result=str(failure.get("reason", "")),
                screenshot_path=str(failure.get("screenshot", "")),
                environment={
                    "engine": selected_engine.lower(),
                    "browser": selected_browser,
                    "headless": headless,
                    "target_url": st.session_state["bot_url"],
                },
            )

        log_event(
            store,
            user=current_user,
            event_type="execution.run_finished",
            message=f"{selected_engine} run finished: {result.get('status')}",
            severity="INFO" if int(result.get("failed", 0)) == 0 else "WARN",
            metadata={"engine": selected_engine, "browser": selected_browser, "result": result.get("status")},
        )

        if str(result.get("status", "")).startswith("error"):
            st.error("Execution completed with runtime errors. Check logs in Reports.")
        elif int(result.get("failed", 0)) > 0:
            st.warning("Execution completed with failures. Bug reports were generated automatically.")
        else:
            st.success("Execution completed successfully.")


def render_automation_tools(
    current_user: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
    engine: ExecutionEngine,
) -> None:
    tool_tabs = st.tabs(["Cross Browser", "Mobile Simulation", "API Testing", "Load Testing"])

    with tool_tabs[0]:
        st.markdown("Run the current suite across multiple browsers.")
        df = st.session_state.get("bot_df")
        if not isinstance(df, pd.DataFrame) or df.empty:
            st.info("Upload test cases first.")
        else:
            selected = st.multiselect("Browsers", SUPPORTED_BROWSERS, default=["chrome", "firefox"])
            run_engine = st.selectbox("Engine", SUPPORTED_ENGINES, index=SUPPORTED_ENGINES.index(st.session_state["bot_engine"]), key="xb_engine")
            if st.button("Run Cross Browser Batch", use_container_width=True):
                if not selected:
                    st.error("Select at least one browser.")
                else:
                    summary: list[dict[str, Any]] = []
                    for browser in selected:
                        with st.spinner(f"Running {run_engine} on {browser}..."):
                            result, _ = engine.run(
                                engine=run_engine.lower(),
                                cases_df=df,
                                base_url=st.session_state["bot_url"],
                                browser=browser,
                                headless=True,
                                max_workers=1,
                                retries=1,
                                step_delay=0.2,
                                timeout_seconds=12,
                            )
                        summary.append(
                            {
                                "browser": browser,
                                "status": result.get("status", ""),
                                "passed": int(result.get("passed", 0)),
                                "failed": int(result.get("failed", 0)),
                                "duration": result.get("duration", ""),
                            }
                        )
                        security.save_test_run(
                            user_id=int(current_user["id"]),
                            framework=f"{run_engine.lower()}-{browser}",
                            status=str(result.get("status", "completed")),
                            target_url=st.session_state["bot_url"],
                            test_cases=df_to_cases(df),
                            result=result,
                        )
                    st.dataframe(pd.DataFrame(summary), use_container_width=True)
                    log_event(
                        store,
                        user=current_user,
                        event_type="execution.cross_browser",
                        message="Cross-browser batch execution completed",
                        metadata={"engine": run_engine, "browsers": selected},
                    )

    with tool_tabs[1]:
        st.markdown("Validate target on common mobile viewport sizes.")
        device = st.selectbox("Device Preset", list(MOBILE_PRESETS.keys()))
        width, height = MOBILE_PRESETS[device]
        st.caption(f"Viewport: {width}x{height}")
        if st.button("Run Mobile HTTP Smoke", use_container_width=True):
            ua = (
                "Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/121.0 Safari/537.36"
            )
            started = time.perf_counter()
            try:
                resp = requests.get(st.session_state["bot_url"], headers={"User-Agent": ua}, timeout=20)
                elapsed = round((time.perf_counter() - started) * 1000, 2)
                st.success(f"Status: {resp.status_code} | Response Time: {elapsed} ms")
                st.caption(f"Payload size: {len(resp.text)} bytes")
                log_event(
                    store,
                    user=current_user,
                    event_type="tools.mobile_smoke",
                    message=f"Mobile smoke done for {device}",
                    metadata={"status_code": resp.status_code, "response_ms": elapsed},
                )
            except Exception as exc:
                st.error(f"Mobile smoke failed: {exc}")

    with tool_tabs[2]:
        api_url = st.text_input("API URL", value="https://jsonplaceholder.typicode.com/posts/1")
        method = st.selectbox("Method", ["GET", "POST", "PUT", "DELETE"], index=0)
        payload = st.text_area("JSON Payload", value='{"title":"foo","body":"bar","userId":1}', height=120)
        headers_text = st.text_area("Headers JSON", value='{"Content-Type":"application/json"}', height=100)
        if st.button("Run API Test", use_container_width=True):
            try:
                headers = json.loads(headers_text or "{}")
                data = json.loads(payload or "{}") if method in {"POST", "PUT"} else None
                response = requests.request(method, api_url, json=data, headers=headers, timeout=30)
                st.success(f"HTTP {response.status_code}")
                st.caption(f"Response time: {round(response.elapsed.total_seconds() * 1000, 2)} ms")
                try:
                    st.json(response.json())
                except Exception:
                    st.code(response.text[:5000])
                log_event(
                    store,
                    user=current_user,
                    event_type="tools.api_test",
                    message=f"{method} {api_url} -> {response.status_code}",
                )
            except Exception as exc:
                st.error(f"API test failed: {exc}")

    with tool_tabs[3]:
        st.markdown("Concurrent request load check for endpoint stability.")
        url = st.text_input("Target URL", value=st.session_state["bot_url"], key="load_target_url")
        concurrent_users = st.slider("Concurrent Users", 1, 80, 15)
        requests_per_user = st.slider("Requests per User", 1, 20, 3)
        timeout = st.slider("Request Timeout (seconds)", 2, 20, 8)
        if st.button("Start Load Test", use_container_width=True):
            total = concurrent_users * requests_per_user
            ok_count = 0
            started = time.perf_counter()

            def run_one() -> bool:
                try:
                    return requests.get(url, timeout=timeout).ok
                except Exception:
                    return False

            with ThreadPoolExecutor(max_workers=concurrent_users) as pool:
                futures = [pool.submit(run_one) for _ in range(total)]
                for fut in as_completed(futures):
                    if fut.result():
                        ok_count += 1

            elapsed = max(0.001, time.perf_counter() - started)
            errors = total - ok_count
            rps = round(total / elapsed, 2)
            c1, c2, c3 = st.columns(3)
            c1.metric("Requests/sec", rps)
            c2.metric("Success", ok_count)
            c3.metric("Errors", errors)
            log_event(
                store,
                user=current_user,
                event_type="tools.load_test",
                message=f"Load test finished for {url}",
                metadata={"total": total, "success": ok_count, "errors": errors, "rps": rps},
            )


def render_reports(current_user: dict[str, Any], security: SecurityServiceV10, store: PlatformStore) -> None:
    result = st.session_state.get("bot_run_result")
    runs = security.list_test_runs(user_id=int(current_user["id"]), limit=500)

    if result:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Passed", int(result.get("passed", 0)))
        m2.metric("Failed", int(result.get("failed", 0)))
        m3.metric("Skipped", int(result.get("skipped", 0)))
        m4.metric("Duration", str(result.get("duration", "n/a")))

        pie_df = pd.DataFrame(
            [
                {"Status": "Passed", "Count": int(result.get("passed", 0))},
                {"Status": "Failed", "Count": int(result.get("failed", 0))},
                {"Status": "Skipped", "Count": int(result.get("skipped", 0))},
            ]
        )
        pie = px.pie(pie_df, names="Status", values="Count", hole=0.58, title="Latest Run Distribution")
        st.plotly_chart(pie, use_container_width=True)

        failures = result.get("failures", []) or []
        if failures:
            st.dataframe(pd.DataFrame(failures), use_container_width=True, height=220)

        with st.expander("Execution Logs"):
            st.text_area("logs", value=str(result.get("logs", "")), height=220, label_visibility="collapsed")
        with st.expander("Generated Script"):
            st.code(st.session_state.get("bot_generated_code", ""), language="python")
    else:
        st.info("No run results yet.")

    if runs:
        runs_df = pd.DataFrame(runs)
        st.markdown("### Run History")
        st.dataframe(runs_df, use_container_width=True, height=240)
    else:
        runs_df = pd.DataFrame()

    st.markdown("### Export Reports")
    export_html = html_report(
        result or {"status": "no_data", "passed": 0, "failed": 0, "duration": "0m 0s", "failures": []},
        current_user,
        st.session_state["bot_url"],
    )
    export_xlsx = io.BytesIO()
    with pd.ExcelWriter(export_xlsx, engine="openpyxl") as writer:
        if result:
            pd.DataFrame([result]).to_excel(writer, sheet_name="latest_run", index=False)
        if not runs_df.empty:
            runs_df.to_excel(writer, sheet_name="run_history", index=False)
    export_pdf = simple_pdf_bytes(
        [
            "Ciproo QA Report",
            f"User: {current_user.get('email', '')}",
            f"Status: {(result or {}).get('status', 'n/a')}",
            f"Passed: {(result or {}).get('passed', 0)}",
            f"Failed: {(result or {}).get('failed', 0)}",
            f"Duration: {(result or {}).get('duration', '0m 0s')}",
            f"Generated at: {datetime.now().isoformat()}",
        ]
    )
    c1, c2, c3 = st.columns(3)
    c1.download_button("Download HTML", export_html, file_name="ciproo_report.html", mime="text/html", use_container_width=True)
    c2.download_button(
        "Download Excel",
        export_xlsx.getvalue(),
        file_name="ciproo_report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
    c3.download_button("Download PDF", export_pdf, file_name="ciproo_report.pdf", mime="application/pdf", use_container_width=True)
    log_event(store, user=current_user, event_type="reports.viewed", message="Reports tab opened")


def render_bug_reports(current_user: dict[str, Any], store: PlatformStore) -> None:
    left, right = st.columns([2, 1])
    with right:
        status_filter = st.selectbox("Status Filter", ["", "open", "in_progress", "resolved", "closed"])
    bugs = store.list_bug_reports(user_id=int(current_user["id"]), status=status_filter, limit=500)
    if not bugs:
        st.info("No bug reports found.")
        return

    bugs_df = pd.DataFrame(bugs)
    left.dataframe(bugs_df, use_container_width=True, height=320)

    st.markdown("### Update Bug Status")
    b1, b2 = st.columns([1, 1])
    with b1:
        bug_id = st.number_input("Bug ID", min_value=1, value=int(bugs_df.iloc[0]["id"]), step=1)
    with b2:
        new_status = st.selectbox("New Status", ["open", "in_progress", "resolved", "closed"])
    if st.button("Apply Status Update", use_container_width=True):
        ok, msg = store.update_bug_status(int(bug_id), status=new_status)
        if ok:
            st.success(msg)
            log_event(store, user=current_user, event_type="bugs.status_updated", message=f"Bug {bug_id} -> {new_status}")
            st.rerun()
        else:
            st.error(msg)

    st.markdown("### Export Bug Reports")
    j = json.dumps(bugs, indent=2, ensure_ascii=True)
    csv_bytes = bugs_df.to_csv(index=False).encode("utf-8")
    xlsx = io.BytesIO()
    with pd.ExcelWriter(xlsx, engine="openpyxl") as writer:
        bugs_df.to_excel(writer, sheet_name="bug_reports", index=False)
    c1, c2, c3 = st.columns(3)
    c1.download_button("Export JSON", j, file_name="bug_reports.json", mime="application/json", use_container_width=True)
    c2.download_button("Export CSV", csv_bytes, file_name="bug_reports.csv", mime="text/csv", use_container_width=True)
    c3.download_button(
        "Export Excel",
        xlsx.getvalue(),
        file_name="bug_reports.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )


def run_scheduled_job(
    *,
    schedule: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
    engine: ExecutionEngine,
    actor: dict[str, Any],
) -> tuple[bool, str]:
    cases = schedule.get("test_cases") or []
    if not cases:
        return False, "No test cases attached to schedule"
    df = pd.DataFrame(cases)
    df = normalize_df(df)
    result, _ = engine.run(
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
    save_ok, save_msg = security.save_test_run(
        user_id=int(schedule["user_id"]),
        framework=f"scheduled-{schedule.get('engine', 'selenium')}",
        status=str(result.get("status", "completed")),
        target_url=str(schedule.get("target_url", "")),
        test_cases=df_to_cases(df),
        result=result,
    )
    if not save_ok:
        return False, save_msg
    if int(result.get("failed", 0)) > 0:
        latest = security.list_test_runs(user_id=int(schedule["user_id"]), limit=1)
        run_id = int(latest[0]["id"]) if latest else None
        for failure in result.get("failures", []) or []:
            store.create_bug_report(
                user_id=int(schedule["user_id"]),
                run_id=run_id,
                test_case_name=str(failure.get("testcase", "scheduled_case")),
                failure_step=str(failure.get("reason_short", "failure")),
                expected_result="Expected step to pass",
                actual_result=str(failure.get("reason", "")),
                screenshot_path=str(failure.get("screenshot", "")),
                environment={"scheduled": True, "schedule_id": schedule["id"], "engine": schedule.get("engine")},
            )
    store.mark_schedule_run(
        int(schedule["id"]),
        status=str(result.get("status", "completed")),
        message=f"Scheduled run finished with status {result.get('status')}",
    )
    if schedule.get("email_to"):
        report_html = html_report(result, actor, str(schedule.get("target_url", "")))
        send_report_email(str(schedule["email_to"]), f"Ciproo Scheduled Report: {schedule.get('name')}", report_html)
    return True, "Scheduled run completed"


def render_scheduling(
    current_user: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
    engine: ExecutionEngine,
) -> None:
    st.markdown("### Create Schedule")
    df = st.session_state.get("bot_df")
    has_cases = isinstance(df, pd.DataFrame) and not df.empty
    if not has_cases:
        st.info("Load test cases first. Schedules are saved with attached test cases.")

    with st.form("schedule_create_form"):
        s1, s2, s3 = st.columns(3)
        with s1:
            name = st.text_input("Schedule Name", value="Daily QA Regression")
            sch_engine = st.selectbox("Engine", SUPPORTED_ENGINES, index=SUPPORTED_ENGINES.index(st.session_state["bot_engine"]))
            sch_browser = st.selectbox("Browser", SUPPORTED_BROWSERS, index=SUPPORTED_BROWSERS.index(st.session_state["bot_browser"]))
        with s2:
            frequency = st.selectbox("Frequency", ["daily", "weekly", "monthly", "cron", "once"])
            run_time = st.text_input("Run Time (UTC HH:MM)", value="09:00")
            weekdays = st.text_input("Weekdays (mon,tue,...)", value="mon,fri")
        with s3:
            cron_expr = st.text_input("Cron Expression", value="0 9 * * 1-5")
            email_to = st.text_input("Report Email (optional)")
            target_url = st.text_input("Target URL", value=st.session_state["bot_url"])
        submit = st.form_submit_button("Create Schedule", type="primary")
        if submit:
            if not has_cases:
                st.error("Cannot create schedule without test cases.")
            else:
                ok, msg = store.create_schedule(
                    user_id=int(current_user["id"]),
                    name=name,
                    engine=sch_engine.lower(),
                    browser=sch_browser,
                    target_url=target_url,
                    test_cases=df_to_cases(df),
                    frequency=frequency,
                    run_time=run_time,
                    weekdays=weekdays,
                    cron_expr=cron_expr,
                    email_to=email_to,
                    is_active=True,
                )
                if ok:
                    st.success(msg)
                    log_event(store, user=current_user, event_type="schedule.created", message=f"Schedule created: {name}")
                    st.rerun()
                else:
                    st.error(msg)

    st.markdown("### Existing Schedules")
    schedules = store.list_schedules(user_id=int(current_user["id"]))
    if not schedules:
        st.info("No schedules yet.")
    else:
        table = pd.DataFrame(schedules)
        if "test_cases" in table.columns:
            table["test_cases"] = table["test_cases"].apply(lambda x: len(x) if isinstance(x, list) else 0)
            table = table.rename(columns={"test_cases": "test_case_count"})
        st.dataframe(table, use_container_width=True, height=250)

        sid = st.number_input("Schedule ID", min_value=1, value=int(schedules[0]["id"]), step=1)
        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("Run Schedule Now", use_container_width=True):
                selected = next((s for s in schedules if int(s["id"]) == int(sid)), None)
                if not selected:
                    st.error("Schedule not found.")
                else:
                    with st.spinner("Running scheduled job..."):
                        ok, msg = run_scheduled_job(
                            schedule=selected,
                            security=security,
                            store=store,
                            engine=engine,
                            actor=current_user,
                        )
                    if ok:
                        st.success(msg)
                        log_event(store, user=current_user, event_type="schedule.run_now", message=f"Schedule {sid} run manually")
                        st.rerun()
                    else:
                        st.error(msg)
        with c2:
            if st.button("Pause/Resume", use_container_width=True):
                selected = next((s for s in schedules if int(s["id"]) == int(sid)), None)
                if selected:
                    ok, msg = store.update_schedule(int(sid), is_active=not bool(selected.get("is_active")))
                    st.success(msg) if ok else st.error(msg)
                    st.rerun()
        with c3:
            if st.button("Delete Schedule", use_container_width=True):
                ok, msg = store.delete_schedule(int(sid))
                st.success(msg) if ok else st.error(msg)
                st.rerun()

    if st.button("Run All Due Schedules Now", use_container_width=True):
        due = store.get_due_schedules()
        if not due:
            st.info("No due schedules.")
        else:
            done = 0
            for item in due:
                ok, _ = run_scheduled_job(schedule=item, security=security, store=store, engine=engine, actor=current_user)
                if ok:
                    done += 1
            st.success(f"Executed {done}/{len(due)} due schedules.")


def render_settings(current_user: dict[str, Any], security: SecurityServiceV10, store: PlatformStore) -> None:
    st.markdown("### Profile and Security")
    st.caption(f"Logged in as: {current_user.get('email')}")
    st.caption(f"Role: {current_user.get('role')} | Access Expiry: {current_user.get('access_expires')}")

    with st.form("change_password_form"):
        current_pwd = st.text_input("Current Password", type="password")
        new_pwd = st.text_input("New Password", type="password")
        confirm_pwd = st.text_input("Confirm New Password", type="password")
        submit = st.form_submit_button("Change Password", type="primary")
        if submit:
            if new_pwd != confirm_pwd:
                st.error("New password and confirmation do not match.")
            else:
                ok, msg = security.change_password(
                    user_id=int(current_user["id"]),
                    current_password=current_pwd,
                    new_password=new_pwd,
                )
                if ok:
                    st.success(msg)
                    log_event(store, user=current_user, event_type="settings.password_changed", message="User changed password")
                else:
                    st.error(msg)

    st.markdown("### Runtime Preferences")
    st.session_state["bot_headless"] = st.toggle("Headless by default", value=bool(st.session_state.get("bot_headless", False)))
    st.markdown("### Session Persistence")
    if st.button("Forget Login on This Device", use_container_width=True):
        clear_session("user")
        st.success("Saved session removed for this device.")
    st.info("All sensitive operations are logged and protected with role checks.")


def main() -> None:
    init_state()
    pg, redis_url, jwt_secret = resolve_backend_config()
    security = get_security_service(pg, redis_url, jwt_secret)
    store = get_ops_store()
    engine = get_execution_engine()

    user = auth_gate(security, store)
    if not user:
        st.stop()

    hero(
        "CIPROO USER AUTOMATION BOT",
        f"Signed in as {user.get('email')} | Access expires: {user.get('access_expires')}",
    )
    with st.sidebar:
        st.markdown("### Session")
        st.caption(f"User: {user.get('email')}")
        st.caption(f"Role: {user.get('role')}")
        st.caption(f"Access Remaining: {access_remaining_text(user)}")
        if st.button("Logout", use_container_width=True):
            log_event(store, user=user, event_type="auth.logout", message="User logged out")
            st.session_state["bot_token"] = ""
            st.session_state["bot_user"] = None
            st.session_state["bot_auth_mode"] = "login"
            clear_session("user")
            st.rerun()

    tabs = st.tabs(
        [
            "Dashboard",
            "Test Creation",
            "Test Execution",
            "Automation Tools",
            "Reports",
            "Bug Reports",
            "Scheduling",
            "Settings",
        ]
    )

    renderers = [
        lambda: render_dashboard(user, security, store),
        lambda: render_test_creation(user, store),
        lambda: render_test_execution_enhanced(user, security, store, engine),
        lambda: render_automation_tools(user, security, store, engine),
        lambda: render_reports(user, security, store),
        lambda: render_bug_reports(user, store),
        lambda: render_scheduling(user, security, store, engine),
        lambda: render_settings(user, security, store),
    ]

    for tab, fn in zip(tabs, renderers):
        with tab:
            shell_open()
            try:
                fn()
            except Exception as exc:
                log_event(
                    store,
                    user=user,
                    event_type="ui.tab_error",
                    message=f"Handled UI exception: {exc}",
                    severity="ERROR",
                )
                st.error("A handled error occurred in this section. Please retry or contact admin.")
            shell_close()

    st.caption("Ciproo Platform | Enterprise QA Automation")


if __name__ == "__main__":
    main()
