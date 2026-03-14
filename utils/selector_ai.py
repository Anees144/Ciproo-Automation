from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass
class RankedSelector:
    selector: str
    score: float


class SelectorAI:
    """Heuristic selector intelligence with site-specific and generic patterns."""

    PATTERNS = {
        "email_field": [
            "input[type='email']",
            "input[name*='email']",
            "#email",
            "#userEmail",
            "[data-testid*='email']",
        ],
        "name_field": [
            "#firstName",
            "input[name='firstName']",
            "input[name*='name']",
            "#name",
        ],
        "phone_field": [
            "#userNumber",
            "input[type='tel']",
            "input[name*='phone']",
            "#phone",
        ],
        "submit_button": [
            "#submit",
            "button[type='submit']",
            "input[type='submit']",
            ".btn-primary",
        ],
        "male_radio": [
            "label[for='gender-radio-1']",
            "#gender-radio-1",
            "input[value='Male']",
            "#male",
        ],
        "female_radio": [
            "label[for='gender-radio-2']",
            "#gender-radio-2",
            "input[value='Female']",
            "#female",
        ],
    }

    SITE_OVERRIDES = {
        "demoqa": {
            "email_field": ["#userEmail"],
            "name_field": ["#firstName"],
            "phone_field": ["#userNumber"],
            "submit_button": ["#submit"],
            "male_radio": ["label[for='gender-radio-1']", "#gender-radio-1"],
            "female_radio": ["label[for='gender-radio-2']", "#gender-radio-2"],
        }
    }

    def generate_best_selectors(
        self,
        element_type: str,
        context: str,
        limit: int = 4,
    ) -> list[str]:
        ranked = self.rank_selectors(element_type, context)
        return [item.selector for item in ranked[:limit]]

    def rank_selectors(self, element_type: str, context: str) -> list[RankedSelector]:
        ctx = (context or "").lower()
        site = self._detect_site(ctx)
        candidates: list[str] = []

        if site in self.SITE_OVERRIDES and element_type in self.SITE_OVERRIDES[site]:
            candidates.extend(self.SITE_OVERRIDES[site][element_type])
        candidates.extend(self.PATTERNS.get(element_type, []))

        ranked = []
        for selector in self._dedupe(candidates):
            score = self._score(selector, site)
            ranked.append(RankedSelector(selector=selector, score=score))
        ranked.sort(key=lambda item: item.score, reverse=True)
        return ranked

    @staticmethod
    def _detect_site(context: str) -> str:
        if "demoqa" in context:
            return "demoqa"
        return "generic"

    @staticmethod
    def _score(selector: str, site: str) -> float:
        score = 0.50
        if selector.startswith("#"):
            score += 0.25
        if "[data-testid" in selector:
            score += 0.10
        if site == "demoqa" and selector in {"#userEmail", "#firstName", "#userNumber", "#submit"}:
            score += 0.20
        return min(score, 0.99)

    @staticmethod
    def _dedupe(items: Iterable[str]) -> list[str]:
        out: list[str] = []
        seen = set()
        for item in items:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out

