from __future__ import annotations

from core.ai_generator import ParsedTestCase


class CypressCodeGenerator:
    """Generate production-style Cypress scripts in JS/TS."""

    def render(self, test_cases: list[ParsedTestCase], website_url: str, *, language: str = "javascript") -> str:
        lang = str(language or "javascript").strip().lower()
        generated_for = "TypeScript" if lang == "typescript" else "JavaScript"

        lines = [
            f"// CIPROO Professional Cypress Suite ({generated_for})",
            f"const BASE_URL = Cypress.env('BASE_URL') || {website_url!r};",
            "const DEFAULT_TIMEOUT = 12000;",
            "",
            "function runStep(step) {",
            "  const action = String(step.action || '').toLowerCase();",
            "  const selector = String(step.selector || 'body');",
            "  const value = String(step.value || '');",
            "  if (action === 'navigate') {",
            "    cy.visit(step.target || BASE_URL);",
            "    return;",
            "  }",
            "  if (action === 'scroll') {",
            "    cy.scrollTo('bottom');",
            "    return;",
            "  }",
            "  if (action === 'click') {",
            "    cy.get(selector, { timeout: DEFAULT_TIMEOUT }).first().click({ force: true });",
            "    return;",
            "  }",
            "  if (action === 'type') {",
            "    cy.get(selector, { timeout: DEFAULT_TIMEOUT }).first().clear().type(value, { delay: 0 });",
            "    return;",
            "  }",
            "  if (action === 'assert_visible') {",
            "    cy.get(selector, { timeout: DEFAULT_TIMEOUT }).first().should('be.visible');",
            "    return;",
            "  }",
            "}",
            "",
            "describe('CIPROO Generated Suite', () => {",
            "  beforeEach(() => {",
            "    cy.visit(BASE_URL);",
            "  });",
            "",
        ]
        for case in test_cases:
            case_title = f"{case.test_id} - {case.description}".replace("'", "\\'")
            lines.append(f"  it('{case_title}', () => {{")
            for step in case.steps:
                lines.append(
                    "    runStep({ "
                    f"action: {step.action!r}, selector: {step.selector!r}, value: {step.value!r}, rawStep: {step.raw_step!r} "
                    "});"
                )
            lines.append("  });")
            lines.append("")
        lines.append("});")
        return "\n".join(lines)
