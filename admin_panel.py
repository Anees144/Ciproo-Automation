from __future__ import annotations

import json
import os
import sys
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

if not os.getenv("CIPROO_DATA_DIR", "").strip():
    if getattr(sys, "frozen", False):
        _storage_base = Path(sys.executable).resolve().parent
    else:
        _storage_base = Path(__file__).resolve().parent
    _storage_root = _storage_base / "ciproo_data"
    os.environ.setdefault("CIPROO_DATA_DIR", str(_storage_root))
    os.environ.setdefault("CIPROO_SESSION_DIR", str(_storage_root / "sessions"))

from backend.platform_store import PlatformStore
from backend.security_v10 import (
    DEFAULT_ADMIN_EMAIL,
    DEFAULT_DB_URL,
    DEFAULT_JWT_SECRET,
    DEFAULT_REDIS_URL,
    SecurityServiceV10,
)
from backend.session_store import clear_session, load_session, save_session
from ui.design_system import apply_global_theme, hero, shell_close, shell_open


st.set_page_config(page_title="Ciproo Admin Panel", page_icon="A", layout="wide")
apply_global_theme()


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
        "admin_token": "",
        "admin_user": None,
        "admin_auth_mode": "login",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"none", "not set", "unlimited", "null"}:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


def fmt_dt(value: Any) -> str:
    parsed = parse_dt(value)
    if not parsed:
        text = str(value or "")
        return text if text else "Unlimited"
    return parsed.strftime("%Y-%m-%d %H:%M UTC")


def remaining_text(access_expires: Any) -> str:
    expiry = parse_dt(access_expires)
    if not expiry:
        return "Unlimited"
    delta = expiry - now_utc()
    if delta.total_seconds() <= 0:
        return "Expired"
    days = delta.days
    hours = int((delta.seconds % 86400) / 3600)
    if days > 0:
        return f"{days}d {hours}h"
    mins = int((delta.seconds % 3600) / 60)
    return f"{hours}h {mins}m"


def user_state(user: dict[str, Any]) -> str:
    role = str(user.get("role", "user"))
    approved = bool(user.get("is_approved"))
    if role == "blocked":
        return "blocked"
    if not approved:
        return "pending"
    expiry = parse_dt(user.get("access_expires"))
    if expiry and expiry <= now_utc():
        return "expired"
    return "active"


