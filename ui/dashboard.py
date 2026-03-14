from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import streamlit as st

from core.ai_generator import AdvancedTestGenerator
from core.analytics_engine import AIAnalyticsEngine
from core.multi_framework import MultiFrameworkGenerator
from core.smart_executor import ExecutionResult, ProductionExecutor
from ui.live_browser import LiveBrowserDashboard


def _summary_from_junit(xml_path: Path | None) -> dict:
    summary = {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0, "pass_rate": 0.0}
    if not xml_path or not xml_path.exists():
        return summary

    root = ET.parse(xml_path).getroot()
    total = 0
    failed = 0
    errors = 0
    skipped = 0
    for testcase in root.iter("testcase"):
        total += 1
        if testcase.find("failure") is not None:
            failed += 1
        elif testcase.find("error") is not None:
            errors += 1
        elif testcase.find("skipped") is not None:
            skipped += 1
    passed = total - failed - errors - skipped
    summary.update(
        {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "skipped": skipped,
            "pass_rate": (passed / total * 100.0) if total else 0.0,
        }
    )
    return summary


def _run_suite(
    suite_path: Path,
    framework: str,
    website_url: str,
    browser: str,
    headless: bool,
    retries: int,
    workers: int,
    debug_delay: float,
) -> ExecutionResult:
    executor = ProductionExecutor(
        max_retries=retries,
        retry_delay=(1, 2, 5),
        parallel_workers=workers,
    )
    env = {
        "BASE_URL": website_url,
        "BROWSER": browser.lower(),
        "HEADLESS": str(headless).lower(),
        "RETRY_ATTEMPTS": str(retries),
        "DEBUG_DELAY": str(debug_delay),
        "HOLD_OPEN_SECONDS": "30",
    }
    return executor.execute_single(suite_path=suite_path, framework=framework, env=env)


