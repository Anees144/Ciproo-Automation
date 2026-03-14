from __future__ import annotations


class LiveBrowserDashboard:
    """Placeholder interface for live browser streaming/controls."""

    @staticmethod
    def stream_browser(session_id: str) -> str:
        # Full WebRTC proxying is out-of-scope for local single-process mode.
        # This URL is surfaced so the UI can show where stream integration hooks in.
        return f"local-session://{session_id}"

    @staticmethod
    def highlight_element(driver, selector: str) -> None:
        try:
            driver.execute_script(
                "var el=document.querySelector(arguments[0]);"
                "if(el){el.style.boxShadow='0 0 0 3px rgba(255,0,0,0.6)';}",
                selector,
            )
        except Exception:
            pass

