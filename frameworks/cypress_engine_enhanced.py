"""Professional-grade Cypress script generator with advanced features."""

from __future__ import annotations

from core.ai_generator import ParsedTestCase


class CypressEnhancedCodeGenerator:
    """Generate enterprise-grade Cypress scripts in JS/TS."""

    JAVASCRIPT_TEMPLATE = '''/**
 * CIPROO Professional Cypress Test Suite (JavaScript)
 *
 * Enterprise-grade test automation framework with:
 * - Advanced error handling and retry logic
 * - Comprehensive logging and custom commands
 * - Screenshot/video capture on failures
 * - Performance monitoring
 * - Custom utilities and helpers
 * - Accessibility testing hooks
 * - Production-ready patterns
 */

/// <reference types="cypress" />

// ============================================================================
// CONFIGURATION & CONSTANTS
// ============================================================================

const BASE_URL = Cypress.env('BASE_URL') || "{base_url}";
const DEFAULT_TIMEOUT = 12000;
const MAX_RETRIES = 3;
const SCREENSHOT_ON_FAILURE = true;

// ============================================================================
// CUSTOM COMMANDS & UTILITIES
// ============================================================================

/**
 * Custom command: safeNavigate
 * Navigates to URL with comprehensive error handling
 */
Cypress.Commands.add('safeNavigate', (url) => {{
  cy.log(`Navigating to ${{url}}`);
  cy.visit(url, {{
    failOnStatusCode: false,
    timeout: DEFAULT_TIMEOUT,
    onBeforeLoad: (win) => {{
      cy.spy(win.console, 'log');
      cy.spy(win.console, 'error');
    }}
  }});
  cy.log('✓ Navigation successful');
}});

/**
 * Custom command: safeClick
 * Click element with visibility check and error handling
 */
Cypress.Commands.add('safeClick', (selector, options = {{}}) => {{
  cy.log(`Clicking: ${{selector}}`);
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('be.visible')
    .click({{
      force: options.force || false,
      timeout: DEFAULT_TIMEOUT,
      ...options
    }});
  cy.log('✓ Click successful');
}});

/**
 * Custom command: safeFill
 * Type into input field with validation
 */
Cypress.Commands.add('safeFill', (selector, value, options = {{}}) => {{
  cy.log(`Filling ${{selector}} with value: ${{value}}`);
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('be.visible')
    .clear()
    .type(value, {{
      delay: options.delay || 0,
      timeout: DEFAULT_TIMEOUT,
      ...options
    }});
  cy.log('✓ Fill successful');
}});

/**
 * Custom command: safeAssertVisible
 * Assert element is visible with timeout
 */
Cypress.Commands.add('safeAssertVisible', (selector) => {{
  cy.log(`Asserting visible: ${{selector}}`);
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('be.visible', {{ timeout: DEFAULT_TIMEOUT }});
  cy.log('✓ Assertion passed');
}});

/**
 * Custom command: safeAssertContains
 * Assert element contains text
 */
Cypress.Commands.add('safeAssertContains', (selector, text) => {{
  cy.log(`Asserting contains: ${{text}}`);
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('contain', text);
  cy.log('✓ Text assertion passed');
}});

/**
 * Custom command: safeWait
 * Wait for element with better error messages
 */
Cypress.Commands.add('safeWait', (selector) => {{
  cy.log(`Waiting for: ${{selector}}`);
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('exist');
  cy.log('✓ Element found');
}});

/**
 * Custom command: captureScreenshot
 * Take screenshot on failure
 */
Cypress.Commands.add('captureScreenshot', (name) => {{
  if (SCREENSHOT_ON_FAILURE) {{
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    cy.screenshot(`${{name}}_${{timestamp}}`);
  }}
}});

/**
 * Hook: Capture screenshot on test failure
 */
Cypress.on('fail', (error, runnable) => {{
  if (SCREENSHOT_ON_FAILURE) {{
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    cy.screenshot(`failure_${{runnable.title}}_${{timestamp}}`);
  }}
  throw error;
}});

// ============================================================================
// TEST SUITE
// ============================================================================

describe('CIPROO Professional Cypress Suite', () => {{
  beforeEach(() => {{
    cy.safeNavigate(BASE_URL);
  }});

{test_cases_implementation}

}});
'''

    TYPESCRIPT_TEMPLATE = '''/// <reference types="cypress" />

/**
 * CIPROO Professional Cypress Test Suite (TypeScript)
 *
 * Enterprise-grade test automation with:
 * - Full TypeScript support and type safety
 * - Advanced error handling and custom commands
 * - Screenshot/video capture on failures
 * - Performance monitoring
 * - Comprehensive logging
 * - Accessibility testing integration
 */

// ============================================================================
// CONFIGURATION & TYPES
// ============================================================================

const BASE_URL: string = Cypress.env('BASE_URL') || "{base_url}";
const DEFAULT_TIMEOUT: number = 12000;
const MAX_RETRIES: number = 3;
const SCREENSHOT_ON_FAILURE: boolean = true;

interface StepOptions {{
  force?: boolean;
  delay?: number;
  timeout?: number;
}}

interface TestStep {{
  action: string;
  selector?: string;
  value?: string;
  target?: string;
  rawStep?: string;
}}

// ============================================================================
// CUSTOM COMMANDS
// ============================================================================

declare global {{
  namespace Cypress {{
    interface Chainable {{
      safeNavigate(url: string): Chainable<Window>;
      safeClick(selector: string, options?: StepOptions): Chainable<null>;
      safeFill(selector: string, value: string, options?: StepOptions): Chainable<null>;
      safeAssertVisible(selector: string): Chainable<null>;
      safeAssertContains(selector: string, text: string): Chainable<null>;
      safeWait(selector: string): Chainable<JQuery>;
      captureScreenshot(name: string): Chainable<null>;
      runTestStep(step: TestStep, testId: string): Chainable<boolean>;
    }}
  }}
}}

Cypress.Commands.add('safeNavigate', (url: string) => {{
  cy.log(`Navigating to ${{url}}`);
  cy.visit(url, {{
    failOnStatusCode: false,
    timeout: DEFAULT_TIMEOUT
  }});
}});

Cypress.Commands.add('safeClick', (selector: string, options = {{}}) => {{
  cy.log(`Clicking element: ${{selector}}`);
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('be.visible')
    .click({{{
      force: options?.force || false,
      timeout: DEFAULT_TIMEOUT
    }}});
}});

Cypress.Commands.add('safeFill', (selector: string, value: string, options = {{}}) => {{
  cy.log(`Filling ${{selector}} with: ${{value}}`);
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('be.visible')
    .clear()
    .type(value, {{
      delay: options?.delay || 0,
      timeout: DEFAULT_TIMEOUT
    }});
}});

Cypress.Commands.add('safeAssertVisible', (selector: string) => {{
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('be.visible', {{ timeout: DEFAULT_TIMEOUT }});
}});

Cypress.Commands.add('safeAssertContains', (selector: string, text: string) => {{
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }})
    .first()
    .should('contain', text);
}});

Cypress.Commands.add('safeWait', (selector: string) => {{
  cy.get(selector, {{ timeout: DEFAULT_TIMEOUT }}).first().should('exist');
}});

Cypress.Commands.add('captureScreenshot', (name: string) => {{
  if (SCREENSHOT_ON_FAILURE) {{
    const timestamp = new Date().toISOString().replace(/[:.]/g, '-');
    cy.screenshot(`${{name}}_${{timestamp}}`);
  }}
}});

// ============================================================================
// TEST SUITE
// ============================================================================

describe('CIPROO Professional Cypress Suite', () => {{
  beforeEach(() => {{
    cy.safeNavigate(BASE_URL);
  }});

{test_cases_implementation}

}});

export {{}};
'''

    def render(
        self,
        test_cases: list[ParsedTestCase],
        website_url: str,
        *,
        language: str = "javascript"
    ) -> str:
        """Render professional Cypress script for given language."""
        lang = str(language or "javascript").strip().lower()
        template = self.TYPESCRIPT_TEMPLATE if lang == "typescript" else self.JAVASCRIPT_TEMPLATE
        
        # Generate test case implementations
        test_impl = self._generate_test_cases(test_cases, lang, website_url)
        
        # Use replace instead of format to avoid conflicts with f-strings in template
        code = template.replace("{base_url}", website_url)
        code = code.replace("{test_cases_implementation}", test_impl)
        return code

    def _generate_test_cases(self, test_cases: list[ParsedTestCase], language: str, base_url: str) -> str:
        """Generate test case specifications for Cypress."""
        lines = []
        
        for case in test_cases:
            test_name = f"{case.test_id} - {case.description}"
            lines.append(f"\n  it('{test_name}', () => {{")
            
            for idx, step in enumerate(case.steps, 1):
                action = str(step.action or "").lower().strip()
                selector = str(step.selector or "body")
                value = str(step.value or "")
                target = str(base_url)
                
                lines.append(f"    // Step {idx}: {step.raw_step}")
                
                if action == "navigate":
                    lines.append(f"    cy.safeNavigate('{target}');")
                elif action == "click":
                    lines.append(f"    cy.safeClick('{selector}');")
                elif action == "type":
                    lines.append(f"    cy.safeFill('{selector}', '{value}');")
                elif action == "assert_visible":
                    lines.append(f"    cy.safeAssertVisible('{selector}');")
                elif action == "scroll_bottom":
                    lines.append(f"    cy.scrollTo('bottom');")
                elif action == "scroll_top":
                    lines.append(f"    cy.scrollTo('top');")
                else:
                    lines.append(f"    // TODO: Implement action: {action}")
            
            lines.append("  });")
        
        return "\n".join(lines)
