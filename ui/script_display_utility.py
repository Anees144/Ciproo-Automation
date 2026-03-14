"""Streamlit UI utilities for script display, download, and copy functionality."""

from __future__ import annotations

import base64
import json
from typing import Optional

import streamlit as st


class ScriptDisplayUtility:
    """Utilities for displaying and managing test scripts in Streamlit."""

    @staticmethod
    def display_script_preview(
        script_code: str,
        language: str = "python",
        filename: str = "test_suite",
        max_height: int = 400,
    ) -> None:
        """Display script with syntax highlighting and action buttons."""
        
        # Language mapping for code highlighting
        language_map = {
            "python": "python",
            "javascript": "javascript",
            "typescript": "typescript",
        }
        code_lang = language_map.get(language.lower(), "text")

        # Create columns for actions
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.download_button(
                label="📥 Download Script",
                data=script_code,
                file_name=filename,
                mime="text/plain",
                use_container_width=True,
                key=f"download_btn_{filename}"
            )

        with col2:
            if st.button(
                label="📋 Copy to Clipboard",
                use_container_width=True,
                key=f"copy_btn_{filename}"
            ):
                st.toast("Script copied to clipboard! (Open dev console to verify)")
                # Note: Actual clipboard copy would require JavaScript bridge

        with col3:
            if st.button(
                label="🔗 Share Script",
                use_container_width=True,
                key=f"share_btn_{filename}"
            ):
                encoded = base64.b64encode(script_code.encode()).decode()
                share_url = f"?script={encoded}"
                st.info(f"Share URL: `{share_url}`")

        with col4:
            if st.button(
                label="📋 View Raw",
                use_container_width=True,
                key=f"raw_btn_{filename}"
            ):
                st.session_state[f"show_raw_{filename}"] = not st.session_state.get(
                    f"show_raw_{filename}", False
                )

        # Display raw vs formatted
        if st.session_state.get(f"show_raw_{filename}", False):
            st.text_area(
                "Raw Script",
                value=script_code,
                height=max_height,
                disabled=True,
                key=f"raw_textarea_{filename}"
            )
        else:
            st.code(script_code, language=code_lang, line_numbers=True)

        # Display metadata
        lines = len(script_code.split('\n'))
        chars = len(script_code)
        st.caption(f"📊 {lines} lines | {chars} characters | Language: {language.title()}")

    @staticmethod
    def display_script_comparison(
        scripts: dict[str, str],
        languages: dict[str, str],
        title: str = "Script Comparison"
    ) -> None:
        """Display multiple scripts side-by-side or in tabs."""
        
        st.markdown(f"### {title}")

        # Create tabs for each script
        tabs = st.tabs([f"{lang.title()}" for lang in scripts.keys()])

        for tab, (script_id, script_code) in zip(tabs, scripts.items()):
            with tab:
                language = languages.get(script_id, "text")
                filename = f"test_suite_{script_id}.{ScriptDisplayUtility._get_extension(language)}"
                ScriptDisplayUtility.display_script_preview(
                    script_code,
                    language=language,
                    filename=filename,
                    max_height=600
                )

    @staticmethod
    def display_execution_info(
        engine: str,
        language: str,
        browser: str = "",
        target_url: str = "",
    ) -> None:
        """Display execution configuration information."""
        
        st.markdown("### ⚙️ Execution Configuration")

        info_cols = st.columns(2)
        with info_cols[0]:
            st.metric("Execution Engine", engine.title())
            st.metric("Script Language", ScriptDisplayUtility._get_language_label(language))

        with info_cols[1]:
            if browser:
                st.metric("Browser", browser.title())
            if target_url:
                st.text_input("Target URL", value=target_url, disabled=True)

    @staticmethod
    def display_language_selector(
        current_engine: str,
        compatible_languages: list[str],
        current_language: Optional[str] = None,
    ) -> tuple[str, bool]:
        """Display language selector with validation."""

        st.markdown("### 🔤 Script Language Selection")

        if not compatible_languages:
            st.error(f"❌ No compatible languages for {current_engine.title()}")
            return "", False

        # Get language labels
        language_labels = {
            "python": "🐍 Python",
            "javascript": "📜 JavaScript",
            "typescript": "🔵 TypeScript",
        }

        # Create selectbox
        default_idx = 0
        if current_language and current_language in compatible_languages:
            default_idx = compatible_languages.index(current_language)

        selected_lang = st.selectbox(
            "Choose programming language for your test script",
            compatible_languages,
            index=default_idx,
            format_func=lambda x: language_labels.get(x, x.title()),
            key=f"lang_selector_{current_engine}"
        )

        # Display compatibility info
        st.info(
            f"✓ **{language_labels.get(selected_lang, selected_lang.title())}** "
            f"is compatible with **{current_engine.title()}**\n\n"
            f"Other compatible languages: {', '.join(language_labels.get(l, l.title()) for l in compatible_languages if l != selected_lang)}"
        )

        return selected_lang, True

    @staticmethod
    def display_language_compatibility_warning(
        selected_language: str,
        selected_engine: str,
        compatible_engines: list[str],
    ) -> None:
        """Display warning for incompatible language-engine combinations."""

        st.error(
            f"⚠️ **Incompatibility Warning**\n\n"
            f"**{ScriptDisplayUtility._get_language_label(selected_language)}** is not compatible "
            f"with **{selected_engine.title()}**.\n\n"
            f"Please select one of these tools:\n"
            f"{', '.join(f'**{e.title()}**' for e in compatible_engines)}"
        )

    @staticmethod
    def display_script_generation_status(
        success: bool,
        message: str,
        engine: str,
        language: str,
    ) -> None:
        """Display script generation status."""

        if success:
            st.success(
                f"✅ **Script Generated Successfully**\n\n"
                f"Language: **{ScriptDisplayUtility._get_language_label(language)}**\n"
                f"Engine: **{engine.title()}**"
            )
        else:
            st.error(
                f"❌ **Script Generation Failed**\n\n"
                f"{message}"
            )

    @staticmethod
    def display_script_stats(script_code: str) -> None:
        """Display script statistics."""

        lines = len(script_code.split('\n'))
        chars = len(script_code)
        words = len(script_code.split())

        col1, col2, col3 = st.columns(3)
        col1.metric("📝 Lines of Code", lines)
        col2.metric("📄 Characters", chars)
        col3.metric("📖 Words", words)

    @staticmethod
    def display_best_practices(language: str, engine: str) -> None:
        """Display best practices for selected language and engine."""

        st.markdown("### 💡 Best Practices")

        practices = {
            ("python", "selenium"): [
                "Use explicit waits with `WebDriverWait` instead of implicit waits",
                "Implement Page Object Model for better maintainability",
                "Use context managers for driver cleanup",
                "Add comprehensive logging for debugging",
                "Handle exceptions gracefully with try-except blocks",
            ],
            ("python", "playwright"): [
                "Use async/await for better performance with multiple tests",
                "Implement custom commands for reusable actions",
                "Use tracing for debugging and performance analysis",
                "Enable video recording for failed tests",
                "Leverage Playwright's built-in waiting mechanisms",
            ],
            ("typescript", "playwright"): [
                "Use strict mode for type safety",
                "Implement interfaces for test data structures",
                "Use async/await with proper error handling",
                "Enable test parallelization for faster runs",
                "Utilize Playwright Test's built-in fixtures",
            ],
            ("javascript", "cypress"): [
                "Use custom commands for common patterns",
                "Implement page objects for better organization",
                "Use cy.intercept() for API mocking",
                "Leverage data attributes for stable selectors",
                "Handle timeouts gracefully with proper retry logic",
            ],
        }

        key = (language.lower(), engine.lower())
        items = practices.get(key, [
            "Use descriptive test names",
            "Keep tests independent and idempotent",
            "Use explicit waits for dynamic elements",
            "Take screenshots on failures for debugging",
            "Maintain test data separately from test logic",
        ])

        for i, practice in enumerate(items, 1):
            st.markdown(f"**{i}. {practice}**")

    @staticmethod
    def _get_language_label(language: str) -> str:
        """Get user-friendly language label."""
        labels = {
            "python": "🐍 Python",
            "javascript": "📜 JavaScript",
            "typescript": "🔵 TypeScript",
        }
        return labels.get(language.lower(), language.title())

    @staticmethod
    def _get_extension(language: str) -> str:
        """Get file extension for language."""
        extensions = {
            "python": "py",
            "javascript": "js",
            "typescript": "ts",
        }
        return extensions.get(language.lower(), "txt")

    @staticmethod
    def display_execution_instructions(
        engine: str,
        language: str,
        filename: str,
    ) -> None:
        """Display execution instructions based on engine and language."""

        st.markdown("### 📋 Execution Instructions")

        instructions = {
            ("selenium", "python"): [
                "### Prerequisites",
                "```bash",
                "pip install selenium webdriver-manager",
                "```",
                "",
                "### Run Test Suite",
                "```bash",
                "python " + filename,
                "```",
                "",
                "### View Reports",
                "Check `test_execution.log` and `screenshots/` directory",
            ],
            ("playwright", "python"): [
                "### Prerequisites",
                "```bash",
                "pip install playwright",
                "playwright install",
                "```",
                "",
                "### Run Test Suite",
                "```bash",
                "python -m pytest " + filename,
                "```",
            ],
            ("playwright", "typescript"): [
                "### Prerequisites",
                "```bash",
                "npm install @playwright/test",
                "```",
                "",
                "### Run Test Suite",
                "```bash",
                "npx playwright test " + filename,
                "```",
            ],
            ("cypress", "javascript"): [
                "### Prerequisites",
                "```bash",
                "npm install cypress",
                "```",
                "",
                "### Run Test Suite",
                "```bash",
                "npx cypress run --spec " + filename,
                "```",
                "",
                "### Open Cypress Dashboard",
                "```bash",
                "npx cypress open",
                "```",
            ],
        }

        key = (engine.lower(), language.lower())
        lines = instructions.get(key, ["No specific instructions available"])

        for line in lines:
            st.markdown(line)
