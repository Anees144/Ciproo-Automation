"""Enhanced test execution UI components with language selection and script preview."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from backend.execution_engine import ExecutionEngine
from backend.platform_store import PlatformStore
from backend.security_v10 import SecurityServiceV10
from ui.script_display_utility import ScriptDisplayUtility


def render_test_execution_enhanced(
    current_user: dict[str, Any],
    security: SecurityServiceV10,
    store: PlatformStore,
    engine: ExecutionEngine,
) -> None:
    """Enhanced test execution UI with language selection and professional script generation."""
    
    df = st.session_state.get("bot_df")
    if not isinstance(df, pd.DataFrame) or df.empty:
        st.info("📋 Please upload or create test cases first.")
        return

    # Create main tabs
    exec_tabs = st.tabs(["⚙️ Configuration", "📝 Script Preview", "🚀 Execute", "📊 Results"])

    # ========================================================================
    # TAB 1: CONFIGURATION
    # ========================================================================
    with exec_tabs[0]:
        st.markdown("### Test Execution Configuration")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            selected_engine = st.selectbox(
                "Execution Engine",
                ["Selenium", "Playwright", "Cypress"],
                index=["Selenium", "Playwright", "Cypress"].index(st.session_state.get("bot_engine", "Selenium"))
            )
            st.session_state["bot_engine"] = selected_engine
        
        with col2:
            selected_browser = st.selectbox(
                "Browser",
                ["chrome", "firefox", "edge"],
                index=["chrome", "firefox", "edge"].index(st.session_state.get("bot_browser", "chrome"))
            )
            st.session_state["bot_browser"] = selected_browser
        
        with col3:
            headless = st.checkbox(
                "Headless Execution",
                value=st.session_state.get("bot_headless", False)
            )
            st.session_state["bot_headless"] = headless
            
            # Show mode info
            if headless:
                st.caption("🖥️ Browser: Hidden (Headless)")
            else:
                st.caption("🌐 Browser: Visible (Live)")


        col4, col5, col6, col7 = st.columns(4)
        
        with col4:
            workers = st.slider("Parallel Workers", 1, 10, st.session_state.get("bot_workers", 2))
            st.session_state["bot_workers"] = workers
        
        with col5:
            retries = st.slider("Retries", 0, 5, st.session_state.get("bot_retries", 1))
            st.session_state["bot_retries"] = retries
        
        with col6:
            step_delay = st.slider(
                "Step Delay (sec)",
                0.0, 2.5,
                st.session_state.get("bot_step_delay", 0.4),
                0.1
            )
            st.session_state["bot_step_delay"] = step_delay
        
        with col7:
            timeout_seconds = st.slider(
                "Timeout (sec)",
                5, 40,
                st.session_state.get("bot_timeout", 12)
            )
            st.session_state["bot_timeout"] = timeout_seconds

        st.divider()

        # Language selection
        st.markdown("### 🔤 Script Language Selection")
        
        compatible_langs = engine.list_compatible_languages(selected_engine.lower())
        
        if not compatible_langs:
            st.error("❌ No compatible languages for this engine")
            return
        
        language_labels = {
            "python": "🐍 Python",
            "javascript": "📜 JavaScript",
            "typescript": "🔵 TypeScript",
        }
        
        default_idx = 0
        current_lang = st.session_state.get("bot_script_language", compatible_langs[0])
        if current_lang in compatible_langs:
            default_idx = compatible_langs.index(current_lang)
        
        selected_language = st.selectbox(
            "Choose programming language",
            compatible_langs,
            index=default_idx,
            format_func=lambda x: language_labels.get(x, x.title()),
            key="lang_selector"
        )
        st.session_state["bot_script_language"] = selected_language
        
        # Display compatibility info
        col_a, col_b = st.columns(2)
        with col_a:
            st.success(
                f"✓ {language_labels.get(selected_language)} is compatible with {selected_engine}"
            )
        with col_b:
            other_langs = [l for l in compatible_langs if l != selected_language]
            if other_langs:
                st.info(f"Also available: {', '.join(language_labels.get(l, l.title()) for l in other_langs)}")

    # ========================================================================
    # TAB 2: SCRIPT PREVIEW
    # ========================================================================
    with exec_tabs[1]:
        st.markdown("### 📝 Generated Test Script")
        
        col_preview_left, col_preview_right = st.columns([3, 1])
        
        with col_preview_left:
            method = st.radio(
                "Script Generation Method",
                ["Professional (Enhanced)", "Standard (Existing)"],
                horizontal=True,
                key="script_method"
            )
        
        with col_preview_right:
            if st.button("🔄 Generate Script", use_container_width=True, key="gen_script_btn"):
                try:
                    with st.spinner("Generating script..."):
                        if method == "Professional (Enhanced)":
                            ok, msg, code, meta = engine.generate_professional_script(
                                engine=selected_engine.lower(),
                                cases_df=df,
                                base_url=st.session_state.get("bot_url", "https://demoqa.com/automation-practice"),
                                browser=selected_browser,
                                script_language=selected_language,
                            )
                        else:
                            ok, msg, code, meta = engine.generate_script_preview(
                                engine=selected_engine.lower(),
                                cases_df=df,
                                base_url=st.session_state.get("bot_url", "https://demoqa.com/automation-practice"),
                                browser=selected_browser,
                                script_language=selected_language,
                            )
                        
                        st.session_state["bot_generated_code"] = code
                        st.session_state["bot_script_meta"] = meta
                        
                        if ok:
                            st.success(
                                f"✅ **Script Generated Successfully**\n\n"
                                f"Language: **{selected_language.title()}**\n"
                                f"Engine: **{selected_engine.title()}**"
                            )
                        else:
                            st.error(
                                f"❌ **Script Generation Failed**\n\n"
                                f"{msg}"
                            )
                except Exception as e:
                    import traceback
                    error_msg = str(e)
                    st.error(f"❌ Error generating script: {error_msg}")
                    with st.expander("Error Details"):
                        st.code(traceback.format_exc())


        
        # Display generated script if available
        generated_code = st.session_state.get("bot_generated_code", "")
        if generated_code:
            script_meta = st.session_state.get("bot_script_meta", {})
            filename = script_meta.get("filename", "test_suite")
            
            ScriptDisplayUtility.display_script_preview(
                generated_code,
                language=selected_language,
                filename=filename,
                max_height=600
            )
            
            st.divider()
            
            # Display execution instructions
            ScriptDisplayUtility.display_execution_instructions(
                selected_engine.lower(),
                selected_language,
                filename
            )
            
            st.divider()
            
            # Display best practices
            ScriptDisplayUtility.display_best_practices(selected_language, selected_engine.lower())
        else:
            st.info("👆 Click 'Generate Script' above to preview the test script")

    # ========================================================================
    # TAB 3: EXECUTE
    # ========================================================================
    with exec_tabs[2]:
        st.markdown("### 🚀 Test Execution")
        
        # Check if test cases exist
        if not isinstance(df, pd.DataFrame) or df.empty:
            st.error("❌ No Test Cases Found")
            st.warning(
                "Please create or upload test cases first:\n\n"
                "1. Go to **Test Creation** tab\n"
                "2. Create test cases or upload a CSV file\n"
                "3. Return to **Test Execution** to run tests"
            )
        else:
            exec_left, exec_right = st.columns([2, 1])
            
            with exec_left:
                st.markdown("**Test Configuration Summary:**")
                cfg_info = f"""
                - **Engine:** {selected_engine}
                - **Browser:** {selected_browser.title()}
                - **Headless:** {"🖥️ Hidden" if headless else "🌐 Visible"}
                - **Language:** {language_labels.get(selected_language, selected_language.title())}
                - **Workers:** {workers} | **Retries:** {retries}
                - **Step Delay:** {step_delay}s | **Timeout:** {timeout_seconds}s
                - **Test Cases:** {len(df)} cases to execute
                """
                st.markdown(cfg_info)
            
            with exec_right:
                if st.button("🚀 RUN TEST SUITE", type="primary", use_container_width=True, key="run_suite_btn"):
                    st.session_state["run_test_execution"] = True
            
            st.divider()
            
            # Execute tests if button clicked
            if st.session_state.get("run_test_execution", False):
                # Create a container for execution status
                status_container = st.container()
                
                with status_container:
                    # Show execution header
                    st.markdown("### ⏱️ Test Execution In Progress")
                    
                    # Browser mode indicator
                    if headless:
                        st.info("🖥️ **Headless Mode:** Tests running without visible browser window")
                    else:
                        st.warning(
                            "🌐 **Live Mode:** Browser window will appear on your system.\n\n"
                            f"Watch the {selected_browser.title()} browser window as tests run on {selected_engine}!"
                        )
                    
                    # Show execution metrics
                    metrics_cols = st.columns(4)
                    metric_placeholders = {
                        'total': metrics_cols[0].empty(),
                        'running': metrics_cols[1].empty(),
                        'passed': metrics_cols[2].empty(),
                        'failed': metrics_cols[3].empty(),
                    }
                    
                    # Progress bar
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    current_test_text = st.empty()
                    
                    # Update metrics
                    total_tests = len(df) if isinstance(df, pd.DataFrame) else 0
                    metric_placeholders['total'].metric("Total Tests", total_tests)
                    metric_placeholders['running'].metric("Status", "▶️ RUNNING")
                    metric_placeholders['passed'].metric("Passed", 0)
                    metric_placeholders['failed'].metric("Failed", 0)
                    
                    # Show detailed execution log
                    st.markdown("**Execution Log:**")
                    log_container = st.container()
                    
                    # Run tests with visual feedback
                    try:
                        current_test_text.info(
                            f"🔄 Starting {selected_engine} test execution on {selected_browser.title()} browser...\n\n"
                            f"{'(Headless mode - no window will appear)' if headless else '(Watch your browser window!)'}"
                        )
                        
                        result, generated_code = engine.run(
                            engine=selected_engine.lower(),
                            cases_df=df,
                            base_url=st.session_state.get("bot_url", "https://demoqa.com/automation-practice"),
                            browser=selected_browser,
                            headless=headless,
                            max_workers=workers,
                            retries=retries,
                            step_delay=step_delay,
                            timeout_seconds=timeout_seconds,
                            script_language=selected_language,
                        )
                        
                        # Update final metrics
                        passed = int(result.get("passed", 0))
                        failed = int(result.get("failed", 0))
                        total = passed + failed
                        
                        metric_placeholders['total'].metric("Total Tests", total)
                        metric_placeholders['running'].metric("Status", "✅ COMPLETED")
                        metric_placeholders['passed'].metric("Passed", passed, f"{(passed/max(total, 1)*100):.0f}%")
                        metric_placeholders['failed'].metric("Failed", failed, f"{(failed/max(total, 1)*100):.0f}%")
                        
                        # Update progress
                        progress_bar.progress(100)
                        status_text.success(f"✅ Test suite completed in {result.get('duration_seconds', 0):.2f} seconds")
                        current_test_text.empty()
                        
                        # Show summary
                        summary_cols = st.columns(3)
                        with summary_cols[0]:
                            st.info(f"📊 **Total Tests:** {total}")
                        with summary_cols[1]:
                            st.success(f"✅ **Passed:** {passed}")
                        with summary_cols[2]:
                            st.error(f"❌ **Failed:** {failed}")
                        
                        st.divider()
                        
                        # Store results for Results tab
                        result["total"] = total
                        st.session_state["bot_generated_code"] = generated_code
                        st.session_state["bot_run_result"] = result
                        st.session_state["run_test_execution"] = False
                        
                        # Save test run
                        try:
                            from ciproo_bot import df_to_cases, log_event
                            
                            cases = df_to_cases(df)
                            save_ok, save_msg = security.save_test_run(
                                user_id=int(current_user["id"]),
                                framework=selected_engine.lower(),
                                status=str(result.get("status", "completed")),
                                target_url=st.session_state.get("bot_url", "https://demoqa.com/automation-practice"),
                                test_cases=cases,
                                result=result,
                            )
                            
                            if save_ok:
                                st.success("✅ Test run saved successfully!")
                        except Exception as save_err:
                            st.warning(f"⚠️ Could not save test run: {save_err}")
                        
                    except Exception as exec_err:
                        st.error(f"❌ Test execution failed: {str(exec_err)}", icon="🚨")
                        with st.expander("Error Details"):
                            import traceback
                            st.code(traceback.format_exc())
                        st.session_state["run_test_execution"] = False
            
            else:
                # Show initial message when not running
                st.info(
                    f"👆 Click **🚀 RUN TEST SUITE** to start executing {len(df)} test cases on {selected_browser.title()} "
                    f"{'(live browser)' if not headless else '(headless)'}"
                )


    # ========================================================================
    # TAB 4: RESULTS
    # ========================================================================
    with exec_tabs[3]:
        result = st.session_state.get("bot_run_result")
        
        if not result:
            st.info("📋 No test results yet. Run tests from the '🚀 Execute' tab.")
        else:
            st.markdown("### 📊 Test Results Dashboard")
            
            # Results summary metrics
            m1, m2, m3, m4, m5 = st.columns(5)
            
            total = result.get("total", 0)
            passed = result.get("passed", 0)
            failed = result.get("failed", 0)
            skipped = result.get("skipped", 0)
            duration = result.get("duration_seconds", 0)
            
            m1.metric("📊 Total", total)
            m2.metric("✅ Passed", passed)
            m3.metric("❌ Failed", failed)
            m4.metric("⏭️ Skipped", skipped)
            m5.metric("⏱️ Duration", f"{duration:.2f}s")
            
            st.divider()
            
            # Overall status banner
            status = result.get("status", "unknown")
            passed_pct = (passed / max(total, 1)) * 100 if total > 0 else 0
            
            if status == "passed" and failed == 0:
                st.success(
                    f"✅ **All {total} tests passed!** 🎉\n\n"
                    f"Execution completed successfully in {duration:.2f} seconds."
                )
            elif failed > 0:
                st.error(
                    f"❌ **Test Suite Failed**\n\n"
                    f"Passed: **{passed}/{total}** ({passed_pct:.1f}%)\n"
                    f"Failed: **{failed}** test(s)"
                )
            else:
                st.warning(f"⚠️ Status: {status}")
            
            st.divider()
            
            # Test results table
            if total > 0:
                st.markdown("### Test Case Results")
                results_data = {
                    "Test ID": [],
                    "Status": [],
                    "Details": [],
                }
                
                # Add passed tests
                results_data["Test ID"].extend([f"✅ Test {i+1}" for i in range(passed)])
                results_data["Status"].extend(["✅ PASSED"] * passed)
                results_data["Details"].extend(["All steps executed successfully"] * passed)
                
                # Add failed tests
                for idx, failure in enumerate(result.get("failures", []), 1):
                    results_data["Test ID"].append(f"❌ {failure.get('test', f'Test {idx}')}")
                    results_data["Status"].append("❌ FAILED")
                    results_data["Details"].append(failure.get('reason', 'Unknown failure'))
                
                results_df = pd.DataFrame(results_data)
                st.dataframe(results_df, use_container_width=True)
            
            # Failure details
            failures = result.get("failures", [])
            if failures:
                st.markdown("### ⚠️ Failure Details")
                for idx, failure in enumerate(failures, 1):
                    with st.expander(f"❌ Failure #{idx}: {failure.get('test', 'Unknown Test')}"):
                        col1, col2 = st.columns([1, 1])
                        
                        with col1:
                            st.markdown("**Reason:**")
                            st.error(failure.get('reason', 'No details provided'))
                        
                        with col2:
                            st.markdown("**Environment:**")
                            st.json({
                                "engine": selected_engine,
                                "browser": selected_browser,
                                "language": selected_language,
                            })
                        
                        if failure.get("screenshot"):
                            st.markdown("**Screenshot:**")
                            try:
                                st.image(failure.get("screenshot"), use_container_width=True)
                            except Exception:
                                st.info("Screenshot not available")
            
            # Execution logs
            if result.get("logs"):
                st.divider()
                st.markdown("### 📋 Execution Logs")
                with st.expander("View Detailed Execution Log", expanded=False):
                    st.code(result.get("logs", "No logs available"), language="text")
            
            # Action buttons
            st.divider()
            col1, col2, col3 = st.columns([1, 1, 2])
            
            with col1:
                if st.button("🔄 Run Again", use_container_width=True):
                    st.session_state["run_test_execution"] = True
                    st.rerun()
            
            with col2:
                if st.button("📥 Download Results", use_container_width=True):
                    import json
                    from datetime import datetime
                    
                    results_json = json.dumps(result, indent=2, default=str)
                    st.download_button(
                        label="Save as JSON",
                        data=results_json,
                        file_name=f"test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
                        mime="application/json"
                    )

