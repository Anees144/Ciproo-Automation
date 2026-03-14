from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ExecutionResult:
    suite_path: Path
    framework: str
    success: bool
    return_code: int
    results_dir: Path
    junit_xml: Path | None
    html_report: Path | None
    stdout_log: Path
    stderr_log: Path
    message: str = ""


class ProductionExecutor:
    """Parallel executor with retry/backoff and failure isolation."""

    def __init__(
        self,
        max_retries: int = 3,
        retry_delay: tuple[int, int, int] = (1, 2, 5),
        parallel_workers: int = 5,
    ):
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.parallel_workers = parallel_workers

    async def execute_parallel(
        self,
        test_suites: list[Path],
        framework: str = "selenium",
        env: dict[str, str] | None = None,
    ) -> list[ExecutionResult]:
        semaphore = asyncio.Semaphore(self.parallel_workers)

        async def run_single(suite_path: Path) -> ExecutionResult:
            async with semaphore:
                return await self._run_with_retry(suite_path, framework, env or {})

        return await asyncio.gather(*(run_single(Path(s)) for s in test_suites))

    def execute_single(
        self,
        suite_path: Path,
        framework: str = "selenium",
        env: dict[str, str] | None = None,
    ) -> ExecutionResult:
        return asyncio.run(
            self.execute_parallel([Path(suite_path)], framework=framework, env=env)
        )[0]

    async def _run_with_retry(
        self,
        suite_path: Path,
        framework: str,
        env: dict[str, str],
    ) -> ExecutionResult:
        last: ExecutionResult | None = None
        for attempt in range(self.max_retries):
            result = await asyncio.to_thread(
                self._execute_suite,
                suite_path=suite_path,
                framework=framework,
                env=env,
                attempt=attempt + 1,
            )
            last = result
            if result.success:
                return result
            if attempt < self.max_retries - 1:
                delay = self.retry_delay[min(attempt, len(self.retry_delay) - 1)]
                await asyncio.sleep(delay)
        return last if last else self._failed_stub(suite_path, framework, "Unknown failure")

    def _execute_suite(
        self,
        suite_path: Path,
        framework: str,
        env: dict[str, str],
        attempt: int,
    ) -> ExecutionResult:
        suite_path = Path(suite_path).resolve()
        run_dir = Path(tempfile.mkdtemp(prefix=f"automation_run_{framework}_{attempt}_"))
        results_dir = run_dir / "results"
        results_dir.mkdir(parents=True, exist_ok=True)
        stdout_log = results_dir / "stdout.log"
        stderr_log = results_dir / "stderr.log"

        if framework != "selenium":
            msg = f"Execution for framework '{framework}' is generation-only in this version."
            stdout_log.write_text(msg, encoding="utf-8")
            stderr_log.write_text("", encoding="utf-8")
            return ExecutionResult(
                suite_path=suite_path,
                framework=framework,
                success=False,
                return_code=2,
                results_dir=results_dir,
                junit_xml=None,
                html_report=None,
                stdout_log=stdout_log,
                stderr_log=stderr_log,
                message=msg,
            )

        junit_xml = results_dir / "results.xml"
        html_report = results_dir / "report.html"
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            str(suite_path),
            "-v",
            f"--junitxml={junit_xml}",
            f"--html={html_report}",
            "--self-contained-html",
        ]
        merged_env = os.environ.copy()
        merged_env.update(env or {})

        proc = subprocess.run(
            cmd,
            cwd=str(run_dir),
            capture_output=True,
            text=True,
            env=merged_env,
            timeout=900,
        )
        stdout_log.write_text(proc.stdout or "", encoding="utf-8")
        stderr_log.write_text(proc.stderr or "", encoding="utf-8")

        return ExecutionResult(
            suite_path=suite_path,
            framework=framework,
            success=proc.returncode == 0,
            return_code=proc.returncode,
            results_dir=results_dir,
            junit_xml=junit_xml if junit_xml.exists() else None,
            html_report=html_report if html_report.exists() else None,
            stdout_log=stdout_log,
            stderr_log=stderr_log,
            message="ok" if proc.returncode == 0 else "test failures or runtime errors",
        )

    @staticmethod
    def _failed_stub(path: Path, framework: str, msg: str) -> ExecutionResult:
        run_dir = Path(tempfile.mkdtemp(prefix="automation_run_failed_"))
        out = run_dir / "results"
        out.mkdir(parents=True, exist_ok=True)
        stdout_log = out / "stdout.log"
        stderr_log = out / "stderr.log"
        stdout_log.write_text("", encoding="utf-8")
        stderr_log.write_text(msg, encoding="utf-8")
        return ExecutionResult(
            suite_path=Path(path),
            framework=framework,
            success=False,
            return_code=1,
            results_dir=out,
            junit_xml=None,
            html_report=None,
            stdout_log=stdout_log,
            stderr_log=stderr_log,
            message=msg,
        )
