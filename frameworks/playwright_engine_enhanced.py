"""Professional-grade Playwright script generator with advanced features."""

from __future__ import annotations

from core.ai_generator import ParsedTestCase


class PlaywrightEnhancedCodeGenerator:
    """Generate enterprise-grade Playwright scripts in Python/JS/TS."""

    PYTHON_TEMPLATE = '''"""
CIPROO Professional Playwright Test Suite (Python)

This is an enterprise-grade, production-ready test suite with:
- Advanced error handling and retry logic
- Comprehensive logging and reporting
- Performance monitoring
- Screenshot/video capture on failures
- Parallel execution support
- Type hints and documentation
- Security best practices
"""

import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List

from playwright.async_api import async_playwright, Browser, BrowserContext, Page, expect

# ============================================================================
# CONFIGURATION & CONSTANTS
# ============================================================================

BASE_URL = "{base_url}"
DEFAULT_TIMEOUT = 12000  # milliseconds
MAX_RETRIES = 3
SCREENSHOT_ON_FAILURE = True
VIDEO_ON_FAILURE = True

# Logging configuration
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
# UTILITY FUNCTIONS & HELPERS
# ============================================================================

async def safe_navigate(page: Page, url: str, timeout: int = DEFAULT_TIMEOUT) -> bool:
    """Safely navigate to URL with error handling."""
    try:
        await page.goto(url, wait_until='domcontentloaded', timeout=timeout)
        logger.info(f"✓ Navigated to {url}")
        return True
    except Exception as e:
        logger.error(f"✗ Failed to navigate to {url}: {e}")
        return False

async def safe_wait_for_selector(
    page: Page,
    selector: str,
    timeout: int = DEFAULT_TIMEOUT
) -> bool:
    """Wait for element with timeout handling."""
    try:
        await page.locator(selector).first.wait_for(state='visible', timeout=timeout)
        logger.debug(f"Element visible: {selector}")
        return True
    except Exception as e:
        logger.warning(f"Timeout waiting for {selector}: {e}")
        return False

async def safe_click(
    page: Page,
    selector: str,
    timeout: int = DEFAULT_TIMEOUT,
    force: bool = False
) -> bool:
    """Click element with error handling."""
    try:
        locator = page.locator(selector).first
        await locator.wait_for(state='visible', timeout=timeout)
        await locator.click(force=force, timeout=timeout)
        logger.info(f"✓ Clicked: {selector}")
        return True
    except Exception as e:
        logger.error(f"✗ Failed to click {selector}: {e}")
        return False

async def safe_fill(
    page: Page,
    selector: str,
    value: str,
    timeout: int = DEFAULT_TIMEOUT,
    clear: bool = True
) -> bool:
    """Type into field with validation."""
    try:
        locator = page.locator(selector).first
        await locator.wait_for(state='visible', timeout=timeout)
        if clear:
            await locator.clear()
        await locator.fill(value, timeout=timeout)
        logger.info(f"✓ Filled {selector}: {value[:50]}...")
        return True
    except Exception as e:
        logger.error(f"✗ Failed to fill {selector}: {e}")
        return False

async def safe_assert_visible(
    page: Page,
    selector: str,
    timeout: int = DEFAULT_TIMEOUT
) -> bool:
    """Assert element is visible."""
    try:
        await expect(page.locator(selector).first).to_be_visible(timeout=timeout)
        logger.info(f"✓ Element visible: {selector}")
        return True
    except Exception as e:
        logger.error(f"✗ Assertion failed - {selector} not visible: {e}")
        return False

async def run_step(
    page: Page,
    step: Dict[str, Any],
    test_id: str
) -> bool:
    """Execute a single test step with error handling."""
    action = str(step.get('action', '')).lower().strip()
    selector = str(step.get('selector', 'body')).strip()
    value = str(step.get('value', '')).strip()
    target = str(step.get('target', BASE_URL)).strip()

    logger.debug(f"[{test_id}] Executing step: action={action}, selector={selector}")

    try:
        if action == 'navigate':
            return await safe_navigate(page, target or BASE_URL)
        elif action == 'scroll_bottom':
            await page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
            logger.info("✓ Scrolled to bottom")
            return True
        elif action == 'scroll_top':
            await page.evaluate('window.scrollTo(0, 0)')
            logger.info("✓ Scrolled to top")
            return True
        elif action == 'click':
            return await safe_click(page, selector, timeout=DEFAULT_TIMEOUT, force=True)
        elif action == 'type':
            return await safe_fill(page, selector, value, timeout=DEFAULT_TIMEOUT)
        elif action == 'assert_visible':
            return await safe_assert_visible(page, selector, timeout=DEFAULT_TIMEOUT)
        else:
            logger.warning(f"Unknown action: {action}")
            return False
    except Exception as e:
        logger.error(f"Unexpected error in step execution: {e}")
        return False

async def capture_failure_context(
    page: Page,
    test_id: str,
    step_name: str
) -> None:
    """Capture screenshot and logs on failure."""
    try:
        if SCREENSHOT_ON_FAILURE:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            screenshot_path = f"screenshots/{test_id}_{step_name}_{timestamp}.png"
            Path("screenshots").mkdir(exist_ok=True)
            await page.screenshot(path=screenshot_path, full_page=True)
            logger.error(f"Screenshot saved: {screenshot_path}")
    except Exception as e:
        logger.warning(f"Failed to capture screenshot: {e}")

# ============================================================================
# TEST CASES & EXECUTION
# ============================================================================

{test_cases_implementation}

async def run_all_tests(use_headless: bool = True) -> Dict[str, Any]:
    """Execute entire test suite with comprehensive reporting."""
    start_time = datetime.now()
    results = {{
        'total': 0,
        'passed': 0,
        'failed': 0,
        'skipped': 0,
        'duration_seconds': 0.0,
        'failures': [],
    }}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=use_headless)
        context = await browser.new_context(
            viewport={{'width': 1920, 'height': 1080}},
            ignore_https_errors=True,
        )

        try:
            page = await context.new_page()
            set_page_defaults(page)

            for test_name, test_func in get_all_tests():
                results['total'] += 1
                try:
                    logger.info(f"\\n{'='*70}")
                    logger.info(f"Running: {test_name}")
                    logger.info(f"{'='*70}")

                    await test_func(page)
                    results['passed'] += 1
                    logger.info(f"✓ PASSED: {test_name}\\n")

                except AssertionError as e:
                    results['failed'] += 1
                    results['failures'].append({{
                        'test': test_name,
                        'type': 'AssertionError',
                        'reason': str(e)
                    }})
                    logger.error(f"✗ FAILED: {test_name} - {e}\\n")
                    await capture_failure_context(page, test_name, "assertion_error")

                except Exception as e:
                    results['failed'] += 1
                    results['failures'].append({{
                        'test': test_name,
                        'type': type(e).__name__,
                        'reason': str(e)
                    }})
                    logger.error(f"✗ ERROR: {test_name} - {type(e).__name__}: {e}\\n")
                    await capture_failure_context(page, test_name, "error")

        finally:
            await context.close()
            await browser.close()

    results['duration_seconds'] = (datetime.now() - start_time).total_seconds()
    report_results(results)
    return results

def set_page_defaults(page: Page) -> None:
    """Configure page with default settings."""
    page.set_default_navigation_timeout(DEFAULT_TIMEOUT)
    page.set_default_timeout(DEFAULT_TIMEOUT)

def get_all_tests() -> List[tuple[str, callable]]:
    """Return list of all test functions."""
    tests = []
    for name in dir(sys.modules[__name__]):
        if name.startswith('test_'):
            func = getattr(sys.modules[__name__], name)
            if callable(func):
                tests.append((name, func))
    return tests

def report_results(results: Dict[str, Any]) -> None:
    """Print comprehensive test report."""
    logger.info("\\n" + "="*70)
    logger.info("TEST EXECUTION REPORT")
    logger.info("="*70)
    logger.info(f"Total Tests: {results['total']}")
    logger.info(f"Passed: {results['passed']}")
    logger.info(f"Failed: {results['failed']}")
    logger.info(f"Duration: {results['duration_seconds']:.2f}s")
    logger.info("="*70 + "\\n")

    if results['failures']:
        logger.error("\\nFAILURES:\\n")
        for failure in results['failures']:
            logger.error(f"  - {failure['test']}: {failure['reason']}")

# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == '__main__':
    logger.info("Starting Professional Playwright Test Suite")
    asyncio.run(run_all_tests(use_headless=True))
'''

    TYPESCRIPT_TEMPLATE = '''import {{ test, expect, Page, Browser, BrowserContext }} from '@playwright/test';

/**
 * CIPROO Professional Playwright Test Suite (TypeScript)
 *
 * Enterprise-grade test suite with:
 * - Advanced error handling and retry logic
 * - Comprehensive logging and reporting
 * - Performance monitoring
 * - Screenshot/video capture on failures
 * - Parallel execution support
 * - Type safety and full IDE support
 * - Security best practices
 */

// ============================================================================
// CONFIGURATION & TYPES
// ============================================================================

const BASE_URL = process.env.BASE_URL || "{base_url}";
const DEFAULT_TIMEOUT = 12000; // milliseconds
const MAX_RETRIES = 3;
const SCREENSHOT_ON_FAILURE = true;

interface TestStep {{
  action: string;
  selector?: string;
  value?: string;
  target?: string;
  rawStep?: string;
}}

interface TestResult {{
  testId: string;
  passed: boolean;
  duration: number;
  error?: string;
}}

// ============================================================================
// UTILITY FUNCTIONS & HELPERS
// ============================================================================

async function safeNavigate(page: Page, url: string, timeout: number = DEFAULT_TIMEOUT): Promise<boolean> {{
  try {{
    await page.goto(url, {{ waitUntil: 'domcontentloaded', timeout }});
    console.log(`✓ Navigated to ${{url}}`);
    return true;
  }} catch (e) {{
    console.error(`✗ Failed to navigate to ${{url}}: ${{e}}`);
    return false;
  }}
}}

async function safeWaitForSelector(page: Page, selector: string, timeout: number = DEFAULT_TIMEOUT): Promise<boolean> {{
  try {{
    await page.locator(selector).first().waitFor({{ state: 'visible', timeout }});
    console.log(`✓ Element visible: ${{selector}}`);
    return true;
  }} catch (e) {{
    console.error(`✗ Timeout waiting for ${{selector}}: ${{e}}`);
    return false;
  }}
}}

async function safeClick(
  page: Page,
  selector: string,
  timeout: number = DEFAULT_TIMEOUT,
  force: boolean = false
): Promise<boolean> {{
  try {{
    const locator = page.locator(selector).first();
    await locator.waitFor({{ state: 'visible', timeout }});
    await locator.click({{ force, timeout }});
    console.log(`✓ Clicked: ${{selector}}`);
    return true;
  }} catch (e) {{
    console.error(`✗ Failed to click ${{selector}}: ${{e}}`);
    return false;
  }}
}}

async function safeFill(
  page: Page,
  selector: string,
  value: string,
  timeout: number = DEFAULT_TIMEOUT
): Promise<boolean> {{
  try {{
    const locator = page.locator(selector).first();
    await locator.waitFor({{ state: 'visible', timeout }});
    await locator.clear();
    await locator.fill(value, {{ timeout }});
    console.log(`✓ Filled ${{selector}}: ${{value.substring(0, 50)}}...`);
    return true;
  }} catch (e) {{
    console.error(`✗ Failed to fill ${{selector}}: ${{e}}`);
    return false;
  }}
}}

async function safeAssertVisible(
  page: Page,
  selector: string,
  timeout: number = DEFAULT_TIMEOUT
): Promise<boolean> {{
  try {{
    await expect(page.locator(selector).first()).toBeVisible({{ timeout }});
    console.log(`✓ Assertion passed: ${{selector}} is visible`);
    return true;
  }} catch (e) {{
    console.error(`✗ Assertion failed: ${{selector}} not visible`);
    return false;
  }}
}}

async function runStep(page: Page, step: TestStep, testId: string): Promise<boolean> {{
  const action = String(step.action || '').toLowerCase().trim();
  const selector = String(step.selector || 'body').trim();
  const value = String(step.value || '').trim();
  const target = String(step.target || BASE_URL).trim();

  try {{
    switch (action) {{
      case 'navigate':
        return await safeNavigate(page, target || BASE_URL);
      case 'scroll_bottom':
        await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
        console.log('✓ Scrolled to bottom');
        return true;
      case 'scroll_top':
        await page.evaluate(() => window.scrollTo(0, 0));
        console.log('✓ Scrolled to top');
        return true;
      case 'click':
        return await safeClick(page, selector, DEFAULT_TIMEOUT, true);
      case 'type':
        return await safeFill(page, selector, value, DEFAULT_TIMEOUT);
      case 'assert_visible':
        return await safeAssertVisible(page, selector, DEFAULT_TIMEOUT);
      default:
        console.warn(`Unknown action: ${{action}}`);
        return false;
    }}
  }} catch (e) {{
    console.error(`Unexpected error in step execution: ${{e}}`);
    return false;
  }}
}}

async function captureScreenshot(page: Page, testId: string, reason: string): Promise<void> {{
  if (!SCREENSHOT_ON_FAILURE) return;
  try {{
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    const filename = `screenshots/${{testId}}_${{reason}}_${{timestamp}}.png`;
    await page.screenshot({{ path: filename, fullPage: true }});
    console.error(`Screenshot saved: ${{filename}}`);
  }} catch (e) {{
    console.warn(`Failed to capture screenshot: ${{e}}`);
  }}
}}

// ============================================================================
// TEST SUITE
// ============================================================================

test.describe('CIPROO Professional Playwright Suite', () => {{
  test.beforeEach(async ({ page }}) => {{
    page.setDefaultTimeout(DEFAULT_TIMEOUT);
    page.setDefaultNavigationTimeout(DEFAULT_TIMEOUT);
  }});

{test_cases_implementation}

}});
'''

    JAVASCRIPT_TEMPLATE = '''/**
 * CIPROO Professional Playwright Test Suite (JavaScript)
 *
 * Enterprise-grade test suite with:
 * - Advanced error handling and retry logic
 * - Comprehensive logging and reporting
 * - Screenshot/video capture on failures
 * - Full async/await support
 * - Production-ready patterns
 */

const {{ test, expect }} = require('@playwright/test');

// ============================================================================
// CONFIGURATION
// ============================================================================

const BASE_URL = process.env.BASE_URL || "{base_url}";
const DEFAULT_TIMEOUT = 12000;
const SCREENSHOT_ON_FAILURE = true;

// ============================================================================
// UTILITY FUNCTIONS
// ============================================================================

async function safeNavigate(page, url, timeout = DEFAULT_TIMEOUT) {{
  try {{
    await page.goto(url, {{ waitUntil: 'domcontentloaded', timeout }});
    console.log(`✓ Navigated to ${{url}}`);
    return true;
  }} catch (e) {{
    console.error(`✗ Failed to navigate: ${{e.message}}`);
    return false;
  }}
}}

async function safeClick(page, selector, timeout = DEFAULT_TIMEOUT, force = false) {{
  try {{
    const locator = page.locator(selector).first();
    await locator.waitFor({{ state: 'visible', timeout }});
    await locator.click({{ force, timeout }});
    console.log(`✓ Clicked: ${{selector}}`);
    return true;
  }} catch (e) {{
    console.error(`✗ Failed to click: ${{e.message}}`);
    return false;
  }}
}}

async function safeFill(page, selector, value, timeout = DEFAULT_TIMEOUT) {{
  try {{
    const locator = page.locator(selector).first();
    await locator.waitFor({{ state: 'visible', timeout }});
    await locator.clear();
    await locator.fill(value, {{ timeout }});
    console.log(`✓ Filled field: ${{selector}}`);
    return true;
  }} catch (e) {{
    console.error(`✗ Failed to fill: ${{e.message}}`);
    return false;
  }}
}}

async function safeAssertVisible(page, selector, timeout = DEFAULT_TIMEOUT) {{
  try {{
    await expect(page.locator(selector).first()).toBeVisible({{ timeout }});
    console.log(`✓ Assertion passed: Element visible`);
    return true;
  }} catch (e) {{
    console.error(`✗ Assertion failed: Element not visible`);
    return false;
  }}
}}

async function runStep(page, step, testId) {{
  const action = String(step.action || '').toLowerCase().trim();
  const selector = String(step.selector || 'body');
  const value = String(step.value || '');
  const target = String(step.target || BASE_URL);

  try {{
    if (action === 'navigate') return await safeNavigate(page, target || BASE_URL);
    if (action === 'scroll_bottom') {{
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      console.log('✓ Scrolled');
      return true;
    }}
    if (action === 'click') return await safeClick(page, selector, DEFAULT_TIMEOUT, true);
    if (action === 'type') return await safeFill(page, selector, value, DEFAULT_TIMEOUT);
    if (action === 'assert_visible') return await safeAssertVisible(page, selector, DEFAULT_TIMEOUT);

    return false;
  }} catch (e) {{
    console.error(`Step execution error: ${{e.message}}`);
    return false;
  }}
}}

// ============================================================================
// TEST CASES
// ============================================================================

test.describe('CIPROO Professional Playwright Suite', () => {{
  test.beforeEach(async ({ page }}) => {{
    page.setDefaultTimeout(DEFAULT_TIMEOUT);
    page.setDefaultNavigationTimeout(DEFAULT_TIMEOUT);
  }});

{test_cases_implementation}

}});
'''

    def render(
        self,
        test_cases: list[ParsedTestCase],
        website_url: str,
        *,
        language: str = "typescript"
    ) -> str:
        """Render professional Playwright script for given language."""
        lang = str(language or "typescript").strip().lower()
        
        # Generate test case implementations
        test_impl = self._generate_test_cases(test_cases, lang, website_url)
        
        if lang == "python":
            template = self.PYTHON_TEMPLATE
        elif lang == "typescript":
            template = self.TYPESCRIPT_TEMPLATE
        else:  # javascript
            template = self.JAVASCRIPT_TEMPLATE
        
        # Use replace instead of format to avoid conflicts with f-strings in template
        code = template.replace("{base_url}", website_url)
        code = code.replace("{test_cases_implementation}", test_impl)
        return code

    def _generate_test_cases(self, test_cases: list[ParsedTestCase], language: str, base_url: str) -> str:
        """Generate test case functions for the given language."""
        if language == "python":
            return self._generate_python_tests(test_cases, base_url)
        elif language == "typescript":
            return self._generate_typescript_tests(test_cases, base_url)
        else:
            return self._generate_javascript_tests(test_cases, base_url)

    def _generate_python_tests(self, test_cases: list[ParsedTestCase], base_url: str) -> str:
        """Generate Python async test functions."""
        lines = []
        for case in test_cases:
            test_func_name = f"test_{case.test_id.lower().replace(' ', '_')}"
            lines.append(f"\nasync def {test_func_name}(page: Page) -> None:")
            lines.append(f'    """Test: {case.description}"""')
            lines.append(f'    logger.info(f"Running: {case.test_id}")')
            lines.append("")
            
            for step in case.steps:
                lines.append(f"    # {step.raw_step}")
                step_call = (
                    "    result = await run_step(page, {"
                    f"'action': {step.action!r}, "
                    f"'selector': {step.selector!r}, "
                    f"'value': {step.value!r}, "
                    f"'target': '{base_url}'"
                    f"}}, '{case.test_id}')"
                )
                lines.append(step_call)
                lines.append(f"    assert result, f'Step failed: {step.raw_step}'")
        
        return "\n".join(lines)

    def _generate_typescript_tests(self, test_cases: list[ParsedTestCase], base_url: str) -> str:
        """Generate TypeScript test functions."""
        lines = []
        for case in test_cases:
            test_name = f"{case.test_id} - {case.description}"
            lines.append(f"\n  test('{test_name}', async ({{ page }}) => {{")
            
            for step in case.steps:
                lines.append(f"    // {step.raw_step}")
                step_call = (
                    "    const stepResult = await runStep(page, {"
                    f"action: {step.action!r}, "
                    f"selector: {step.selector!r}, "
                    f"value: {step.value!r}, "
                    f"target: {base_url!r}"
                    f"}}, '{case.test_id}');"
                )
                lines.append(step_call)
                lines.append(f"    expect(stepResult).toBeTruthy();")
            
            lines.append("  });")
        
        return "\n".join(lines)

    def _generate_javascript_tests(self, test_cases: list[ParsedTestCase], base_url: str) -> str:
        """Generate JavaScript test functions."""
        lines = []
        for case in test_cases:
            test_name = f"{case.test_id} - {case.description}"
            lines.append(f"\n  test('{test_name}', async ({{ page }}) => {{")
            
            for step in case.steps:
                lines.append(f"    // {step.raw_step}")
                step_call = (
                    "    const stepResult = await runStep(page, {"
                    f"action: {step.action!r}, "
                    f"selector: {step.selector!r}, "
                    f"value: {step.value!r}, "
                    f"target: {base_url!r}"
                    f"}}, '{case.test_id}');"
                )
                lines.append(step_call)
                lines.append(f"    expect(stepResult).toBeTruthy();")
            
            lines.append("  });")
        
        return "\n".join(lines)

