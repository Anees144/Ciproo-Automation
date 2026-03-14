from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import pandas as pd

from backend.executor_v5 import CiprooExecutorV5
from backend.test_generator_v5 import CiprooTestGeneratorV5
from core.ai_generator import AdvancedTestGenerator
from frameworks.cypress_engine import CypressCodeGenerator
from frameworks.playwright_engine import PlaywrightCodeGenerator
from frameworks.playwright_engine_enhanced import PlaywrightEnhancedCodeGenerator
from frameworks.cypress_engine_enhanced import CypressEnhancedCodeGenerator
from frameworks.selenium_engine_enhanced import SeleniumEnhancedCodeGenerator


def _fmt_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}m {seconds % 60}s"


def _safe_fail(reason: str, logs: str = "") -> dict[str, Any]:
    return {
        "status": "error",
        "passed": 0,
        "failed": 1,
        "skipped": 0,
        "duration": "0m 0s",
        "browser": "n/a",
        "failures": [
            {
                "testcase": "runtime",
                "reason_short": "ExecutionError",
                "reason": reason,
                "screenshot": "",
            }
        ],
        "logs": logs or reason,
        "screenshots": [],
        "run_root": "",
    }


class ExecutionEngine:
    """Runs Selenium/Playwright/Cypress suites with consistent output."""

    ENGINE_LANGUAGE_COMPATIBILITY: dict[str, tuple[str, ...]] = {
        "selenium": ("python",),
        "playwright": ("python", "javascript", "typescript"),
        "cypress": ("javascript", "typescript"),
    }
    DEFAULT_LANGUAGE_BY_ENGINE: dict[str, str] = {
        "selenium": "python",
        "playwright": "typescript",
        "cypress": "javascript",
    }
    LANGUAGE_LABELS: dict[str, str] = {
        "python": "Python",
        "javascript": "JavaScript",
        "typescript": "TypeScript",
    }
    LANGUAGE_EXTENSIONS: dict[str, str] = {
        "python": "py",
        "javascript": "js",
        "typescript": "ts",
    }
    LANGUAGE_CODE_BLOCKS: dict[str, str] = {
        "python": "python",
        "javascript": "javascript",
        "typescript": "typescript",
    }

    @classmethod
    def normalize_engine(cls, engine: str) -> str:
        return str(engine or "selenium").strip().lower()

    @classmethod
    def normalize_script_language(cls, language: str | None, engine: str = "") -> str:
        normalized = str(language or "").strip().lower()
        aliases = {
            "py": "python",
            "python3": "python",
            "js": "javascript",
            "node": "javascript",
            "ts": "typescript",
        }
        normalized = aliases.get(normalized, normalized)
        if normalized in cls.LANGUAGE_LABELS:
            return normalized
        selected_engine = cls.normalize_engine(engine)
        return cls.DEFAULT_LANGUAGE_BY_ENGINE.get(selected_engine, "python")

    @classmethod
    def list_compatible_languages(cls, engine: str) -> list[str]:
        selected = cls.normalize_engine(engine)
        return list(cls.ENGINE_LANGUAGE_COMPATIBILITY.get(selected, ("python",)))

    @classmethod
    def list_compatible_engines(cls, language: str) -> list[str]:
        selected_language = cls.normalize_script_language(language)
        out: list[str] = []
        for engine_name, languages in cls.ENGINE_LANGUAGE_COMPATIBILITY.items():
            if selected_language in languages:
                out.append(engine_name)
        return out

    @classmethod
    def language_label(cls, language: str) -> str:
        normalized = cls.normalize_script_language(language)
        return cls.LANGUAGE_LABELS.get(normalized, normalized.title())

    @classmethod
    def script_extension(cls, language: str) -> str:
        normalized = cls.normalize_script_language(language)
        return cls.LANGUAGE_EXTENSIONS.get(normalized, "txt")

    @classmethod
    def code_block_language(cls, language: str) -> str:
        normalized = cls.normalize_script_language(language)
        return cls.LANGUAGE_CODE_BLOCKS.get(normalized, "text")

    def validate_engine_language(self, *, engine: str, script_language: str | None) -> tuple[bool, str, str]:
        selected_engine = self.normalize_engine(engine)
        selected_language = self.normalize_script_language(script_language, selected_engine)
        allowed = self.list_compatible_languages(selected_engine)
        if selected_language in allowed:
            return True, "", selected_language

        allowed_labels = ", ".join(self.language_label(x) for x in allowed)
        compatible_tool_labels = ", ".join(name.title() for name in self.list_compatible_engines(selected_language))
        message = (
            f"{self.language_label(selected_language)} script is not compatible with {selected_engine.title()}. "
            f"Please select one of these tools for {self.language_label(selected_language)}: {compatible_tool_labels}. "
            f"For {selected_engine.title()}, use: {allowed_labels}."
        )
        return False, message, selected_language

    def generate_script_preview(
        self,
        *,
        engine: str,
        cases_df: pd.DataFrame,
        base_url: str,
        browser: str = "chrome",
        step_delay: float = 0.4,
        timeout_seconds: int = 12,
        script_language: str | None = None,
    ) -> tuple[bool, str, str, dict[str, str]]:
        selected_engine = self.normalize_engine(engine)
        valid, error_msg, selected_language = self.validate_engine_language(
            engine=selected_engine,
            script_language=script_language,
        )
        meta = {
            "engine": selected_engine,
            "script_language": selected_language,
            "filename": f"ciproo_{selected_engine}_suite.{self.script_extension(selected_language)}",
        }
        if not valid:
            return False, error_msg, "", meta

        try:
            if selected_engine == "selenium":
                generator = CiprooTestGeneratorV5()
                ok, _, code = generator.generate_test_file(
                    test_cases=cases_df,
                    base_url=base_url,
                    browser=browser,
                    step_delay=step_delay,
                    timeout_seconds=timeout_seconds,
                )
                if not ok:
                    err = generator.last_error or "Selenium script generation failed"
                    return False, err, code, meta
                return True, "Script generated", code, meta

            parser = AdvancedTestGenerator(base_url)
            parsed = parser.parse_test_cases(cases_df)

            if selected_engine == "playwright":
                if selected_language == "python":
                    code = self._build_playwright_python_script(parsed, base_url)
                else:
                    code = PlaywrightCodeGenerator().render(parsed, base_url, language=selected_language)
                return True, "Script generated", code, meta

            if selected_engine == "cypress":
                code = CypressCodeGenerator().render(parsed, base_url, language=selected_language)
                return True, "Script generated", code, meta

            return False, f"Unsupported engine: {selected_engine}", "", meta
        except Exception as exc:
            return False, f"Script generation failed: {exc}", "", meta

    def generate_professional_script(
        self,
        *,
        engine: str,
        cases_df: pd.DataFrame,
        base_url: str,
        browser: str = "chrome",
        script_language: str | None = None,
    ) -> tuple[bool, str, str, dict[str, str]]:
        """Generate professional, production-ready scripts using enhanced generators."""
        
        selected_engine = self.normalize_engine(engine)
        valid, error_msg, selected_language = self.validate_engine_language(
            engine=selected_engine,
            script_language=script_language,
        )
        meta = {
            "engine": selected_engine,
            "script_language": selected_language,
            "filename": f"ciproo_{selected_engine}_{selected_language}_suite.{self.script_extension(selected_language)}",
        }
        if not valid:
            return False, error_msg, "", meta

        try:
            parser = AdvancedTestGenerator(base_url)
            parsed = parser.parse_test_cases(cases_df)

            if selected_engine == "selenium":
                generator = SeleniumEnhancedCodeGenerator()
                code = generator.render(parsed, base_url)
                return True, "Professional Selenium script generated", code, meta

            if selected_engine == "playwright":
                generator = PlaywrightEnhancedCodeGenerator()
                code = generator.render(parsed, base_url, language=selected_language)
                return True, "Professional Playwright script generated", code, meta

            if selected_engine == "cypress":
                generator = CypressEnhancedCodeGenerator()
                code = generator.render(parsed, base_url, language=selected_language)
                return True, "Professional Cypress script generated", code, meta

            return False, f"Unsupported engine: {selected_engine}", "", meta
        except Exception as exc:
            return False, f"Professional script generation failed: {exc}", "", meta

    def run(
        self,
        *,
        engine: str,
        cases_df: pd.DataFrame,
        base_url: str,
        browser: str,
        headless: bool,
        max_workers: int,
        retries: int,
        step_delay: float,
        timeout_seconds: int,
        script_language: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        selected = self.normalize_engine(engine)
        valid, error_msg, resolved_language = self.validate_engine_language(
            engine=selected,
            script_language=script_language,
        )
        if not valid:
            return _safe_fail(error_msg), ""

        if selected == "selenium":
            return self._run_selenium(
                cases_df=cases_df,
                base_url=base_url,
                browser=browser,
                headless=headless,
                max_workers=max_workers,
                retries=retries,
                step_delay=step_delay,
                timeout_seconds=timeout_seconds,
                script_language=resolved_language,
            )
        if selected == "playwright":
            return self._run_playwright(
                cases_df=cases_df,
                base_url=base_url,
                headless=headless,
                timeout_seconds=timeout_seconds,
                script_language=resolved_language,
            )
        if selected == "cypress":
            return self._run_cypress(
                cases_df=cases_df,
                base_url=base_url,
                browser=browser,
                timeout_seconds=timeout_seconds,
                script_language=resolved_language,
            )
        return _safe_fail(f"Unsupported engine: {engine}"), ""

    def _run_selenium(
        self,
        *,
        cases_df: pd.DataFrame,
        base_url: str,
        browser: str,
        headless: bool,
        max_workers: int,
        retries: int,
        step_delay: float,
        timeout_seconds: int,
        script_language: str,
    ) -> tuple[dict[str, Any], str]:
        generator = CiprooTestGeneratorV5()
        ok, test_file, code = generator.generate_test_file(
            test_cases=cases_df,
            base_url=base_url,
            browser=browser,
            step_delay=step_delay,
            timeout_seconds=timeout_seconds,
        )
        if not ok or not test_file:
            return _safe_fail("Selenium script generation failed", generator.last_error), code

        executor = CiprooExecutorV5()
        result = executor.execute_test_suite(
            test_file=test_file,
            browser=browser,
            headless=headless,
            max_workers=max_workers,
            retries=retries,
            step_delay=step_delay,
            timeout_seconds=timeout_seconds,
        )
        result["engine"] = "selenium"
        result["script_language"] = script_language
        result["script_filename"] = f"ciproo_selenium_suite.{self.script_extension(script_language)}"
        return result, code

    def _run_playwright(
        self,
        *,
        cases_df: pd.DataFrame,
        base_url: str,
        headless: bool,
        timeout_seconds: int,
        script_language: str,
    ) -> tuple[dict[str, Any], str]:
        started = time.perf_counter()
        run_root = Path(tempfile.mkdtemp(prefix="ciproo_playwright_")).resolve()
        generated_code = ""
        try:
            parser = AdvancedTestGenerator(base_url)
            parsed = parser.parse_test_cases(cases_df)
            if script_language == "python":
                generated_code = self._build_playwright_python_script(parsed, base_url)
            else:
                generated_code = PlaywrightCodeGenerator().render(parsed, base_url, language=script_language)

            py_script = self._build_playwright_python_script(parsed, base_url)
            script_path = run_root / "generated_playwright_run.py"
            script_path.write_text(py_script, encoding="utf-8")

            env = os.environ.copy()
            env["HEADLESS"] = "true" if headless else "false"
            env["TIMEOUT_SECONDS"] = str(timeout_seconds)
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(run_root),
                text=True,
                capture_output=True,
                timeout=1800,
                env=env,
            )
            elapsed = _fmt_duration(time.perf_counter() - started)
            total = max(1, len(parsed))
            passed = total if proc.returncode == 0 else 0
            failed = total - passed
            screenshots = [str(p) for p in sorted(run_root.rglob("*.png"))]
            logs = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if script_language != "python":
                logs = (
                    f"Generated Playwright {self.language_label(script_language)} script for export. "
                    "Runtime execution in this build uses Python Playwright driver.\n"
                ) + logs
            failures = []
            if failed > 0:
                failures.append(
                    {
                        "testcase": "playwright_suite",
                        "reason_short": "PlaywrightExecutionError",
                        "reason": logs[-2500:] or "Playwright execution failed",
                        "screenshot": screenshots[-1] if screenshots else "",
                    }
                )
            return (
                {
                    "status": "completed" if failed == 0 else "completed_with_failures",
                    "engine": "playwright",
                    "passed": passed,
                    "failed": failed,
                    "skipped": 0,
                    "duration": elapsed,
                    "browser": "chromium",
                    "failures": failures,
                    "logs": logs.strip(),
                    "screenshots": screenshots,
                    "run_root": str(run_root),
                    "script_language": script_language,
                    "script_filename": f"ciproo_playwright_suite.{self.script_extension(script_language)}",
                },
                generated_code,
            )
        except subprocess.TimeoutExpired as exc:
            logs = ((exc.stdout or "") + "\n" + (exc.stderr or "")).strip()
            return _safe_fail("Playwright execution timeout", logs), generated_code
        except Exception as exc:
            return _safe_fail(f"Playwright execution failed: {exc}"), generated_code

    def _run_cypress(
        self,
        *,
        cases_df: pd.DataFrame,
        base_url: str,
        browser: str,
        timeout_seconds: int,
        script_language: str,
    ) -> tuple[dict[str, Any], str]:
        started = time.perf_counter()
        run_root = Path(tempfile.mkdtemp(prefix="ciproo_cypress_")).resolve()
        generated_code = ""
        try:
            parser = AdvancedTestGenerator(base_url)
            parsed = parser.parse_test_cases(cases_df)
            generated_code = CypressCodeGenerator().render(parsed, base_url, language=script_language)
            ext = self.script_extension(script_language)
            spec_file = run_root / f"generated.cy.{ext}"
            spec_file.write_text(generated_code, encoding="utf-8")

            if script_language == "typescript":
                (run_root / "tsconfig.json").write_text(
                    json.dumps(
                        {
                            "compilerOptions": {
                                "target": "ES2020",
                                "module": "commonjs",
                                "types": ["cypress"],
                            }
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )

            package_json = run_root / "package.json"
            package_json.write_text(
                json.dumps(
                    {
                        "name": "ciproo-cypress-run",
                        "private": True,
                        "devDependencies": {"cypress": "^13.15.0"},
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            npx = self._resolve_npx()
            proc = subprocess.run(
                [npx, "cypress", "run", "--browser", str(browser or "chrome"), "--spec", str(spec_file.name)],
                cwd=str(run_root),
                text=True,
                capture_output=True,
                timeout=max(600, timeout_seconds * 20),
            )
            elapsed = _fmt_duration(time.perf_counter() - started)
            total = max(1, len(parsed))
            passed = total if proc.returncode == 0 else 0
            failed = total - passed
            logs = (proc.stdout or "") + "\n" + (proc.stderr or "")
            screenshots = [str(p) for p in sorted(run_root.rglob("*.png"))]
            failures = []
            if failed > 0:
                failures.append(
                    {
                        "testcase": "cypress_suite",
                        "reason_short": "CypressExecutionError",
                        "reason": logs[-2500:] or "Cypress execution failed",
                        "screenshot": screenshots[-1] if screenshots else "",
                    }
                )
            return (
                {
                    "status": "completed" if failed == 0 else "completed_with_failures",
                    "engine": "cypress",
                    "passed": passed,
                    "failed": failed,
                    "skipped": 0,
                    "duration": elapsed,
                    "browser": str(browser or "chrome"),
                    "failures": failures,
                    "logs": logs.strip(),
                    "screenshots": screenshots,
                    "run_root": str(run_root),
                    "script_language": script_language,
                    "script_filename": f"ciproo_cypress_suite.{self.script_extension(script_language)}",
                },
                generated_code,
            )
        except subprocess.TimeoutExpired as exc:
            logs = ((exc.stdout or "") + "\n" + (exc.stderr or "")).strip()
            return _safe_fail("Cypress execution timeout", logs), generated_code
        except Exception as exc:
            return _safe_fail(f"Cypress execution failed: {exc}"), generated_code

    def _resolve_npx(self) -> str:
        direct = Path(r"C:\Program Files\nodejs\npx.cmd")
        if direct.exists():
            return str(direct)
        guess = shutil.which("npx")
        if guess:
            return guess
        raise RuntimeError("npx is not installed; install Node.js + Cypress runtime first.")

    def _build_playwright_python_script(self, parsed_cases: list[Any], base_url: str) -> str:
        records: list[dict[str, Any]] = []
        for case in parsed_cases:
            case_id = str(getattr(case, "test_id", "generated_case"))
            description = str(getattr(case, "description", "Generated test"))
            parsed_steps = []
            for step in list(getattr(case, "steps", []) or []):
                parsed_steps.append(
                    {
                        "action": str(getattr(step, "action", "")),
                        "selector": str(getattr(step, "selector", "body") or "body"),
                        "value": str(getattr(step, "value", "")),
                        "raw_step": str(getattr(step, "raw_step", "")),
                    }
                )
            records.append(
                {
                    "id": case_id,
                    "description": description,
                    "steps": parsed_steps,
                }
            )
        payload = json.dumps(records, ensure_ascii=True)
        return f"""from __future__ import annotations
import json
import os
import traceback
from pathlib import Path
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import expect, sync_playwright

BASE_URL = {base_url!r}
HEADLESS = os.getenv("HEADLESS", "true").lower() == "true"
TIMEOUT_MS = int(os.getenv("TIMEOUT_SECONDS", "12")) * 1000
STEP_DELAY = float(os.getenv("STEP_DELAY", "0"))
TESTS = json.loads({payload!r})

def _safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in str(value or ""))[:120] or "artifact"

def run_step(page, step):
    action = str(step.get("action", "")).strip().lower()
    selector = str(step.get("selector", "body") or "body")
    value = str(step.get("value", "") or "")
    target = str(step.get("target", "") or BASE_URL)

    if action == "navigate":
        page.goto(target, wait_until="domcontentloaded")
        return
    if action == "scroll":
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        return

    locator = page.locator(selector).first
    if action == "click":
        expect(locator).to_be_visible(timeout=TIMEOUT_MS)
        locator.click(timeout=TIMEOUT_MS)
        return
    if action == "type":
        expect(locator).to_be_visible(timeout=TIMEOUT_MS)
        locator.fill(value, timeout=TIMEOUT_MS)
        return
    if action == "assert_visible":
        expect(locator).to_be_visible(timeout=TIMEOUT_MS)
        return

    page.locator("body").first.is_visible()

def run():
    out = Path.cwd() / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=HEADLESS)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(TIMEOUT_MS)
        shot_no = 0
        for tc in TESTS:
            case_id = str(tc.get("id", "test_case"))
            case_desc = str(tc.get("description", "Generated test case"))
            page.goto(BASE_URL, wait_until="domcontentloaded")
            for idx, step in enumerate(tc.get("steps", []), start=1):
                try:
                    run_step(page, step)
                    if STEP_DELAY > 0:
                        page.wait_for_timeout(int(STEP_DELAY * 1000))
                except PlaywrightTimeoutError as exc:
                    failures.append(f"[{{case_id}}] step {{idx}} timeout: {{exc}}")
                    raise
                except Exception as exc:
                    failures.append(f"[{{case_id}}] step {{idx}} failed: {{exc}}")
                    raise
                finally:
                    shot_no += 1
                    page.screenshot(
                        path=str(out / f"playwright_{{shot_no:03d}}_{{_safe_name(case_id)}}_{{idx:02d}}.png"),
                        full_page=True,
                    )
            print(f"PASS: {{case_id}} | {{case_desc}}")
        context.close()
        browser.close()
    return failures

if __name__ == "__main__":
    try:
        errors = run()
        if errors:
            print("Detected failures:")
            for line in errors:
                print(line)
            raise SystemExit(1)
    except Exception as exc:
        print(f"Playwright runtime failed: {{exc}}")
        traceback.print_exc()
        raise SystemExit(1)
"""


__all__ = ["ExecutionEngine"]
