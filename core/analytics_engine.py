from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RootCause:
    pattern: str
    description: str
    occurrences: int


@dataclass
class FixSuggestion:
    title: str
    action: str
    confidence: float


@dataclass
class RemediationPlan:
    root_causes: list[RootCause] = field(default_factory=list)
    auto_fixes: list[FixSuggestion] = field(default_factory=list)
    summary: dict = field(default_factory=dict)


class AIAnalyticsEngine:
    """Failure analytics and remediation recommendations."""

    PATTERN_FIXES = {
        "TimeoutException": (
            "Element wait timeout",
            "Increase timeout and add smarter selector fallback.",
            0.86,
        ),
        "NoSuchElementException": (
            "Element not found",
            "Update selector strategy using SelectorAI ranked candidates.",
            0.91,
        ),
        "ElementClickInterceptedException": (
            "Click intercepted by overlay",
            "Scroll into view then JS-click fallback with retry.",
            0.89,
        ),
        "AssertionError": (
            "Assertion mismatch",
            "Relax assertion to stable invariant or assert specific container text.",
            0.78,
        ),
        "SessionNotCreatedException": (
            "Driver/browser mismatch",
            "Refresh driver version and verify browser binary compatibility.",
            0.94,
        ),
    }

    def analyze_failures(
        self,
        junit_xml: Path | None,
        stderr_log: Path | None = None,
    ) -> RemediationPlan:
        failure_texts = self._collect_failure_texts(junit_xml, stderr_log)
        counters = {k: 0 for k in self.PATTERN_FIXES}
        for text in failure_texts:
            for pattern in counters:
                if pattern in text:
                    counters[pattern] += 1

        root_causes = []
        fixes = []
        for pattern, count in counters.items():
            if count <= 0:
                continue
            desc, action, confidence = self.PATTERN_FIXES[pattern]
            root_causes.append(RootCause(pattern=pattern, description=desc, occurrences=count))
            fixes.append(FixSuggestion(title=desc, action=action, confidence=confidence))

        summary = {
            "total_failures_seen": len(failure_texts),
            "root_cause_count": len(root_causes),
            "fix_count": len(fixes),
        }
        return RemediationPlan(root_causes=root_causes, auto_fixes=fixes, summary=summary)

    @staticmethod
    def _collect_failure_texts(junit_xml: Path | None, stderr_log: Path | None) -> list[str]:
        texts: list[str] = []
        if junit_xml and Path(junit_xml).exists():
            root = ET.parse(junit_xml).getroot()
            for testcase in root.iter("testcase"):
                for key in ("failure", "error"):
                    node = testcase.find(key)
                    if node is not None:
                        text = (node.attrib.get("message") or node.text or "").strip()
                        if text:
                            texts.append(text)
        if stderr_log and Path(stderr_log).exists():
            content = Path(stderr_log).read_text(encoding="utf-8", errors="ignore")
            if content.strip():
                texts.append(content)
        return texts

