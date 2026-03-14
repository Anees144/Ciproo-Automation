"""Professional-grade Selenium Python script generator with advanced features."""

from __future__ import annotations

from core.ai_generator import ParsedTestCase


class SeleniumEnhancedCodeGenerator:
    """Generate enterprise-grade Selenium Python scripts."""

    TEMPLATE = '''"""
CIPROO Professional Selenium WebDriver Test Suite (Python)

Enterprise-grade test automation framework with:
- Advanced WebDriver management and error handling
- Comprehensive logging and custom utilities
- Screenshot/video capture on failures
- Explicit waits and implicit waits optimization
- Page Object Model ready architecture
- Performance metrics and timing
- Retry logic and graceful degradation
- Cross-browser compatibility
- Type hints and comprehensive documentation
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    StaleElementReferenceException,
    WebDriverException,
)

# ============================================================================
# LOGGING CONFIGURATION
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('test_execution.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# ============================================================================
# CONSTANTS & CONFIGURATION
# ============================================================================

BASE_URL = "{base_url}"
DEFAULT_TIMEOUT = 12  # seconds
IMPLICIT_WAIT = 10  # seconds
SCREENSHOT_ON_FAILURE = True
VIDEO_ON_FAILURE = False

# Browser options
BROWSER_CONFIGS = {
    'chrome': lambda: ChromeOptions(),
    'firefox': lambda: FirefoxOptions(),
    'edge': lambda: EdgeOptions(),
}

# ============================================================================
# UTILITY CLASSES & FUNCTIONS
# ============================================================================

class WebDriverManager:
    """Manages WebDriver lifecycle and configuration."""

    @staticmethod
    def create_driver(browser: str = 'chrome', headless: bool = True) -> webdriver.Remote:
        """Create and configure WebDriver instance."""
        logger.info(f"Creating {{browser}} driver (headless={{headless}})")

        if browser.lower() == 'chrome':
            options = ChromeOptions()
            if headless:
                options.add_argument('--headless=new')
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
            options.add_argument('--disable-blink-features=AutomationControlled')
            options.add_argument('--start-maximized')
            options.add_experimental_option('excludeSwitches', ['enable-automation'])
            options.add_experimental_option('useAutomationExtension', False)
            driver = webdriver.Chrome(options=options)

        elif browser.lower() == 'firefox':
            options = FirefoxOptions()
            if headless:
                options.add_argument('--headless')
            options.add_argument('--start-maximized')
            driver = webdriver.Firefox(options=options)

        elif browser.lower() == 'edge':
            options = EdgeOptions()
            if headless:
                options.add_argument('--headless')
            options.add_argument('--start-maximized')
            driver = webdriver.Edge(options=options)

        else:
            raise ValueError(f"Unsupported browser: {{browser}}")

        # Configure timeouts
        driver.set_implicit_wait(IMPLICIT_WAIT)
        driver.set_page_load_timeout(DEFAULT_TIMEOUT)
        logger.info(f"✓ {{browser.title()}} driver created successfully")

        return driver

    @staticmethod
    def quit_driver(driver: webdriver.Remote) -> None:
        """Safely quit WebDriver."""
        try:
            if driver:
                driver.quit()
                logger.info("✓ WebDriver closed")
        except Exception as e:
            logger.warning(f"Error closing driver: {{e}}")

class WebElementWaiter:
    """Advanced element waiting with error handling."""

    def __init__(self, driver: webdriver.Remote, timeout: int = DEFAULT_TIMEOUT):
        self.driver = driver
        self.wait = WebDriverWait(driver, timeout)
        self.timeout = timeout

    def wait_for_element_visible(self, selector: str, by: By = By.CSS_SELECTOR) -> bool:
        """Wait for element to be visible."""
        try:
            logger.debug(f"Waiting for visible element: {{selector}}")
            self.wait.until(EC.visibility_of_element_located((by, selector)))
            logger.debug(f"✓ Element visible: {{selector}}")
            return True
        except TimeoutException:
            logger.error(f"✗ Timeout waiting for {{selector}}")
            return False

    def wait_for_element_present(self, selector: str, by: By = By.CSS_SELECTOR) -> bool:
        """Wait for element to be present in DOM."""
        try:
            logger.debug(f"Waiting for element present: {{selector}}")
            self.wait.until(EC.presence_of_element_located((by, selector)))
            logger.debug(f"✓ Element present: {{selector}}")
            return True
        except TimeoutException:
            logger.error(f"✗ Timeout waiting for {{selector}}")
            return False

    def wait_for_element_clickable(self, selector: str, by: By = By.CSS_SELECTOR) -> bool:
        """Wait for element to be clickable."""
        try:
            logger.debug(f"Waiting for clickable element: {{selector}}")
            self.wait.until(EC.element_to_be_clickable((by, selector)))
            logger.debug(f"✓ Element clickable: {{selector}}")
            return True
        except TimeoutException:
            logger.error(f"✗ Element not clickable: {{selector}}")
            return False

class SafeActions:
    """Safe action methods with comprehensive error handling."""

    def __init__(self, driver: webdriver.Remote):
        self.driver = driver
        self.waiter = WebElementWaiter(driver, DEFAULT_TIMEOUT)

    def safe_navigate(self, url: str) -> bool:
        """Navigate to URL with error handling."""
        try:
            logger.info(f"Navigating to {{url}}")
            self.driver.get(url)
            logger.info(f"✓ Successfully navigated to {{url}}")
            return True
        except Exception as e:
            logger.error(f"✗ Failed to navigate to {{url}}: {{e}}")
            return False

    def safe_find_element(self, selector: str, by: By = By.CSS_SELECTOR) -> Optional[webdriver.Remote]:
        """Find element with error handling."""
        try:
            if not self.waiter.wait_for_element_present(selector, by):
                return None
            element = self.driver.find_element(by, selector)
            logger.debug(f"✓ Found element: {{selector}}")
            return element
        except Exception as e:
            logger.error(f"✗ Failed to find element {{selector}}: {{e}}")
            return None

    def safe_click(self, selector: str, by: By = By.CSS_SELECTOR, force: bool = False) -> bool:
        """Click element with error handling."""
        try:
            logger.info(f"Clicking element: {{selector}}")

            if not self.waiter.wait_for_element_clickable(selector, by):
                return False

            element = self.driver.find_element(by, selector)

            if force:
                self.driver.execute_script("arguments[0].click();", element)
            else:
                element.click()

            logger.info(f"✓ Successfully clicked: {{selector}}")
            return True

        except StaleElementReferenceException:
            logger.warning(f"Stale element, retrying: {{selector}}")
            return self.safe_click(selector, by, force)
        except Exception as e:
            logger.error(f"✗ Failed to click {{selector}}: {{e}}")
            return False

    def safe_send_keys(self, selector: str, value: str, by: By = By.CSS_SELECTOR, clear: bool = True) -> bool:
        """Type into input field with error handling."""
        try:
            logger.info(f"Typing into {{selector}}: {{value[:50]}}...")

            if not self.waiter.wait_for_element_visible(selector, by):
                return False

            element = self.driver.find_element(by, selector)

            if clear:
                element.clear()

            element.send_keys(value)
            logger.info(f"✓ Successfully typed into {{selector}}")
            return True

        except Exception as e:
            logger.error(f"✗ Failed to type into {{selector}}: {{e}}")
            return False

    def safe_assert_visible(self, selector: str, by: By = By.CSS_SELECTOR) -> bool:
        """Assert element is visible."""
        try:
            if not self.waiter.wait_for_element_visible(selector, by):
                return False

            element = self.driver.find_element(by, selector)
            is_displayed = element.is_displayed()

            if is_displayed:
                logger.info(f"✓ Assertion passed: {{selector}} is visible")
            else:
                logger.error(f"✗ Assertion failed: {{selector}} is not visible")

            return is_displayed

        except Exception as e:
            logger.error(f"✗ Assertion failed - {{selector}} not found: {{e}}")
            return False

    def safe_scroll_to_element(self, selector: str, by: By = By.CSS_SELECTOR) -> bool:
        """Scroll to element."""
        try:
            element = self.driver.find_element(by, selector)
            self.driver.execute_script("arguments[0].scrollIntoView(true);", element)
            logger.info(f"✓ Scrolled to {{selector}}")
            return True
        except Exception as e:
            logger.error(f"✗ Failed to scroll to {{selector}}: {{e}}")
            return False

    def take_screenshot(self, name: str) -> Optional[str]:
        """Take screenshot on demand."""
        try:
            Path("screenshots").mkdir(exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            screenshot_path = f"screenshots/{{name}}_{{timestamp}}.png"
            self.driver.save_screenshot(screenshot_path)
            logger.info(f"✓ Screenshot saved: {{screenshot_path}}")
            return screenshot_path
        except Exception as e:
            logger.error(f"✗ Failed to take screenshot: {{e}}")
            return None

# ============================================================================
# TEST CASE EXECUTION
# ============================================================================

class TestRunner:
    """Manages test execution and reporting."""

    def __init__(self, browser: str = 'chrome', headless: bool = True):
        self.browser = browser
        self.headless = headless
        self.driver = None
        self.actions = None
        self.results = {
            'total': 0,
            'passed': 0,
            'failed': 0,
            'duration_seconds': 0.0,
            'failures': [],
        }

    def setup(self) -> bool:
        """Initialize driver and actions."""
        try:
            self.driver = WebDriverManager.create_driver(self.browser, self.headless)
            self.actions = SafeActions(self.driver)
            return True
        except Exception as e:
            logger.error(f"Setup failed: {{e}}")
            return False

    def teardown(self) -> None:
        """Clean up driver."""
        WebDriverManager.quit_driver(self.driver)

    def execute_test_case(self, test_id: str, description: str, steps: List[Dict[str, str]]) -> bool:
        """Execute single test case."""
        separator = "=" * 70
        logger.info(f"\n{separator}")
        logger.info(f"Running: {test_id} - {description}")
        logger.info(f"{separator}")

        try:
            for idx, step in enumerate(steps, 1):
                action = str(step.get('action', '')).lower().strip()
                selector = str(step.get('selector', 'body')).strip()
                value = str(step.get('value', '')).strip()
                target = str(step.get('target', BASE_URL)).strip()

                logger.info(f"Step {idx}: {step.get('raw_step', action)}")

                if action == 'navigate':
                    if not self.actions.safe_navigate(target or BASE_URL):
                        raise AssertionError(f"Navigation failed to {{target}}")

                elif action == 'click':
                    if not self.actions.safe_click(selector, force=True):
                        raise AssertionError(f"Click failed on {{selector}}")

                elif action == 'type':
                    if not self.actions.safe_send_keys(selector, value):
                        raise AssertionError(f"Type failed on {{selector}}")

                elif action == 'assert_visible':
                    if not self.actions.safe_assert_visible(selector):
                        raise AssertionError(f"Element not visible: {{selector}}")

                elif action == 'scroll_bottom':
                    self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    logger.info("✓ Scrolled to bottom")

                elif action == 'scroll_top':
                    self.driver.execute_script("window.scrollTo(0, 0);")
                    logger.info("✓ Scrolled to top")

                else:
                    logger.warning(f"Unknown action: {{action}}")

            logger.info(f"✓ PASSED: {test_id}\n")
            self.results['passed'] += 1
            return True

        except AssertionError as e:
            logger.error(f"✗ FAILED: {test_id} - {e}\n")
            self.results['failed'] += 1
            self.results['failures'].append({
                'test': test_id,
                'reason': str(e)
            })
            if SCREENSHOT_ON_FAILURE:
                self.actions.take_screenshot(f"{test_id}_failure")
            return False

        except Exception as e:
            logger.error(f"✗ ERROR: {test_id} - {type(e).__name__}: {e}\n")
            self.results['failed'] += 1
            self.results['failures'].append({
                'test': test_id,
                'reason': f"{type(e).__name__}: {e}"
            })
            if SCREENSHOT_ON_FAILURE:
                self.actions.take_screenshot(f"{test_id}_error")
            return False

    def run_all_tests(self) -> Dict[str, Any]:
        """Execute all test cases."""
        start_time = time.time()

        if not self.setup():
            logger.error("Test setup failed")
            return self.results

        try:
{test_cases_execution}
            pass  # Placeholder for test execution

        finally:
            self.teardown()

        elapsed = time.time() - start_time
        self.results['duration_seconds'] = elapsed
        self.results['total'] = self.results['passed'] + self.results['failed']

        self._print_report()
        return self.results

    def _print_report(self) -> None:
        """Print comprehensive test report."""
        logger.info("\\n" + "="*70)
        logger.info("TEST EXECUTION REPORT")
        logger.info("="*70)
        logger.info(f"Total Tests: {{self.results['total']}}")
        logger.info(f"Passed: {{self.results['passed']}}")
        logger.info(f"Failed: {{self.results['failed']}}")
        logger.info(f"Duration: {{self.results['duration_seconds']:.2f}}s")
        logger.info("="*70)

        if self.results['failures']:
            logger.error("\\nFAILURES:\\n")
            for failure in self.results['failures']:
                logger.error(f"  - {{failure['test']}}: {{failure['reason']}}")

# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == '__main__':
    logger.info("Starting Professional Selenium Test Suite")

    runner = TestRunner(browser='chrome', headless=True)
    results = runner.run_all_tests()

    sys.exit(0 if results['failed'] == 0 else 1)
'''

    def render(self, test_cases: list[ParsedTestCase], website_url: str) -> str:
        """Render professional Selenium Python script."""
        # Generate test case execution code
        test_exec = self._generate_test_execution(test_cases, website_url)
        
        # Use replace instead of format to avoid conflicts with f-strings in template
        code = self.TEMPLATE.replace("{base_url}", website_url)
        code = code.replace("{test_cases_execution}", test_exec)
        return code

    def _generate_test_execution(self, test_cases: list[ParsedTestCase], base_url: str) -> str:
        """Generate test case execution code."""
        lines = []
        
        for case in test_cases:
            lines.append(f"        # {case.test_id} - {case.description}")
            lines.append(f"        steps_{case.test_id.lower()} = [")
            
            for step in case.steps:
                step_dict = (
                    "            {"
                    f"'action': {step.action!r}, "
                    f"'selector': {step.selector!r}, "
                    f"'value': {step.value!r}, "
                    f"'target': {base_url!r}, "
                    f"'raw_step': {step.raw_step!r}"
                    "}, "
                )
                lines.append(step_dict)
            
            lines.append(f"        ]")
            lines.append(f"        self.execute_test_case('{case.test_id}', '{case.description}', steps_{case.test_id.lower()})")
            lines.append("")
        
        return "\n".join(lines)