from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from utils.selector_ai import SelectorAI


@dataclass
class ActionStep:
    action: str
    selector: str = ""
    value: str = ""
    assertion: str = ""
    raw_step: str = ""


@dataclass
class ParsedTestCase:
    test_id: str
    description: str
    expected_result: str
    steps: list[ActionStep] = field(default_factory=list)


class AdvancedTestGenerator:
    """Converts Excel/Natural Language test steps into typed action steps."""

    REQUIRED_COLUMNS = {"Test_Case_ID", "Description", "Steps", "Expected_Result"}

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

    def __init__(self, website_url: str):
        self.website_url = self._normalize_url(website_url)
        self.selector_ai = SelectorAI()

    def parse_test_cases(self, test_cases_df: pd.DataFrame) -> list[ParsedTestCase]:
        normalized = self._normalize_columns(test_cases_df.copy())
        missing = [col for col in self.REQUIRED_COLUMNS if col not in normalized.columns]
        if missing:
            found = ", ".join(map(str, normalized.columns))
            raise ValueError(
                "Missing required columns: " + ", ".join(missing) + ". Found: " + found
            )

        parsed_cases: list[ParsedTestCase] = []
        for _, row in normalized.iterrows():
            case = ParsedTestCase(
                test_id=self._safe_case_id(row.get("Test_Case_ID", "")),
                description=str(row.get("Description", "")).strip() or "Generated test case",
                expected_result=str(row.get("Expected_Result", "")).strip(),
                steps=self.parse_intelligent_steps(str(row.get("Steps", ""))),
            )
            if not case.steps:
                case.steps.append(ActionStep(action="assert_visible", selector="body", raw_step="default body visible"))
            parsed_cases.append(case)
        return parsed_cases

    def parse_intelligent_steps(self, steps: str) -> list[ActionStep]:
        chunks = self._split_steps(steps)
        parsed = []
        for raw in chunks:
            step = raw.strip()
            if not step:
                continue
            parsed_step = self._parse_step(step)
            if parsed_step:
                parsed.append(parsed_step)
        return self._optimize_sequence(parsed)

    def _parse_step(self, raw_step: str) -> Optional[ActionStep]:
        step = raw_step.strip()
        lower = step.lower()

        if any(k in lower for k in ("go to", "navigate", "open ", "load ")):
            return ActionStep(action="navigate", value=self.website_url, raw_step=step)

        if "scroll" in lower:
            return ActionStep(action="scroll", raw_step=step)

        typed = self._parse_type_step(step)
        if typed:
            return typed

        clicked = self._parse_click_step(step)
        if clicked:
            return clicked

        if any(k in lower for k in ("verify", "check", "confirm", "see", "visible", "displayed")):
            selector = self._selector_for_assertion(lower)
            assertion = self._strip_prefix(lower, ["verify", "check", "confirm", "see", "that"])
            return ActionStep(
                action="assert_visible",
                selector=selector,
                assertion=assertion,
                raw_step=step,
            )

        return None

    def _parse_type_step(self, step: str) -> Optional[ActionStep]:
        lower = step.lower()
        if not any(k in lower for k in ("enter", "type", "fill", "input")):
            return None

        value = self._extract_quoted(step) or self._default_value(lower)
        field_type = self._field_type(lower)
        selector = self._selector_for_field(field_type)
        return ActionStep(
            action="type",
            selector=selector,
            value=value,
            raw_step=step,
        )

    def _parse_click_step(self, step: str) -> Optional[ActionStep]:
        lower = step.lower()
        if not any(k in lower for k in ("click", "press", "select", "choose")):
            return None

        if "male" in lower:
            field_type = "male_radio"
        elif "female" in lower:
            field_type = "female_radio"
        elif "submit" in lower:
            field_type = "submit_button"
        else:
            field_type = "submit_button" if "login" in lower else "submit_button"

        selector = self._selector_for_field(field_type)
        return ActionStep(action="click", selector=selector, raw_step=step)

    def _selector_for_field(self, field_type: str) -> str:
        best = self.selector_ai.generate_best_selectors(field_type, self.website_url, limit=1)
        return best[0] if best else "body"

    def _selector_for_assertion(self, lower_step: str) -> str:
        if "modal" in lower_step or "thanks" in lower_step or "thank" in lower_step:
            return "#example-modal-sizes-title-lg, .modal-content"
        if "form" in lower_step:
            return "form, #userForm, div.main-header"
        return "body"

    def _default_value(self, lower_step: str) -> str:
        if "email" in lower_step:
            return "john@test.com"
        if "phone" in lower_step or "mobile" in lower_step:
            return "1234567890"
        if "name" in lower_step:
            return "John"
        return "test data"

    def _field_type(self, lower_step: str) -> str:
        if "email" in lower_step:
            return "email_field"
        if "phone" in lower_step or "mobile" in lower_step:
            return "phone_field"
        if "name" in lower_step:
            return "name_field"
        return "name_field"

    @staticmethod
    def _extract_quoted(step: str) -> Optional[str]:
        m = re.search(r"'([^']+)'|\"([^\"]+)\"", step)
        if not m:
            return None
        return m.group(1) or m.group(2)

    @staticmethod
    def _split_steps(steps: str) -> list[str]:
        text = str(steps or "").replace("\r", "\n").strip()
        if not text:
            return []
        text = re.sub(r"\s+", " ", text)
        chunks = re.split(r"(?:^|\s)\d+\s*[\.\)\-:]\s*", text)
        cleaned = [c.strip() for c in chunks if c and c.strip()]
        return cleaned if cleaned else [text]

    @staticmethod
    def _optimize_sequence(steps: list[ActionStep]) -> list[ActionStep]:
        optimized: list[ActionStep] = []
        seen_navigate = False
        for step in steps:
            if step.action == "navigate":
                if seen_navigate:
                    continue
                seen_navigate = True
            optimized.append(step)
        return optimized

    @staticmethod
    def _strip_prefix(text: str, prefixes: list[str]) -> str:
        out = text.strip()
        for prefix in prefixes:
            if out.startswith(prefix + " "):
                out = out[len(prefix) + 1 :]
        return out

    @staticmethod
    def _normalize_url(url: str) -> str:
        value = str(url or "").strip()
        if value and not value.startswith(("http://", "https://")):
            return "https://" + value
        return value

    @classmethod
    def _normalize_columns(cls, df: pd.DataFrame) -> pd.DataFrame:
        rename_map = {}
        for col in df.columns:
            key = re.sub(r"[^a-z0-9]", "", str(col).lower())
            if key in cls.COLUMN_ALIASES:
                rename_map[col] = cls.COLUMN_ALIASES[key]
        if rename_map:
            df = df.rename(columns=rename_map)
        return df

    @staticmethod
    def _safe_case_id(case_id: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", str(case_id).strip()).strip("_")
        if not cleaned:
            cleaned = "generated_case"
        if cleaned[0].isdigit():
            cleaned = "tc_" + cleaned
        return cleaned.lower()