def main() -> None:
    st.set_page_config(
        page_title="HackerAI Web Automation Engine v2.0",
        page_icon="H",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.markdown(
        """
<style>
.main-header { font-size: 2.4rem; font-weight: 800; color: #0e3b66; margin-bottom: 0.5rem; }
.subhead { color: #355f8a; margin-bottom: 1rem; }
</style>
""",
        unsafe_allow_html=True,
    )

    if "artifacts_root" not in st.session_state:
        st.session_state.artifacts_root = Path(tempfile.mkdtemp(prefix="automation_v2_"))
    if "generated_suite_path" not in st.session_state:
        st.session_state.generated_suite_path = None
    if "generated_code" not in st.session_state:
        st.session_state.generated_code = ""
    if "execution_result" not in st.session_state:
        st.session_state.execution_result = None
    if "parsed_cases_count" not in st.session_state:
        st.session_state.parsed_cases_count = 0

    st.markdown('<div class="main-header">HACKERAI Web Automation Engine v2.0</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="subhead">5-layer flow: UI → NL2Code → Multi-Framework → Smart Executor → AI Analytics</div>',
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.header("Execution Config")
        framework = st.selectbox("Framework", ["selenium", "playwright", "cypress"], index=0)
        browser = st.selectbox("Browser", ["chrome", "firefox", "edge"], index=0)
        headless = st.checkbox("Headless Mode", value=False)
        auto_run = st.checkbox("Auto-run after Generate", value=True)
        retries = st.slider("Retries", 1, 5, 3)
        workers = st.slider("Parallel Workers", 1, 10, 5)
        debug_delay = st.slider("Step Debug Delay (s)", 0.0, 2.0, 0.2, 0.1)
        if st.button("Reset Session"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()

    col1, col2 = st.columns(2)
    with col1:
        uploaded = st.file_uploader("Upload Test Cases (.xlsx)", type=["xlsx"])
        if uploaded is not None:
            df_preview = pd.read_excel(uploaded)
            st.dataframe(df_preview, use_container_width=True)
    with col2:
        website_url = st.text_input(
            "Website URL",
            placeholder="https://demoqa.com/automation-practice-form",
        )
        if st.button("Generate Test Suite", type="primary", disabled=uploaded is None or not website_url.strip()):
            uploaded.seek(0)
            df = pd.read_excel(uploaded)
            parser = AdvancedTestGenerator(website_url)
            parsed_cases = parser.parse_test_cases(df)
            st.session_state.parsed_cases_count = len(parsed_cases)

            generator = MultiFrameworkGenerator()
            out_dir = st.session_state.artifacts_root / "generated"
            generated = generator.generate(
                test_cases=parsed_cases,
                framework=framework,
                website_url=website_url,
                output_dir=out_dir,
            )
            st.session_state.generated_suite_path = str(generated.file_path)
            st.session_state.generated_code = generated.code
            st.success(f"Generated {framework} suite: {generated.file_path}")

            if auto_run and framework == "selenium":
                with st.spinner("Running generated suite..."):
                    run_result = _run_suite(
                        suite_path=generated.file_path,
                        framework=framework,
                        website_url=website_url,
                        browser=browser,
                        headless=headless,
                        retries=retries,
                        workers=workers,
                        debug_delay=debug_delay,
                    )
                st.session_state.execution_result = run_result
                st.rerun()

    if st.session_state.generated_suite_path:
        st.subheader("Generated Code")
        st.code(st.session_state.generated_code, language="python")
        st.download_button(
            "Download Generated Suite",
            data=st.session_state.generated_code,
            file_name=Path(st.session_state.generated_suite_path).name,
            mime="text/plain",
        )

        if framework != "selenium":
            st.info(
                f"Framework '{framework}' generation is supported. Runtime execution in this app is currently Selenium-only."
            )

        if framework == "selenium" and st.button("Run Generated Suite", use_container_width=True):
            with st.spinner("Executing tests..."):
                run_result = _run_suite(
                    suite_path=Path(st.session_state.generated_suite_path),
                    framework=framework,
                    website_url=website_url,
                    browser=browser,
                    headless=headless,
                    retries=retries,
                    workers=workers,
                    debug_delay=debug_delay,
                )
            st.session_state.execution_result = run_result
            st.rerun()

    run_result: ExecutionResult | None = st.session_state.execution_result
    if run_result:
        st.subheader("Execution Dashboard")
        stream_url = LiveBrowserDashboard.stream_browser(run_result.results_dir.name)
        st.caption(f"Live session channel: {stream_url}")

        summary = _summary_from_junit(run_result.junit_xml)
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total", summary["total"])
        m2.metric("Passed", summary["passed"])
        m3.metric("Failed", summary["failed"])
        m4.metric("Errors", summary["errors"])
        m5.metric("Pass Rate", f"{summary['pass_rate']:.1f}%")

        screenshots_dir = run_result.results_dir / "screenshots"
        screenshot_count = len(list(screenshots_dir.glob("*.png"))) if screenshots_dir.exists() else 0
        st.write(f"Parsed test cases: **{st.session_state.parsed_cases_count}**")
        st.write(f"Screenshots captured: **{screenshot_count}**")
        st.write(f"Results directory: `{run_result.results_dir}`")

        analytics = AIAnalyticsEngine().analyze_failures(
            junit_xml=run_result.junit_xml,
            stderr_log=run_result.stderr_log,
        )
        with st.expander("AI Analytics + Auto-Remediation"):
            st.json(analytics.summary)
            if analytics.root_causes:
                st.markdown("**Root Causes**")
                for item in analytics.root_causes:
                    st.write(f"- `{item.pattern}`: {item.description} (x{item.occurrences})")
            else:
                st.success("No failure pattern detected.")
            if analytics.auto_fixes:
                st.markdown("**Suggested Fixes**")
                for fix in analytics.auto_fixes:
                    st.write(
                        f"- {fix.title} | Confidence: {fix.confidence:.2f} | Action: {fix.action}"
                    )

        with st.expander("Execution Logs"):
            st.code(run_result.stdout_log.read_text(encoding="utf-8", errors="ignore"), language="text")
            st.code(run_result.stderr_log.read_text(encoding="utf-8", errors="ignore"), language="text")

        if run_result.html_report and run_result.html_report.exists():
            st.download_button(
                "Download HTML Report",
                data=run_result.html_report.read_bytes(),
                file_name="report.html",
                mime="text/html",
            )
        if run_result.junit_xml and run_result.junit_xml.exists():
            st.download_button(
                "Download JUnit XML",
                data=run_result.junit_xml.read_bytes(),
                file_name="results.xml",
                mime="application/xml",
            )


if __name__ == "__main__":
    main()