def users_dataframe(users: list[dict[str, Any]]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for u in users:
        state = user_state(u)
        rows.append(
            {
                "id": int(u.get("id", 0)),
                "email": str(u.get("email", "")),
                "role": str(u.get("role", "user")),
                "is_approved": bool(u.get("is_approved")),
                "status": state,
                "access_expires": fmt_dt(u.get("access_expires")),
                "remaining": remaining_text(u.get("access_expires")),
                "created_at": fmt_dt(u.get("created_at")),
                "last_login": fmt_dt(u.get("last_login")),
            }
        )
    return pd.DataFrame(rows)


def as_user_option(user: dict[str, Any]) -> str:
    return f"{int(user.get('id', 0))} | {str(user.get('email', ''))} | {str(user.get('role', 'user'))}"


def option_to_user_id(option_text: str) -> int:
    return int(str(option_text).split("|")[0].strip())


def duration_to_hours(unit: str, amount: int) -> int:
    safe = max(1, int(amount))
    u = unit.lower()
    if u == "hours":
        return safe
    if u == "days":
        return safe * 24
    if u == "months":
        return safe * 24 * 30
    return safe


def duration_to_days(unit: str, amount: int) -> int:
    safe = max(1, int(amount))
    u = unit.lower()
    if u == "hours":
        return max(1, int((safe + 23) / 24))
    if u == "months":
        return safe * 30
    if u == "days":
        return safe
    return safe


def build_custom_expiry(date_value: Any, time_value: Any) -> str:
    if isinstance(date_value, datetime):
        dt_value = date_value
    else:
        dt_value = datetime.combine(date_value, dtime.min)
    if isinstance(time_value, dtime):
        dt_value = dt_value.replace(hour=time_value.hour, minute=time_value.minute)
    dt_value = dt_value.replace(second=0, microsecond=0, tzinfo=timezone.utc)
    return dt_value.isoformat()


def subscription_widgets(prefix: str) -> tuple[str, int, str]:
    mode = st.selectbox(
        "Subscription Plan",
        ["Hours", "Days", "Months", "Custom Date", "Unlimited"],
        key=f"{prefix}_plan",
    )
    amount = 24
    expires_at = ""
    if mode in {"Hours", "Days", "Months"}:
        default_by_mode = {"Hours": 24, "Days": 1, "Months": 1}
        amount = st.number_input(
            f"{mode} Value",
            min_value=1,
            max_value=3650,
            value=int(default_by_mode[mode]),
            step=1,
            key=f"{prefix}_amount",
        )
    elif mode == "Custom Date":
        c1, c2 = st.columns(2)
        with c1:
            custom_date = st.date_input("Expiry Date (UTC)", value=(now_utc() + timedelta(days=1)).date(), key=f"{prefix}_date")
        with c2:
            custom_time = st.time_input("Expiry Time (UTC)", value=dtime(9, 0), step=60, key=f"{prefix}_time")
        expires_at = build_custom_expiry(custom_date, custom_time)
        st.caption(f"Will expire on: {fmt_dt(expires_at)}")
    else:
        expires_at = (now_utc() + timedelta(days=3650)).isoformat()
        st.caption("Unlimited is implemented as 10-year access.")
    return mode, int(amount), expires_at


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
    actor_email = str(user.get("email", "admin")) if user else "admin"
    actor_role = str(user.get("role", "admin")) if user else "admin"
    store.log_event(
        actor_user_id=actor_id,
        actor_email=actor_email,
        actor_role=actor_role,
        event_type=event_type,
        message=message,
        severity=severity,
        metadata=metadata or {},
    )


def apply_subscription(
    security: SecurityServiceV10,
    user_id: int,
    mode: str,
    amount: int,
    expires_at: str,
) -> tuple[bool, str]:
    if mode in {"Hours", "Days", "Months"}:
        hours = duration_to_hours(mode, int(amount))
        return security.set_user_access(int(user_id), hours=hours)
    return security.set_user_access_until(int(user_id), expires_at=expires_at)


def approve_with_subscription(
    security: SecurityServiceV10,
    *,
    user_id: int,
    role: str,
    mode: str,
    amount: int,
    expires_at: str,
) -> tuple[bool, str]:
    if mode == "Custom Date":
        expiry = parse_dt(expires_at)
        if not expiry:
            return False, "Invalid custom expiry"
        delta = expiry - now_utc()
        days = max(1, int(delta.total_seconds() / 86400))
    elif mode == "Unlimited":
        days = 3650
    else:
        days = duration_to_days(mode, int(amount))

    ok, msg = security.approve_user(int(user_id), days=max(1, int(days)), role=role)
    if not ok:
        return False, msg

    if mode in {"Hours", "Custom Date", "Unlimited", "Months"}:
        ok2, msg2 = apply_subscription(security, int(user_id), mode, amount, expires_at)
        if not ok2:
            return False, msg2
    return True, "User approved with subscription"


def auth_gate(security: SecurityServiceV10, store: PlatformStore) -> dict[str, Any] | None:
    if not st.session_state.get("admin_token"):
        saved = load_session("admin")
        if saved and saved.get("token"):
            st.session_state["admin_token"] = str(saved.get("token", ""))
            if isinstance(saved.get("user"), dict):
                st.session_state["admin_user"] = saved.get("user")

    token = st.session_state.get("admin_token", "")
    if token:
        ok, payload, _ = security.decode_token(token)
        if ok and payload:
            user = security.get_user_by_id(int(payload.get("user_id", 0)))
            if user and str(user.get("role", "user")) == "admin" and bool(user.get("is_approved")) and user_state(user) != "expired":
                st.session_state["admin_user"] = user
                save_session("admin", token, user)
                return user

        st.session_state["admin_token"] = ""
        st.session_state["admin_user"] = None
        clear_session("admin")

    hero("CIPROO ADMIN PANEL", "Platform management and governance")
    shell_open()
    st.markdown("<div class='ciproo-label'>Admin authentication required.</div>", unsafe_allow_html=True)

    email = st.text_input("Admin Email", value=os.getenv("CIPROO_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL), key="admin_login_email")
    password = st.text_input("Admin Password", type="password", key="admin_login_password")

    c1, c2 = st.columns([2, 1])
    with c1:
        if st.button("Login as Admin", type="primary", use_container_width=True):
            allowed, _ = security.check_rate_limit(f"admin-login:{email}", max_per_minute=40)
            if not allowed:
                st.error("Too many login attempts. Wait one minute.")
                log_event(store, user=None, event_type="auth.rate_limited", message=f"Admin login rate limited for {email}", severity="WARN")
            else:
                ok, user, msg = security.authenticate(email, password)
                if not ok or not user:
                    st.error(msg)
                    log_event(store, user=None, event_type="auth.login_failed", message=f"Admin login failed for {email}", severity="WARN")
                elif str(user.get("role", "user")) != "admin":
                    st.error("Only admin accounts can access this panel.")
                    log_event(store, user=user, event_type="auth.login_denied_role", message="Non-admin tried admin panel", severity="WARN")
                else:
                    tok_ok, token_or_msg = security.issue_token(int(user["id"]), "admin", days=14)
                    if tok_ok:
                        st.session_state["admin_token"] = token_or_msg
                        st.session_state["admin_user"] = user
                        save_session("admin", token_or_msg, user)
                        log_event(store, user=user, event_type="auth.login_success", message="Admin logged in")
                        st.rerun()
                    else:
                        st.error(token_or_msg)
    with c2:
        st.caption("Default bootstrap admin is created automatically.")

    shell_close()
    return None

def render_dashboard(
    current_admin: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
) -> None:
    users = security.list_users()
    pending = security.list_pending_requests()
    runs = security.list_test_runs(limit=2000)
    schedules = store.list_schedules()
    logs = store.list_logs(limit=2000)
    bugs = store.list_bug_reports(limit=1000)

    users_df = users_dataframe(users)
    status_counts = users_df["status"].value_counts().to_dict() if not users_df.empty else {}
    total_users = len(users)
    active_users = int(status_counts.get("active", 0))
    blocked_users = int(status_counts.get("blocked", 0))
    expired_users = int(status_counts.get("expired", 0))
    pending_count = len(pending)

    active_schedules = sum(1 for s in schedules if bool(s.get("is_active")))
    due_schedules = 0
    now = now_utc()
    for schedule in schedules:
        if not bool(schedule.get("is_active")):
            continue
        next_run = parse_dt(schedule.get("next_run_at"))
        if next_run and next_run <= now:
            due_schedules += 1

    open_bugs = sum(1 for b in bugs if str(b.get("status", "")).lower() in {"open", "in_progress"})

    row1 = st.columns(5)
    row1[0].metric("Total Users", total_users)
    row1[1].metric("Pending Requests", pending_count)
    row1[2].metric("Active Users", active_users)
    row1[3].metric("Blocked Users", blocked_users)
    row1[4].metric("Expired Subscriptions", expired_users)

    row2 = st.columns(5)
    row2[0].metric("Test Executions", len(runs))
    row2[1].metric("Active Schedules", active_schedules)
    row2[2].metric("Due Schedules", due_schedules)
    row2[3].metric("Open Bugs", open_bugs)
    row2[4].metric("Audit Events", len(logs))

    backend = security.backend_status()
    st.caption(f"Database: {backend.db_message}")
    st.caption(f"Redis: {backend.redis_message}")

    if not users_df.empty:
        c1, c2 = st.columns(2)
        with c1:
            role_fig = px.pie(users_df, names="role", title="User Role Distribution", hole=0.55)
            st.plotly_chart(role_fig, use_container_width=True)
        with c2:
            status_fig = px.pie(
                users_df,
                names="status",
                title="Subscription and Approval State",
                hole=0.55,
                color="status",
                color_discrete_map={
                    "active": "#10b981",
                    "pending": "#f59e0b",
                    "blocked": "#ef4444",
                    "expired": "#f97316",
                },
            )
            st.plotly_chart(status_fig, use_container_width=True)

        created = users_df.copy()
        created["created_dt"] = pd.to_datetime(created["created_at"], errors="coerce", utc=True)
        created = created.dropna(subset=["created_dt"])
        if not created.empty:
            trend = created.groupby(created["created_dt"].dt.date).size().reset_index(name="users")
            trend.columns = ["date", "users"]
            c3, c4 = st.columns(2)
            with c3:
                created_fig = px.area(trend, x="date", y="users", title="User Registrations Trend")
                st.plotly_chart(created_fig, use_container_width=True)
            with c4:
                exp_df = users_df.copy()
                exp_df["expiry_dt"] = pd.to_datetime(exp_df["access_expires"], errors="coerce", utc=True)
                exp_df = exp_df.dropna(subset=["expiry_dt"]).sort_values("expiry_dt").head(20)
                if not exp_df.empty:
                    exp_fig = px.bar(
                        exp_df,
                        x="email",
                        y="expiry_dt",
                        color="status",
                        title="Next 20 Subscription Expiries",
                    )
                    exp_fig.update_layout(xaxis_title="User", yaxis_title="Expiry")
                    st.plotly_chart(exp_fig, use_container_width=True)
                else:
                    st.info("No finite subscription expiries found.")

    if runs:
        runs_df = pd.DataFrame(runs)
        runs_df["created_at"] = pd.to_datetime(runs_df.get("created_at"), errors="coerce", utc=True)
        c1, c2 = st.columns(2)
        with c1:
            engine_fig = px.histogram(runs_df, x="framework", color="status", barmode="group", title="Executions by Engine")
            st.plotly_chart(engine_fig, use_container_width=True)
        with c2:
            trend = runs_df.dropna(subset=["created_at"]).groupby(runs_df["created_at"].dt.date).size().reset_index(name="runs")
            if not trend.empty:
                trend.columns = ["date", "runs"]
                run_fig = px.line(trend, x="date", y="runs", title="Execution Volume Trend")
                st.plotly_chart(run_fig, use_container_width=True)

    if logs:
        logs_df = pd.DataFrame(logs)
        c1, c2 = st.columns(2)
        with c1:
            sev_fig = px.histogram(logs_df, x="severity", title="Audit Severity Distribution", color="severity")
            st.plotly_chart(sev_fig, use_container_width=True)
        with c2:
            top_events = logs_df.groupby("event_type").size().reset_index(name="count").sort_values("count", ascending=False).head(12)
            evt_fig = px.bar(top_events, x="event_type", y="count", title="Top Audit Event Types")
            st.plotly_chart(evt_fig, use_container_width=True)

    log_event(store, user=current_admin, event_type="admin.dashboard_viewed", message="Admin viewed dashboard")


def render_user_management(
    current_admin: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
) -> None:
    users = security.list_users()
    pending = security.list_pending_requests()
    users_df = users_dataframe(users)

    st.markdown("### Pending Signup Requests")
    if pending:
        pending_df = pd.DataFrame(pending)
        st.dataframe(pending_df, use_container_width=True, height=220)

        options = [as_user_option(u) for u in pending]
        picked = st.selectbox("Pending User", options, key="pending_pick")
        picked_id = option_to_user_id(picked)
        assign_role = st.selectbox("Assign Role on Approval", ["user", "admin"], key="pending_role")
        mode, amount, expires_at = subscription_widgets("pending_approval")

        c1, c2, c3 = st.columns(3)
        with c1:
            if st.button("Approve Request", type="primary", use_container_width=True):
                ok, msg = approve_with_subscription(
                    security,
                    user_id=picked_id,
                    role=assign_role,
                    mode=mode,
                    amount=int(amount),
                    expires_at=expires_at,
                )
                if ok:
                    st.success(msg)
                    log_event(
                        store,
                        user=current_admin,
                        event_type="admin.user_approved",
                        message=f"Approved user {picked_id}",
                        metadata={"role": assign_role, "mode": mode, "amount": int(amount)},
                    )
                    st.rerun()
                else:
                    st.error(msg)
        with c2:
            if st.button("Decline Request", use_container_width=True):
                ok, msg = security.delete_user(int(picked_id))
                if ok:
                    st.success("Request declined and removed.")
                    log_event(store, user=current_admin, event_type="admin.user_declined", message=f"Declined user {picked_id}")
                    st.rerun()
                else:
                    st.error(msg)
        with c3:
            if st.button("Block Request", use_container_width=True):
                ok, msg = security.block_user(int(picked_id))
                if ok:
                    st.success(msg)
                    log_event(store, user=current_admin, event_type="admin.user_blocked", message=f"Blocked user {picked_id}")
                    st.rerun()
                else:
                    st.error(msg)
    else:
        st.info("No pending signup requests.")

    st.markdown("### All Users")
    if users_df.empty:
        st.info("No users found.")
        return

    fc1, fc2, fc3 = st.columns(3)
    with fc1:
        search = st.text_input("Search by Email", key="users_search")
    with fc2:
        role_filter = st.selectbox("Role Filter", ["all", "admin", "user", "blocked"], key="users_role_filter")
    with fc3:
        status_filter = st.selectbox("Status Filter", ["all", "active", "pending", "blocked", "expired"], key="users_status_filter")

    filtered = users_df.copy()
    if search.strip():
        filtered = filtered[filtered["email"].str.contains(search.strip(), case=False, na=False)]
    if role_filter != "all":
        filtered = filtered[filtered["role"] == role_filter]
    if status_filter != "all":
        filtered = filtered[filtered["status"] == status_filter]

    st.dataframe(filtered, use_container_width=True, height=300)

    if filtered.empty:
        st.info("No users match current filters.")
        return

    current_admin_id = int(current_admin.get("id", 0))
    selectable_users = [u for u in users if int(u.get("id", 0)) in set(filtered["id"].astype(int).tolist())]
    picked = st.selectbox("Select User for Action", [as_user_option(u) for u in selectable_users], key="manage_pick")
    selected_id = option_to_user_id(picked)
    selected_user = next((u for u in users if int(u.get("id", 0)) == selected_id), None)
    if not selected_user:
        st.warning("Selected user no longer exists.")
        return

    st.caption(
        f"Selected: {selected_user.get('email')} | role={selected_user.get('role')} | "
        f"approved={selected_user.get('is_approved')} | expires={fmt_dt(selected_user.get('access_expires'))}"
    )

    action_tabs = st.tabs(["Subscription", "Role & Access", "Password Reset"])

    with action_tabs[0]:
        mode, amount, expires_at = subscription_widgets(f"user_sub_{selected_id}")
        if st.button("Apply Subscription", type="primary", use_container_width=True, key=f"apply_sub_{selected_id}"):
            role = str(selected_user.get("role", "user"))
            if role == "blocked":
                st.error("Unblock the user before assigning subscription.")
            else:
                if not bool(selected_user.get("is_approved")):
                    safe_role = role if role in {"user", "admin"} else "user"
                    ok_approve, msg_approve = security.approve_user(int(selected_id), days=1, role=safe_role)
                    if not ok_approve:
                        st.error(msg_approve)
                        return
                ok, msg = apply_subscription(security, int(selected_id), mode, int(amount), expires_at)
                if ok:
                    st.success(msg)
                    log_event(
                        store,
                        user=current_admin,
                        event_type="admin.subscription_updated",
                        message=f"Subscription updated for {selected_id}",
                        metadata={"mode": mode, "amount": int(amount), "expires_at": expires_at},
                    )
                    st.rerun()
                else:
                    st.error(msg)

    with action_tabs[1]:
        c1, c2 = st.columns(2)
        with c1:
            role_target = st.selectbox("Role", ["user", "admin", "blocked"], key=f"role_target_{selected_id}")
            if st.button("Update Role", use_container_width=True, key=f"update_role_{selected_id}"):
                ok, msg = security.update_user_role(int(selected_id), role=role_target)
                if ok:
                    st.success(msg)
                    log_event(store, user=current_admin, event_type="admin.role_updated", message=f"Role for {selected_id} -> {role_target}")
                    st.rerun()
                else:
                    st.error(msg)

            if st.button("Revoke Access", use_container_width=True, key=f"revoke_user_{selected_id}"):
                ok, msg = security.revoke_user(int(selected_id))
                if ok:
                    st.success(msg)
                    log_event(store, user=current_admin, event_type="admin.access_revoked", message=f"Revoked user {selected_id}")
                    st.rerun()
                else:
                    st.error(msg)

        with c2:
            unblock_role = st.selectbox("Unblock As", ["user", "admin"], key=f"unblock_role_{selected_id}")
            if st.button("Block User", use_container_width=True, key=f"block_user_{selected_id}"):
                if selected_id == current_admin_id:
                    st.error("You cannot block your own account.")
                else:
                    ok, msg = security.block_user(int(selected_id))
                    if ok:
                        st.success(msg)
                        log_event(store, user=current_admin, event_type="admin.user_blocked", message=f"Blocked user {selected_id}")
                        st.rerun()
                    else:
                        st.error(msg)

            if st.button("Unblock User", use_container_width=True, key=f"unblock_user_{selected_id}"):
                ok, msg = security.unblock_user(int(selected_id), role=unblock_role)
                if ok:
                    st.success(msg)
                    log_event(store, user=current_admin, event_type="admin.user_unblocked", message=f"Unblocked user {selected_id}")
                    st.rerun()
                else:
                    st.error(msg)

            if st.button("Delete User", use_container_width=True, key=f"delete_user_{selected_id}"):
                if selected_id == current_admin_id:
                    st.error("You cannot delete your own admin account.")
                else:
                    ok, msg = security.delete_user(int(selected_id))
                    if ok:
                        st.success(msg)
                        log_event(store, user=current_admin, event_type="admin.user_deleted", message=f"Deleted user {selected_id}", severity="WARN")
                        st.rerun()
                    else:
                        st.error(msg)

    with action_tabs[2]:
        new_pwd = st.text_input("New Password", type="password", key=f"new_pwd_{selected_id}")
        if st.button("Reset Password", type="primary", use_container_width=True, key=f"reset_pwd_{selected_id}"):
            ok, msg = security.change_password(
                user_id=int(selected_id),
                current_password="",
                new_password=new_pwd,
                admin_override=True,
            )
            if ok:
                st.success(msg)
                log_event(store, user=current_admin, event_type="admin.password_reset", message=f"Password reset for {selected_id}", severity="WARN")
            else:
                st.error(msg)

    st.markdown("### Add New User / Admin")
    with st.form("add_user_form"):
        ac1, ac2 = st.columns(2)
        with ac1:
            new_email = st.text_input("Email")
            new_password = st.text_input("Password", type="password")
        with ac2:
            new_role = st.selectbox("Role", ["user", "admin"])
            auto_approve = st.checkbox("Approve Immediately", value=True)

        mode = st.selectbox("Initial Subscription", ["Hours", "Days", "Months", "Custom Date", "Unlimited"])
        amount = 24
        expires_at = ""
        if mode in {"Hours", "Days", "Months"}:
            amount = st.number_input("Initial Duration", min_value=1, max_value=3650, value=24, step=1)
        elif mode == "Custom Date":
            dc1, dc2 = st.columns(2)
            with dc1:
                d = st.date_input("Custom Expiry Date", value=(now_utc() + timedelta(days=1)).date())
            with dc2:
                t = st.time_input("Custom Expiry Time", value=dtime(9, 0), step=60)
            expires_at = build_custom_expiry(d, t)
        else:
            expires_at = (now_utc() + timedelta(days=3650)).isoformat()

        submitted = st.form_submit_button("Create Account", type="primary")
        if submitted:
            hours_for_create = duration_to_hours(mode, int(amount)) if mode in {"Hours", "Days", "Months"} else 24 * 30
            ok, msg = security.create_user(
                email=new_email,
                password=new_password,
                role=new_role,
                approve=bool(auto_approve),
                hours=int(hours_for_create),
            )
            if ok:
                created = next((u for u in security.list_users() if str(u.get("email", "")).lower() == new_email.strip().lower()), None)
                if created and auto_approve and mode in {"Custom Date", "Unlimited"}:
                    apply_subscription(security, int(created["id"]), mode, int(amount), expires_at)
                st.success(msg)
                log_event(
                    store,
                    user=current_admin,
                    event_type="admin.user_created",
                    message=f"Created {new_role} account for {new_email}",
                    metadata={"approve": bool(auto_approve), "mode": mode, "amount": int(amount)},
                )
                st.rerun()
            else:
                st.error(msg)

def render_license_management(
    current_admin: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
) -> None:
    users = security.list_users()
    users_df = users_dataframe(users)
    if users_df.empty:
        st.info("No users available.")
        return

    non_blocked = users_df[users_df["role"] != "blocked"].copy()

    expiring_soon_ids: list[int] = []
    expired_ids: list[int] = []
    for _, row in non_blocked.iterrows():
        uid = int(row["id"])
        match = next((u for u in users if int(u.get("id", 0)) == uid), None)
        if not match:
            continue
        expiry = parse_dt(match.get("access_expires"))
        if not expiry:
            continue
        remaining = (expiry - now_utc()).total_seconds()
        if remaining <= 0:
            expired_ids.append(uid)
        elif remaining <= 72 * 3600:
            expiring_soon_ids.append(uid)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Licenses Active", int((users_df["status"] == "active").sum()))
    m2.metric("Expiring in 72h", len(expiring_soon_ids))
    m3.metric("Expired", len(expired_ids))
    m4.metric("Unlimited", int((users_df["remaining"] == "Unlimited").sum()))

    c1, c2 = st.columns(2)
    with c1:
        plan_fig = px.histogram(users_df, x="status", color="status", title="License State Breakdown")
        st.plotly_chart(plan_fig, use_container_width=True)
    with c2:
        role_fig = px.histogram(users_df, x="role", color="status", barmode="group", title="License State by Role")
        st.plotly_chart(role_fig, use_container_width=True)

    st.markdown("### Quick License Action")
    options = [as_user_option(u) for u in users if str(u.get("role", "")) != "blocked"]
    if not options:
        st.info("No unblocked users found.")
        return

    selected = st.selectbox("User", options, key="lic_user_pick")
    selected_id = option_to_user_id(selected)

    mode, amount, expires_at = subscription_widgets("license_mgr")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("Grant / Extend", type="primary", use_container_width=True):
            selected_user = next((u for u in users if int(u.get("id", 0)) == int(selected_id)), None)
            if not selected_user:
                st.error("User not found.")
            else:
                role = str(selected_user.get("role", "user"))
                if role == "blocked":
                    st.error("Cannot grant license to blocked user.")
                else:
                    if not bool(selected_user.get("is_approved")):
                        role_on_approve = role if role in {"user", "admin"} else "user"
                        ok_approve, msg_approve = security.approve_user(int(selected_id), days=1, role=role_on_approve)
                        if not ok_approve:
                            st.error(msg_approve)
                            return
                    ok, msg = apply_subscription(security, int(selected_id), mode, int(amount), expires_at)
                    if ok:
                        st.success(msg)
                        log_event(
                            store,
                            user=current_admin,
                            event_type="admin.license_updated",
                            message=f"License updated for {selected_id}",
                            metadata={"mode": mode, "amount": int(amount), "expires_at": expires_at},
                        )
                        st.rerun()
                    else:
                        st.error(msg)
    with c2:
        if st.button("Bulk Extend Expiring Users by 24h", use_container_width=True):
            if not expiring_soon_ids:
                st.info("No users are expiring in the next 72 hours.")
            else:
                updated = 0
                for uid in expiring_soon_ids:
                    ok, _ = security.set_user_access(int(uid), hours=24)
                    if ok:
                        updated += 1
                st.success(f"Extended {updated}/{len(expiring_soon_ids)} users by 24 hours.")
                log_event(
                    store,
                    user=current_admin,
                    event_type="admin.license_bulk_extend",
                    message="Bulk extended expiring users",
                    metadata={"updated": updated, "total": len(expiring_soon_ids)},
                )
                st.rerun()

    st.markdown("### License Inventory")
    st.dataframe(users_df[["id", "email", "role", "status", "access_expires", "remaining", "last_login"]], use_container_width=True, height=320)


def render_system_monitoring(
    current_admin: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
) -> None:
    runs = security.list_test_runs(limit=1200)
    schedules = store.list_schedules()
    logs = store.list_logs(limit=1200)
    bugs = store.list_bug_reports(limit=800)
    backend = security.backend_status()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Runs", len(runs))
    m2.metric("Total Schedules", len(schedules))
    m3.metric("Audit Events", len(logs))
    m4.metric("Bug Reports", len(bugs))

    st.caption(f"DB Health: {'OK' if backend.db_connected else 'DOWN'} | {backend.db_message}")
    st.caption(f"Redis Health: {'OK' if backend.redis_connected else 'DEGRADED'} | {backend.redis_message}")

    if runs:
        runs_df = pd.DataFrame(runs)
        runs_df["created_at"] = pd.to_datetime(runs_df.get("created_at"), errors="coerce", utc=True)
        c1, c2 = st.columns(2)
        with c1:
            status_fig = px.histogram(runs_df, x="status", color="framework", title="Execution Status Overview")
            st.plotly_chart(status_fig, use_container_width=True)
        with c2:
            if "failed" in runs_df.columns:
                fail_fig = px.box(runs_df, x="framework", y="failed", title="Failures by Engine")
                st.plotly_chart(fail_fig, use_container_width=True)

        st.markdown("#### Recent Test Executions")
        st.dataframe(runs_df.head(80), use_container_width=True, height=260)

    if schedules:
        sch_df = pd.DataFrame(schedules)
        st.markdown("#### Schedule Queue")
        st.dataframe(sch_df[["id", "user_id", "name", "engine", "browser", "is_active", "next_run_at", "last_status"]], use_container_width=True, height=240)

    if bugs:
        bugs_df = pd.DataFrame(bugs)
        c1, c2 = st.columns(2)
        with c1:
            bug_fig = px.histogram(bugs_df, x="status", color="status", title="Bug Status Distribution")
            st.plotly_chart(bug_fig, use_container_width=True)
        with c2:
            by_user = bugs_df.groupby("user_id").size().reset_index(name="count")
            if not by_user.empty:
                by_user["user_id"] = by_user["user_id"].fillna(-1)
                user_fig = px.bar(by_user, x="user_id", y="count", title="Bugs by User")
                st.plotly_chart(user_fig, use_container_width=True)

    log_event(store, user=current_admin, event_type="admin.monitoring_viewed", message="Admin viewed monitoring")


def render_logs(
    current_admin: dict[str, Any],
    store: PlatformStore,
) -> None:
    raw_logs = store.list_logs(limit=2000)
    event_options = sorted({str(item.get("event_type", "")) for item in raw_logs if item.get("event_type")})

    f1, f2, f3, f4 = st.columns(4)
    with f1:
        severity = st.selectbox("Severity", ["", "INFO", "WARN", "ERROR"], key="logs_severity")
    with f2:
        event_type = st.selectbox("Event Type", [""] + event_options, key="logs_event_type")
    with f3:
        limit = st.slider("Limit", min_value=50, max_value=2000, value=400, step=50, key="logs_limit")
    with f4:
        search = st.text_input("Search", key="logs_search")

    logs = store.list_logs(limit=int(limit), severity=severity, event_type=event_type, search=search)
    if not logs:
        st.info("No logs found for current filters.")
        return

    logs_df = pd.DataFrame(logs)
    logs_df["created_at"] = pd.to_datetime(logs_df.get("created_at"), errors="coerce", utc=True)

    c1, c2 = st.columns(2)
    with c1:
        sev_fig = px.histogram(logs_df, x="severity", color="severity", title="Severity Mix")
        st.plotly_chart(sev_fig, use_container_width=True)
    with c2:
        event_fig_data = logs_df.groupby("event_type").size().reset_index(name="count").sort_values("count", ascending=False).head(15)
        event_fig = px.bar(event_fig_data, x="event_type", y="count", title="Top Event Types")
        st.plotly_chart(event_fig, use_container_width=True)

    st.dataframe(logs_df[["created_at", "actor_email", "actor_role", "event_type", "severity", "message"]], use_container_width=True, height=320)

    csv_data = logs_df.to_csv(index=False).encode("utf-8")
    json_data = json.dumps(logs, ensure_ascii=True, indent=2)
    d1, d2 = st.columns(2)
    d1.download_button("Download Logs CSV", csv_data, file_name="ciproo_audit_logs.csv", mime="text/csv", use_container_width=True)
    d2.download_button("Download Logs JSON", json_data, file_name="ciproo_audit_logs.json", mime="application/json", use_container_width=True)

    log_event(store, user=current_admin, event_type="admin.logs_viewed", message="Admin viewed logs")


def render_settings(
    current_admin: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
) -> None:
    st.markdown("### Admin Account")
    st.caption(f"Logged in as: {current_admin.get('email')}")
    st.caption(f"Role: {current_admin.get('role')}")

    with st.form("admin_change_password"):
        old_pwd = st.text_input("Current Password", type="password")
        new_pwd = st.text_input("New Password", type="password")
        confirm_pwd = st.text_input("Confirm New Password", type="password")
        submitted = st.form_submit_button("Change Password", type="primary")
        if submitted:
            if new_pwd != confirm_pwd:
                st.error("New password and confirmation do not match.")
            else:
                ok, msg = security.change_password(
                    user_id=int(current_admin["id"]),
                    current_password=old_pwd,
                    new_password=new_pwd,
                    admin_override=False,
                )
                if ok:
                    st.success(msg)
                    log_event(store, user=current_admin, event_type="admin.password_changed", message="Admin changed own password", severity="WARN")
                else:
                    st.error(msg)

    st.markdown("### Session Controls")
    if st.button("Clear Remembered Admin Session", use_container_width=True):
        clear_session("admin")
        st.session_state["admin_token"] = ""
        st.session_state["admin_user"] = None
        st.success("Session cleared on this device.")
        st.rerun()


def main() -> None:
    init_state()
    pg, redis_url, jwt_secret = resolve_backend_config()
    security = get_security_service(pg, redis_url, jwt_secret)
    store = get_ops_store()

    admin = auth_gate(security, store)
    if not admin:
        st.stop()

    hero(
        "CIPROO ADMIN CONTROL CENTER",
        f"Logged in as {admin.get('email')}",
    )

    with st.sidebar:
        st.markdown("### Session")
        st.caption(f"Admin: {admin.get('email')}")
        st.caption(f"Role: {admin.get('role')}")
        st.caption(f"Access: {fmt_dt(admin.get('access_expires'))}")
        if st.button("Logout", use_container_width=True):
            log_event(store, user=admin, event_type="auth.logout", message="Admin logged out")
            st.session_state["admin_token"] = ""
            st.session_state["admin_user"] = None
            st.session_state["admin_auth_mode"] = "login"
            clear_session("admin")
            st.rerun()

    tabs = st.tabs(
        [
            "Dashboard",
            "User Management",
            "License Management",
            "System Monitoring",
            "Logs",
            "Settings",
        ]
    )

    renderers = [
        lambda: render_dashboard(admin, security, store),
        lambda: render_user_management(admin, security, store),
        lambda: render_license_management(admin, security, store),
        lambda: render_system_monitoring(admin, security, store),
        lambda: render_logs(admin, store),
        lambda: render_settings(admin, security, store),
    ]

    for tab, fn in zip(tabs, renderers):
        with tab:
            shell_open()
            try:
                fn()
            except Exception as exc:
                log_event(
                    store,
                    user=admin,
                    event_type="ui.tab_error",
                    message=f"Handled admin UI exception: {exc}",
                    severity="ERROR",
                )
                st.error("A handled error occurred in this section. Please retry.")
            shell_close()

    st.caption("Ciproo Platform | Administrative Governance")


if __name__ == "__main__":
    main()
