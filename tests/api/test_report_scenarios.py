import os
from pathlib import Path

import pytest

from data.seed import seed


def test_report_scenarios(client, session):
    browser_api = pytest.importorskip("playwright.sync_api")
    seed(session)
    destination = os.getenv("COURSE_SCREENSHOTS")

    def serve(route):
        req = route.request
        response = client.request(req.method, req.url, content=req.post_data,
                                  headers={"Content-Type": "application/json"})
        route.fulfill(status=response.status_code, body=response.content,
                      content_type=response.headers.get("content-type", "text/plain"))

    def capture(locator, name):
        if destination:
            locator.screenshot(path=Path(destination) / name, animations="disabled")

    with browser_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1020, "height": 1000}, device_scale_factor=1.6)
        page.route("**/*", serve)
        page.goto("http://testserver/")
        page.locator(".choice").filter(has_text="Пицца 35 см").click()
        page.get_by_role("button", name="3 шт.", exact=True).click()
        browser_api.expect(page.locator(".ticket h2")).to_have_text("Пицца 35 см · 3 шт.")
        page.get_by_role("button", name="С нуля", exact=True).click()
        raw = page.locator("#raw")
        for value in ("480 г", "90 г", "Коробка для пиццы 35 см", "3 шт"):
            browser_api.expect(raw).to_contain_text(value)
        capture(page.locator(".ticket"), "test_batch.png")

        page.goto("http://testserver/recipes")
        with page.expect_navigation():
            page.select_option("#scope", index=1)
        cheese = page.locator("tr").filter(has_text="Моцарелла").filter(has_text="130 г")
        cheese.get_by_role("button", name="Изменить").click()
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_response(lambda response: response.request.method == "DELETE") as deletion:
            page.locator("#lineDialog [data-remove]").click()
        assert deletion.value.status == 409
        browser_api.expect(page.locator("#lineDialog [role=alert]")).to_contain_text("Моцарелла")
        capture(page.locator("#lineDialog"), "test_rollback.png")
        page.reload()
        browser_api.expect(cheese).to_have_count(1)
        browser_api.expect(cheese).to_contain_text("130 г")

        page.set_viewport_size({"width": 375, "height": 780})
        page.goto("http://testserver/order")
        quantities = page.locator("input[type=number]")
        quantities.nth(0).fill("2")
        quantities.nth(1).fill("3")
        page.get_by_role("button", name="Рассчитать заказ").click()
        totals = page.locator("#order-totals")
        browser_api.expect(totals.get_by_text("740 г", exact=True)).to_be_visible()
        for size in (30, 35):
            browser_api.expect(totals.get_by_text(f"Коробка для пиццы {size} см")).to_be_visible()
        mark = totals.get_by_role("checkbox").first
        mark.check()
        page.reload()
        browser_api.expect(mark).to_be_checked()
        quantities.nth(0).fill("3")
        browser_api.expect(totals).to_be_hidden()
        browser_api.expect(page.locator("#print-order")).to_be_disabled()
        page.get_by_role("button", name="Рассчитать заказ").click()
        browser_api.expect(totals.get_by_text("870 г", exact=True)).to_be_visible()
        browser_api.expect(mark).not_to_be_checked()
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        # A partial number has an empty DOM value, just like an unused row.
        quantities.nth(1).fill("")
        page.get_by_role("button", name="Рассчитать заказ").click()
        browser_api.expect(totals).to_be_visible()
        quantities.nth(1).press("-")
        browser_api.expect(totals).to_be_hidden()
        browser_api.expect(page.locator("#print-order")).to_be_disabled()
        quantities.nth(1).press("Backspace")
        browser_api.expect(totals).to_be_visible()
        browser.close()
