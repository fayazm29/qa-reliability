"""AC-2 and AC-5: the journey a user actually takes. Uses Playwright; records a trace per test as CI evidence."""
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

TRACES = Path(__file__).parents[2] / "reports" / "traces"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.environ.get("PW_CHANNEL") or None)
        yield b
        b.close()


@pytest.fixture
def page(browser, live_server, request):
    ctx = browser.new_context(base_url=live_server)
    ctx.tracing.start(screenshots=True, snapshots=True)
    pg = ctx.new_page()
    yield pg
    TRACES.mkdir(parents=True, exist_ok=True)
    ctx.tracing.stop(path=TRACES / f"{request.node.name}.zip")
    ctx.close()


def submit(page, amount):
    page.goto("/")
    page.fill("#amount", amount)
    page.click("#submit")


def test_exactly_500_shows_approved(page):  # AC-2
    submit(page, "500")
    expect(page.get_by_role("status")).to_have_text("Approved")


def test_over_limit_shows_sent_for_approval(page):  # AC-5
    submit(page, "650")
    expect(page.get_by_role("status")).to_have_text("Sent for manager approval")


def test_zero_shows_rejected_message(page):  # AC-5
    submit(page, "0")
    expect(page.get_by_role("status")).to_have_text("Rejected: amount must be positive")
