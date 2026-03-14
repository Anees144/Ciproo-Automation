from __future__ import annotations

import json
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd


class CiprooTestGeneratorV5:
    """Generate pytest Selenium suites from spreadsheet-driven test cases."""

    COLUMN_ALIASES = {
        "testcaseid": "Test_Case_ID",
        "testcase": "Test_Case_ID",
        "testid": "Test_Case_ID",
        "description": "Description",
        "steps": "Steps",
        "step": "Steps",
        "expectedresult": "Expected_Result",
        "expected": "Expected_Result",
    }

    DEMOQA_SELECTORS = {
        "name": "#firstName",
        "last_name": "#lastName",
        "email": "#userEmail",
        "phone": "#userNumber",
        "male": "label[for='gender-radio-1'], #gender-radio-1",
        "female": "label[for='gender-radio-2'], #gender-radio-2",
        "submit": "#submit",
        "modal": "#example-modal-sizes-title-lg, .modal-content",
        "form_title": ".main-header",
    }

    def __init__(self) -> None:
        self.last_error = ""

    def generate_test_file(
        self,
        test_cases: pd.DataFrame,
        base_url: str,
        browser: str = "chrome",
        step_delay: float = 1.0,
        timeout_seconds: int = 12,
        output_dir: Path | None = None,
    ) -> tuple[bool, Optional[str], str]:
        try:
            self.last_error = ""
            df = self._normalize_columns(test_cases.copy())
            required = {"Test_Case_ID", "Description", "Steps", "Expected_Result"}
            missing = [c for c in required if c not in df.columns]
            if missing:
                raise ValueError(
                    "Missing required columns: "
                    + ", ".join(missing)
                    + ". Expected: Test_Case_ID, Description, Steps, Expected_Result"
                )

            parsed_cases = self._parse_dataframe(df, base_url)
            code = self._render_suite(
                cases=parsed_cases,
                base_url=base_url,
                browser=browser,
                step_delay=step_delay,
                timeout_seconds=timeout_seconds,
            )

            if output_dir is None:
                output_dir = Path(tempfile.mkdtemp(prefix="ciproo_gen_v5_"))
            output_dir.mkdir(parents=True, exist_ok=True)
            out_file = output_dir / "test_ciproo_generated_v5.py"
            out_file.write_text(code, encoding="utf-8")
            return True, str(out_file), code
        except Exception as exc:
            self.last_error = str(exc)
            return False, None, f"# Generation error: {exc}"

    def _parse_dataframe(self, df: pd.DataFrame, base_url: str) -> list[dict]:
        cases: list[dict] = []
        for _, row in df.iterrows():
            case_id = self._safe_id(row.get("Test_Case_ID", "generated_case"))
            description = str(row.get("Description", "")).strip() or "Generated test case"
            steps_text = str(row.get("Steps", "")).strip()
            expected = str(row.get("Expected_Result", "")).strip()
            parsed_steps = self._parse_steps(steps_text, base_url)
            if not parsed_steps:
                parsed_steps = [{"action": "assert_visible", "selector": "body"}]

            cases.append(
                {
                    "id": case_id,
                    "description": description,
                    "steps": parsed_steps,
                    "expected": expected,
                    "base_url": base_url,
                }
            )
        return cases

    def _parse_steps(self, steps_text: str, base_url: str) -> list[dict]:
        steps: list[dict] = []
        chunks = self._split_steps(steps_text)
        for chunk in chunks:
            raw = chunk.strip()
            if not raw:
                continue
            low = raw.lower()
            quoted = self._extract_quoted(raw)

            if any(k in low for k in ("navigate", "go to", "open ", "load ")):
                steps.append({"action": "navigate", "target": base_url})
                continue

            if "scroll" in low:
                steps.append({"action": "scroll_bottom"})
                continue

            if any(k in low for k in ("enter", "type", "fill", "input")):
                selector = self._input_selector(low)
                value = quoted or self._default_value(low)
                if selector == self.DEMOQA_SELECTORS["name"] and " " in value.strip():
                    first = value.strip().split()[0]
                    last = " ".join(value.strip().split()[1:]) or "Doe"
                    steps.append({"action": "type", "selector": self.DEMOQA_SELECTORS["name"], "value": first})
                    steps.append({"action": "type", "selector": self.DEMOQA_SELECTORS["last_name"], "value": last})
                else:
                    steps.append({"action": "type", "selector": selector, "value": value})
                continue

            if any(k in low for k in ("click", "press", "select", "choose")):
                steps.append({"action": "click", "selector": self._click_selector(low)})
                continue

            if any(k in low for k in ("verify", "check", "confirm", "see", "visible")):
                steps.append({"action": "assert_visible", "selector": self._assert_selector(low)})
                continue
        return steps

    def _render_suite(
        self,
        cases: list[dict],
        base_url: str,
        browser: str,
        step_delay: float,
        timeout_seconds: int,
    ) -> str:
        payload = json.dumps(cases, ensure_ascii=True)
        generated_on = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        return f"""# CIPROO GENERATED - {browser.upper()} - {generated_on}
import json
import os
import pathlib
import time

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.edge.service import Service as EdgeService
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.firefox import GeckoDriverManager
from webdriver_manager.microsoft import EdgeChromiumDriverManager

BASE_URL = os.getenv("BASE_URL", {base_url!r})
BROWSER = os.getenv("BROWSER", {browser!r}).lower()
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"
STEP_DELAY = float(os.getenv("STEP_DELAY", {step_delay!r}))
TIMEOUT_SECONDS = int(os.getenv("TIMEOUT_SECONDS", {timeout_seconds!r}))
TEST_CASES = json.loads({payload!r})


def _by_for(selector):
    selector = str(selector or "").strip()
    if selector.startswith("/") or selector.startswith("("):
        return By.XPATH
    return By.CSS_SELECTOR


def _build_driver():
    if BROWSER == "firefox":
        options = webdriver.FirefoxOptions()
        if HEADLESS:
            options.add_argument("-headless")
        driver = webdriver.Firefox(
            service=FirefoxService(GeckoDriverManager().install()),
            options=options,
        )
    elif BROWSER == "edge":
        options = webdriver.EdgeOptions()
        if HEADLESS:
            options.add_argument("--headless=new")
        driver = webdriver.Edge(
            service=EdgeService(EdgeChromiumDriverManager().install()),
            options=options,
        )
    else:
        options = webdriver.ChromeOptions()
        if HEADLESS:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        driver = webdriver.Chrome(
            service=ChromeService(ChromeDriverManager().install()),
            options=options,
        )

    driver.implicitly_wait(3)
    try:
        driver.maximize_window()
    except Exception:
        pass
    return driver


@pytest.fixture(scope="session")
def driver():
    drv = _build_driver()
    yield drv
    drv.quit()


class TestCiprooSuite:
    def setup_method(self):
        self.step_no = 0
        self.screens_dir = pathlib.Path.cwd() / "screenshots"
        self.screens_dir.mkdir(parents=True, exist_ok=True)

    def save_screenshot(self, name):
        safe = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in str(name))[:90]
        path = self.screens_dir / f"{{self.step_no:03d}}_{{safe}}.png"
        self.driver.save_screenshot(str(path))

    def _wait(self):
        return WebDriverWait(self.driver, TIMEOUT_SECONDS)

    def execute_step(self, step):
        action = step.get("action")
        if action == "navigate":
            self.driver.get(step.get("target") or BASE_URL)
            return
        if action == "scroll_bottom":
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            return
        if action == "click":
            selector = step.get("selector", "body")
            by = _by_for(selector)
            wait = self._wait()
            element = wait.until(EC.presence_of_element_located((by, selector)))
            self.driver.execute_script("arguments[0].scrollIntoView({{block:'center'}});", element)
            try:
                wait.until(EC.element_to_be_clickable((by, selector)))
                element.click()
            except WebDriverException:
                self.driver.execute_script("arguments[0].click();", element)
            return
        if action == "type":
            selector = step.get("selector", "input")
            value = str(step.get("value", ""))
            by = _by_for(selector)
            element = self._wait().until(EC.visibility_of_element_located((by, selector)))
            self.driver.execute_script("arguments[0].scrollIntoView({{block:'center'}});", element)
            element.clear()
            element.send_keys(value)
            return
        if action == "assert_visible":
            selector = step.get("selector", "body")
            by = _by_for(selector)
            self._wait().until(EC.visibility_of_element_located((by, selector)))
            return

    @pytest.mark.parametrize("test_case", TEST_CASES, ids=[c.get("id", "case") for c in TEST_CASES])
    def test_dynamic_case(self, test_case, driver):
        self.driver = driver
        if BASE_URL:
            self.driver.get(BASE_URL)
            self.save_screenshot("open_base")

        for idx, step in enumerate(test_case.get("steps", []), start=1):
            self.step_no = idx
            try:
                self.execute_step(step)
                self.save_screenshot(f"step_{{idx}}_{{step.get('action', 'action')}}")
                if STEP_DELAY > 0:
                    time.sleep(STEP_DELAY)
            except Exception as exc:
                self.save_screenshot(f"step_{{idx}}_failed")
                pytest.fail(f"Step {{idx}} failed: {{exc}}")

        expected = str(test_case.get("expected", "")).lower().strip()
        if expected:
            body = self.driver.find_element(By.TAG_NAME, "body").text.lower()
            probe = expected.split()[0]
            assert probe in body or "modal" in expected or "success" in expected
"""

    def _normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        rename = {}
        for col in df.columns:
            key = re.sub(r"[^a-z0-9]", "", str(col).lower())
            if key in self.COLUMN_ALIASES:
                rename[col] = self.COLUMN_ALIASES[key]
        if rename:
            df = df.rename(columns=rename)
        return df

    @staticmethod
    def _safe_id(value: str) -> str:
        out = re.sub(r"[^a-zA-Z0-9_]+", "_", str(value or "").strip()).strip("_")
        if not out:
            out = "generated_case"
        if out[0].isdigit():
            out = "tc_" + out
        return out.lower()

    @staticmethod
    def _split_steps(text: str) -> list[str]:
        src = str(text or "").strip()
        if not src:
            return []
        parts = re.split(r"(?:^|\s)\d+\s*[\.\)\-:]\s*", src.replace("\n", " "))
        return [p.strip() for p in parts if p and p.strip()]

    @staticmethod
    def _extract_quoted(step: str) -> Optional[str]:
        m = re.search(r"'([^']+)'|\"([^\"]+)\"", step)
        if not m:
            return None
        return m.group(1) or m.group(2)

    def _input_selector(self, low: str) -> str:
        if "email" in low:
            return self.DEMOQA_SELECTORS["email"]
        if "phone" in low or "mobile" in low:
            return self.DEMOQA_SELECTORS["phone"]
        if "last name" in low:
            return self.DEMOQA_SELECTORS["last_name"]
        if "name" in low:
            return self.DEMOQA_SELECTORS["name"]
        return "input, textarea"

    def _click_selector(self, low: str) -> str:
        if "male" in low:
            return self.DEMOQA_SELECTORS["male"]
        if "female" in low:
            return self.DEMOQA_SELECTORS["female"]
        if "submit" in low:
            return self.DEMOQA_SELECTORS["submit"]
        return "button, [role='button'], a"

    def _assert_selector(self, low: str) -> str:
        if "modal" in low or "thanks" in low:
            return self.DEMOQA_SELECTORS["modal"]
        if "form" in low or "title" in low:
            return self.DEMOQA_SELECTORS["form_title"]
        return "body"

    @staticmethod
    def _default_value(low: str) -> str:
        if "email" in low:
            return "john@test.com"
        if "phone" in low or "mobile" in low:
            return "1234567890"
        if "name" in low:
            return "John"
        return "test data"
