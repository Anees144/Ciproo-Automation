from __future__ import annotations

import os
import time
from datetime import datetime

from backend.scheduler_service import SchedulerService


def main() -> None:
    interval_seconds = max(15, int(os.getenv("CIPROO_SCHEDULER_INTERVAL_SECONDS", "60")))
    service = SchedulerService()
    print(f"[{datetime.now().isoformat()}] Ciproo scheduler started. Interval={interval_seconds}s")
    while True:
        try:
            summary = service.run_due_once()
            print(
                f"[{datetime.now().isoformat()}] due={summary['due']} completed={summary['completed']} failed={summary['failed']}"
            )
        except Exception as exc:
            print(f"[{datetime.now().isoformat()}] scheduler error: {exc}")
        time.sleep(interval_seconds)


if __name__ == "__main__":
    main()

