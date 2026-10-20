"""PlanetBids adapter (vendors.planetbids.com), one class for every agency portal.

STATUS: fetch() captures what the public search page loads; parse() and
normalize() are NOT written. They must be built from real captured responses
(python -m leads.worker discover), never from a guessed schema. Until then
they raise, and a scheduled run reports the source as failed.

Scope: public listing data only. No vendor login, no bid submission; documents
behind the login wall are stored as links, never downloaded.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from leads.adapters.base import Adapter, RawResponse, check_robots
from leads.config import Source
from leads.schema import Bid

NOT_MAPPED = (
    "PlanetBids parse/normalize not written: capture real responses with "
    "`python -m leads.worker discover` and build the mapping from them."
)


def search_url(source: Source) -> str:
    return f"https://vendors.planetbids.com/portal/{source.portal_id}/bo/bo-search"


class PlanetBidsAdapter(Adapter):
    platform = "planetbids"

    def fetch(self, source: Source) -> list[RawResponse]:
        """Load the public search page headlessly and keep every JSON response
        it triggers. The page is JS-rendered; capturing its own calls avoids
        scraping the DOM and shows which endpoint carries the listings."""
        from playwright.sync_api import sync_playwright

        url = search_url(source)
        check_robots(url, self.config.user_agent)
        captured: list[RawResponse] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(user_agent=self.config.user_agent)

            def on_response(resp):
                ctype = resp.headers.get("content-type") or ""
                if "json" not in ctype:
                    return
                try:
                    body = resp.json()
                except Exception:
                    return
                captured.append(RawResponse(resp.url, resp.status,
                                            datetime.now(timezone.utc), ctype, body))

            page.on("response", on_response)
            page.goto(url, wait_until="networkidle")
            time.sleep(self.config.request_delay_s)
            browser.close()
        return captured

    def parse(self, source: Source, response: RawResponse) -> list[dict[str, Any]]:
        raise NotImplementedError(NOT_MAPPED)

    def normalize(self, source: Source, record: dict[str, Any], response: RawResponse) -> Bid:
        raise NotImplementedError(NOT_MAPPED)
