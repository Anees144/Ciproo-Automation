from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pandas as pd


class CiprooExecutorV5:
    """Execute generated suites and package reports for the Streamlit v5 UI."""

    def __init__(self) -> None:
        self.results = {
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "failures": [],
            "logs": "",
            "screenshots": [],
        }

    def execute_test_suite(
        self,
        test_file: str | Path,
        browser: str = "chrome",
        headless: bool = False,
        max_workers: int = 3,
        retries: int = 2,
        step_delay: float = 0.8,
        timeout_seconds: int = 12,
    ) -> dict:
        started = time.time()
        test_file = Path(test_file).resolve()
        if not test_file.exists():
            return self._error_payload(f"Generated test file not found: {test_file}")

        run_root = Path(tempfile.mkdtemp(prefix="ciproo_v5_run_")).resolve()
        local_test = run_root / "test_generated_suite.py"
        shutil.copy2(test_file, local_test)

        junit_xml = run_root / "results.xml"
        pytest_html = run_root / "report.html"
        stdout_log = run_root / "stdout.log"
        stderr_log = run_root / "stderr.log"

        env = os.environ.copy()
        env["BROWSER"] = browser.lower()
        env["HEADLESS"] = str(headless).lower()
        env["STEP_DELAY"] = str(step_delay)
        env["TIMEOUT_SECONDS"] = str(timeout_seconds)

        cmd = [
            sys.executable,
            "-m",
            "pytest",
            str(local_test),
            "-v",
            f"--junitxml={junit_xml}",
        ]
        if importlib.util.find_spec("pytest_html") is not None:
            cmd.extend([f"--html={pytest_html}", "--self-contained-html"])

        if max_workers > 1 and importlib.util.find_spec("xdist") is not None:
            cmd.extend(["-n", str(int(max_workers))])
        if retries > 0 and importlib.util.find_spec("pytest_rerunfailures") is not None:
            cmd.extend(["--reruns", str(int(retries))])

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=str(run_root),
                env=env,
                timeout=1800,
            )
            stdout_log.write_text(proc.stdout or "", encoding="utf-8")
            stderr_log.write_text(proc.stderr or "", encoding="utf-8")
            self.results["logs"] = (proc.stdout or "") + "\n" + (proc.stderr or "")
        except subprocess.TimeoutExpired as exc:
            self.results["logs"] = (exc.stdout or "") + "\n" + (exc.stderr or "")
            return self._error_payload("Execution timed out after 30 minutes.", run_root=run_root)
        except Exception as exc:
            return self._error_payload(str(exc), run_root=run_root)

        self.results["screenshots"] = [str(p) for p in sorted(run_root.rglob("screenshots/*.png"))]
        self._parse_junit(junit_xml)

        allure_html = self._create_allure_like_html(run_root)
        excel_summary = self._create_excel_summary(run_root)
        full_zip = self._create_zip_bundle(run_root, extras=[allure_html, excel_summary, pytest_html, junit_xml])

        duration = max(0, int(time.time() - started))
        return {
            "status": "completed" if self.results["failed"] == 0 else "completed_with_failures",
            "passed": self.results["passed"],
            "failed": self.results["failed"],
            "skipped": self.results["skipped"],
            "duration": f"{duration // 60}m {duration % 60}s",
            "browser": browser.lower(),
            "failures": self.results["failures"],
            "logs": self.results["logs"],
            "screenshots": self.results["screenshots"],
            "allure_html": str(allure_html) if allure_html else "",
            "pytest_html": str(pytest_html) if pytest_html.exists() else "",
            "excel_summary": str(excel_summary) if excel_summary else "",
            "full_zip": str(full_zip) if full_zip else "",
            "junit_xml": str(junit_xml) if junit_xml.exists() else "",
            "run_root": str(run_root),
        }

    def _parse_junit(self, junit_xml: Path) -> None:
        self.results["passed"] = 0
        self.results["failed"] = 0
        self.results["skipped"] = 0
        self.results["failures"] = []

        if not junit_xml.exists():
            self.results["failures"].append(
                {
                    "testcase": "collection",
                    "reason_short": "No JUnit XML",
                    "reason": "results.xml was not created by pytest.",
                    "screenshot": "",
                }
            )
            self.results["failed"] = 1
            return

        root = ET.parse(junit_xml).getroot()
        for testcase in root.iter("testcase"):
            name = testcase.attrib.get("name", "unknown_test")
            failure = testcase.find("failure")
            error = testcase.find("error")
            skipped = testcase.find("skipped")
            if failure is not None or error is not None:
                node = failure if failure is not None else error
                raw = (node.attrib.get("message") or node.text or "Unknown failure").strip()
                short = self._short_reason(raw)
                self.results["failed"] += 1
                self.results["failures"].append(
                    {
                        "testcase": name,
                        "reason_short": short,
                        "reason": raw[:1200],
                        "screenshot": self._match_screenshot(name),
                    }
                )
            elif skipped is not None:
                self.results["skipped"] += 1
            else:
                self.results["passed"] += 1

    def _match_screenshot(self, test_name: str) -> str:
        safe = "".join(c for c in test_name if c.isalnum() or c in ("_", "-")).lower()
        for shot in self.results["screenshots"]:
            if safe and safe in Path(shot).name.lower():
                return shot
        return self.results["screenshots"][-1] if self.results["screenshots"] else ""

    @staticmethod
    def _short_reason(raw: str) -> str:
        signatures = [
            "TimeoutException",
            "NoSuchElementException",
            "ElementClickInterceptedException",
            "StaleElementReferenceException",
            "AssertionError",
        ]
        msg = raw.replace("\n", " ").strip()
        for sig in signatures:
            if sig.lower() in msg.lower():
                return sig
        return msg.split(":")[0][:80] if msg else "Failure"

    def _create_excel_summary(self, run_root: Path) -> Path | None:
        try:
            out = run_root / "ciproo_v5_summary.xlsx"
            summary = pd.DataFrame(
                [
                    {
                        "passed": self.results["passed"],
                        "failed": self.results["failed"],
                        "skipped": self.results["skipped"],
                        "failure_count": len(self.results["failures"]),
                    }
                ]
            )
            failures = pd.DataFrame(self.results["failures"])
            with pd.ExcelWriter(out, engine="openpyxl") as writer:
                summary.to_excel(writer, sheet_name="Summary", index=False)
                if not failures.empty:
                    failures.to_excel(writer, sheet_name="Failures", index=False)
            return out
        except Exception:
            return None

    def _create_allure_like_html(self, run_root: Path) -> Path | None:
        try:
            out = run_root / "allure_like_report.html"
            rows = []
            for item in self.results["failures"]:
                rows.append(
                    "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                        item.get("testcase", ""),
                        item.get("reason_short", ""),
                        item.get("reason", "")[:240],
                    )
                )
            failures_html = "".join(rows) or "<tr><td colspan='3'>No failures</td></tr>"
            html = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>Ciproo v5 Report</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 24px; }}
    h1 {{ margin-bottom: 6px; }}
    .grid {{ display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 12px; margin: 18px 0; }}
    .card {{ border: 1px solid #ddd; border-radius: 10px; padding: 12px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ border: 1px solid #e2e2e2; padding: 8px; text-align: left; }}
    th {{ background: #f8f8f8; }}
  </style>
</head>
<body>
  <h1>Ciproo Enterprise v5.0</h1>
  <div>Generated: {time.strftime("%Y-%m-%d %H:%M:%S")}</div>
  <div class="grid">
    <div class="card"><b>Passed</b><br>{self.results["passed"]}</div>
    <div class="card"><b>Failed</b><br>{self.results["failed"]}</div>
    <div class="card"><b>Skipped</b><br>{self.results["skipped"]}</div>
    <div class="card"><b>Screenshots</b><br>{len(self.results["screenshots"])}</div>
  </div>
  <h3>Failure Details</h3>
  <table>
    <thead><tr><th>Test Case</th><th>Reason</th><th>Message</th></tr></thead>
    <tbody>{failures_html}</tbody>
  </table>
</body>
</html>"""
            out.write_text(html, encoding="utf-8")
            return out
        except Exception:
            return None

    def _create_zip_bundle(self, run_root: Path, extras: list[Path | None]) -> Path | None:
        try:
            out = run_root / f"ciproo_v5_bundle_{int(time.time())}.zip"
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
                for candidate in extras:
                    if candidate and Path(candidate).exists():
                        zf.write(candidate, Path(candidate).name)
                for shot in sorted(run_root.rglob("screenshots/*.png")):
                    zf.write(shot, f"screenshots/{shot.name}")
                for log_name in ("stdout.log", "stderr.log"):
                    p = run_root / log_name
                    if p.exists():
                        zf.write(p, p.name)
            return out
        except Exception:
            return None

    def _error_payload(self, message: str, run_root: Path | None = None) -> dict:
        self.results["failed"] = max(1, self.results["failed"])
        self.results["failures"] = [
            {
                "testcase": "executor",
                "reason_short": "ExecutionError",
                "reason": message,
                "screenshot": "",
            }
        ]
        return {
            "status": "error",
            "passed": self.results["passed"],
            "failed": self.results["failed"],
            "skipped": self.results["skipped"],
            "duration": "0m 0s",
            "browser": "",
            "failures": self.results["failures"],
            "logs": self.results["logs"],
            "screenshots": self.results["screenshots"],
            "allure_html": "",
            "pytest_html": "",
            "excel_summary": "",
            "full_zip": "",
            "junit_xml": "",
            "run_root": str(run_root) if run_root else "",
        }
