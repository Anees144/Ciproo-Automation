from __future__ import annotations

from core.ai_generator import ParsedTestCase


class PlaywrightCodeGenerator:
    """Generate production-style Playwright scripts in JS/TS."""

    def render(self, test_cases: list[ParsedTestCase], website_url: str, *, language: str = "typescript") -> str:
        lang = str(language or "typescript").strip().lower()
        use_typescript = lang == "typescript"
        generated_for = "TypeScript" if use_typescript else "JavaScript"

        lines = [
            "import { test, expect } from '@playwright/test';",
            "",
            f"// CIPROO Professional Playwright Suite ({generated_for})",
            f"const BASE_URL = process.env.BASE_URL || {website_url!r};",
            "const DEFAULT_TIMEOUT = 12000;",
            "",
            "async function runStep(page, step) {",
            "  const action = String(step.action || '').toLowerCase();",
            "  const selector = String(step.selector || 'body');",
            "  const value = String(step.value || '');",
            "  if (action === 'navigate') {",
            "    await page.goto(step.target || BASE_URL, { waitUntil: 'domcontentloaded' });",
            "    return;",
            "  }",
            "  if (action === 'scroll') {",
            "    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));",
            "    return;",
            "  }",
            "  const locator = page.locator(selector).first();",
            "  await expect(locator).toBeVisible({ timeout: DEFAULT_TIMEOUT });",
            "  if (action === 'click') {",
            "    await locator.click({ timeout: DEFAULT_TIMEOUT });",
            "    return;",
            "  }",
            "  if (action === 'type') {",
            "    await locator.fill(value, { timeout: DEFAULT_TIMEOUT });",
            "    return;",
            "  }",
            "  if (action === 'assert_visible') {",
            "    await expect(locator).toBeVisible({ timeout: DEFAULT_TIMEOUT });",
            "    return;",
            "  }",
            "}",
            "",
            "test.describe('CIPROO Generated Suite', () => {",
            "  test.beforeEach(async ({ page }) => {",
            "    page.setDefaultTimeout(DEFAULT_TIMEOUT);",
            "    await page.goto(BASE_URL, { waitUntil: 'domcontentloaded' });",
            "  });",
            "",
        ]
        for case in test_cases:
            case_title = f"{case.test_id} - {case.description}".replace("'", "\\'")
            lines.append(f"test('{case.test_id} - {case.description}', async ({'{'} page {'}'}) => {{")
            lines[-1] = f"  test('{case_title}', async ({'{'} page {'}'}) => {{"
            for step in case.steps:
                lines.append(
                    "    await runStep(page, { "
                    f"action: {step.action!r}, selector: {step.selector!r}, value: {step.value!r}, rawStep: {step.raw_step!r} "
                    "});"
                )
            lines.append("  });")
            lines.append("")
        lines.append("});")
        return "\n".join(lines)
