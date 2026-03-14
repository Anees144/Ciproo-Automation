from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.ai_generator import ParsedTestCase
from frameworks.cypress_engine import CypressCodeGenerator
from frameworks.playwright_engine import PlaywrightCodeGenerator
from frameworks.selenium_engine import SeleniumCodeGenerator


@dataclass
class GeneratedSuite:
    framework: str
    code: str
    file_path: Path


class MultiFrameworkGenerator:
    """Generates production code for multiple test frameworks."""

    def __init__(self):
        self.frameworks = {
            "selenium": SeleniumCodeGenerator(),
            "playwright": PlaywrightCodeGenerator(),
            "cypress": CypressCodeGenerator(),
        }

    def generate(
        self,
        test_cases: list[ParsedTestCase],
        framework: str,
        website_url: str,
        output_dir: Path,
    ) -> GeneratedSuite:
        key = (framework or "selenium").strip().lower()
        if key not in self.frameworks:
            raise ValueError(
                f"Unsupported framework: {framework}. "
                f"Supported: {', '.join(sorted(self.frameworks))}"
            )

        output_dir.mkdir(parents=True, exist_ok=True)
        engine = self.frameworks[key]
        code = engine.render(test_cases, website_url)
        file_name = self._file_name_for(key)
        out_file = output_dir / file_name
        out_file.write_text(code, encoding="utf-8")
        return GeneratedSuite(framework=key, code=code, file_path=out_file)

    @staticmethod
    def _file_name_for(framework: str) -> str:
        if framework == "selenium":
            return "test_generated_suite.py"
        if framework == "playwright":
            return "generated.spec.ts"
        return "generated.cy.js"

