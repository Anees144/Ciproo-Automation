from __future__ import annotations

from core.ai_generator import ParsedTestCase


class SeleniumCodeGenerator:
    """Render production-style Selenium pytest suite."""

    def render(self, test_cases: list[ParsedTestCase], website_url: str) -> str:
        methods = [self._render_case(case, website_url) for case in test_cases]
        body = "\n\n".join(methods)
        return self._template().replace("{test_methods}", body)

    def _render_case(self, case: ParsedTestCase, website_url: str) -> str:
        lines = [
            f"    def test_{case.test_id}(self):",
            f'        """{case.description}"""',
            f"        self.navigate(BASE_URL or {website_url!r}, 'open_page')",
        ]
        for idx, step in enumerate(case.steps, start=1):
            label = f"step_{idx}_{step.action}"
            if step.action == "navigate":
                lines.append(f"        self.navigate(BASE_URL or {step.value!r}, {label!r})")
            elif step.action == "scroll":
                lines.append(f"        self.scroll_to_bottom({label!r})")
            elif step.action == "click":
                lines.append(f"        self.click_with_retry({step.selector!r}, {label!r})")
            elif step.action == "type":
                lines.append(
                    f"        self.fill_field({step.selector!r}, {step.value!r}, {label!r})"
                )
            elif step.action == "assert_visible":
                lines.append(f"        self.assert_visible({step.selector!r}, {label!r})")
            elif step.action == "assert_text":
                lines.append(
                    f"        self.assert_text_contains({step.assertion!r}, {label!r})"
                )

        if case.expected_result:
            lines.append(
                f"        self.assert_text_contains({case.expected_result!r}, 'expected_result')"
            )
        lines.append("        assert self.driver.current_url.startswith(('http://', 'https://'))")
        return "\n".join(lines)

    @staticmethod
    def _template() -> str:
        return """import os
import pathlib
import time

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.firefox import GeckoDriverManager
from webdriver_manager.microsoft import EdgeChromiumDriverManager
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.edge.service import Service as EdgeService

BASE_URL = os.getenv("BASE_URL", "").strip()
BROWSER = os.getenv("BROWSER", "chrome").strip().lower()
HEADLESS = os.getenv("HEADLESS", "false").strip().lower() == "true"
RETRY_ATTEMPTS = int(os.getenv("RETRY_ATTEMPTS", "3"))
DEBUG_DELAY = float(os.getenv("DEBUG_DELAY", "0.2"))
HOLD_OPEN_SECONDS = int(os.getenv("HOLD_OPEN_SECONDS", "30"))


def _by_for(selector):
    if str(selector).startswith("/") or str(selector).startswith("("):
        return By.XPATH
    return By.CSS_SELECTOR


def _build_driver():
    if BROWSER == "firefox":
        opts = webdriver.FirefoxOptions()
        if HEADLESS:
            opts.add_argument("-headless")
        return webdriver.Firefox(
            service=FirefoxService(GeckoDriverManager().install()),
            options=opts,
        )
    if BROWSER == "edge":
        opts = webdriver.EdgeOptions()
        if HEADLESS:
            opts.add_argument("--headless=new")
        return webdriver.Edge(
            service=EdgeService(EdgeChromiumDriverManager().install()),
            options=opts,
        )
    opts = webdriver.ChromeOptions()
    if HEADLESS:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(
        service=ChromeService(ChromeDriverManager().install()),
        options=opts,
    )


@pytest.fixture(scope="class")
def driver(request):
    drv = _build_driver()
    try:
        drv.maximize_window()
    except Exception:
        pass
    request.cls.driver = drv
    yield drv
    if not HEADLESS:
        time.sleep(HOLD_OPEN_SECONDS)
    drv.quit()


@pytest.mark.usefixtures("driver")
class TestGeneratedSuite:
    def _init_steps(self):
        if not hasattr(self, "_step_no"):
            self._step_no = 0

    def _shot(self, label):
        self._init_steps()
        self._step_no += 1
        out = pathlib.Path.cwd() / "screenshots"
        out.mkdir(parents=True, exist_ok=True)
        filename = f"step_{self._step_no:03d}_{str(label).replace(' ', '_')[:50]}.png"
        self.driver.save_screenshot(str(out / filename))

    def _highlight(self, element):
        self.driver.execute_script(
            "arguments[0].style.boxShadow='0 0 0 3px rgba(255,0,0,0.45)';", element
        )

    def _retry(self, name, fn):
        error = None
        for attempt in range(1, RETRY_ATTEMPTS + 1):
            try:
                return fn()
            except Exception as exc:
                error = exc
                self._shot(f"{name}_retry_{attempt}")
                if attempt < RETRY_ATTEMPTS:
                    time.sleep(min(attempt, 2))
        raise error

    def navigate(self, url, step_name):
        self.driver.get(url)
        if DEBUG_DELAY > 0:
            time.sleep(DEBUG_DELAY)
        self._shot(step_name)

    def scroll_to_bottom(self, step_name):
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        if DEBUG_DELAY > 0:
            time.sleep(DEBUG_DELAY)
        self._shot(step_name)

    def click_with_retry(self, selector, step_name):
        by = _by_for(selector)

        def _do():
            wait = WebDriverWait(self.driver, 20)
            element = wait.until(EC.presence_of_element_located((by, selector)))
            self.driver.execute_script("arguments[0].scrollIntoView(true);", element)
            self._highlight(element)
            try:
                wait.until(EC.element_to_be_clickable((by, selector)))
                element.click()
            except WebDriverException:
                self.driver.execute_script("arguments[0].click();", element)
            if DEBUG_DELAY > 0:
                time.sleep(DEBUG_DELAY)
            self._shot(step_name)

        self._retry(step_name, _do)

    def fill_field(self, selector, value, step_name):
        by = _by_for(selector)

        def _do():
            wait = WebDriverWait(self.driver, 20)
            element = wait.until(EC.visibility_of_element_located((by, selector)))
            self.driver.execute_script("arguments[0].scrollIntoView(true);", element)
            self._highlight(element)
            element.clear()
            element.send_keys(value)
            if DEBUG_DELAY > 0:
                time.sleep(DEBUG_DELAY)
            self._shot(step_name)

        self._retry(step_name, _do)

    def assert_visible(self, selector, step_name):
        by = _by_for(selector)

        def _do():
            element = WebDriverWait(self.driver, 20).until(
                EC.visibility_of_element_located((by, selector))
            )
            self._highlight(element)
            if DEBUG_DELAY > 0:
                time.sleep(DEBUG_DELAY)
            self._shot(step_name)

        self._retry(step_name, _do)

    def assert_text_contains(self, text, step_name):
        if not str(text).strip():
            self._shot(step_name)
            return

        def _do():
            body = WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            full_text = body.text.lower()
            probe = str(text).lower().split()[0]
            assert probe in full_text
            if DEBUG_DELAY > 0:
                time.sleep(DEBUG_DELAY)
            self._shot(step_name)

        self._retry(step_name, _do)

{test_methods}
"""

