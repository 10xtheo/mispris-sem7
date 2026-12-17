"""Optional browser regression. Requires Playwright and local Chrome."""
import pytest

from data.seed import seed


def test_browser(session, client):
    browser_api = pytest.importorskip("playwright.sync_api")
    seed(session)
    errors = []

    def serve(route):
        req = route.request
        response = client.request(req.method, req.url, content=req.post_data,
                                  headers={"Content-Type": "application/json"})
        route.fulfill(status=response.status_code, body=response.content,
                      content_type=response.headers.get("content-type", "text/plain"))

    with browser_api.sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_default_timeout(3500)
        page.route("**/*", serve)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("http://testserver/recipes")
        assert not errors
        for index, box, other in [(1, "30", "35"), (2, "35", "30")]:
            with page.expect_navigation():
                page.select_option("#scope", index=index)
            assert page.locator("[data-line]").count() == 5
            rows = page.locator("table").first.inner_text()
            assert f"Коробка для пиццы {box}" in rows
            assert f"Коробка для пиццы {other}" not in rows
        with page.expect_navigation():
            page.select_option("#scope", index=0)
        assert page.locator("[data-line]").count() == 10
        page.locator("[data-line]").first.click()
        page.locator("[name=quantity]").fill("0.26")
        with page.expect_navigation():
            page.locator("#lineDialog .actions button").first.click()
        assert "Предыдущие нормы" in page.content()
        page.click("#newRule")
        page.fill("#ruleDialog [name=title]", "Пробное условие")
        page.fill("[name=code]", "Trial")
        page.fill(".predicate input", "30")
        with page.expect_navigation():
            page.locator("#ruleDialog .actions button").first.click()
        assert "Пробное условие" in page.content()
        page.set_viewport_size({"width": 375, "height": 780})
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        page.click("#variant")
        assert "30 см" in page.input_value("#variantDialog [name=title]")
        assert page.input_value("[name=number]").startswith("PZ-")
        page.fill("#variantDialog [name=title]", "Пицца пробная")
        page.fill("[name=number]", "TrialPizza")
        page.fill("[name=diameter]", "30")
        page.fill("[name=cheese_g]", "145")
        page.click("#preview")
        page.wait_for_selector("#variantDialog [role=alert]")
        assert page.get_attribute("[name=cheese_g]", "aria-invalid") == "true"
        page.fill("[name=cheese_g]", "130")
        page.evaluate("""() => {
            document.querySelector('#preview').click();
            const form = document.querySelector('#variantDialog form');
            if (!form.querySelector('[name=cheese_g]').disabled ||
                !form.querySelector('.actions button').disabled) throw Error('Form is not locked');
        }""")
        page.wait_for_selector("#output li")
        assert page.is_enabled("[name=cheese_g]")
        with page.expect_navigation():
            page.locator("#variantDialog .actions button").first.click()
        assert "Пицца пробная · 1 шт." in page.content()
        page.wait_for_selector("#notice:not(:empty)")
        assert page.is_visible("#ready") and not page.is_visible("#raw")
        page.locator("#ready input").first.check()
        assert "Готово 1 из" in page.inner_text(".progress")
        page.reload()
        assert page.locator("#ready input").first.is_checked()
        assert page.locator("#done").get_attribute("value") == "1"
        page.click(".step button:last-child")
        page.wait_for_selector(".ticket h2:has-text('2 шт.')")
        assert not page.locator("#ready input").first.is_checked()
        page.click("[data-mode=raw]")
        assert page.is_visible("#raw") and not page.is_visible("#ready")
        page.click("[data-count='3']")
        page.wait_for_selector(".ticket h2:has-text('3 шт.')")
        assert page.is_visible("#raw")
        page.fill("#portions", "0")
        assert page.is_visible("#status") and not page.is_visible(".ticket")
        page.fill("#portions", "3")
        assert page.is_visible(".ticket")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        # A committed variant must still open when the browser blocks storage.
        page.add_init_script("""Object.defineProperty(window, 'sessionStorage', {
            get() { throw new DOMException('Storage disabled', 'SecurityError'); }
        });""")
        page.goto("http://testserver/recipes")
        page.click("#variant")
        page.fill("[name=number]", "OfflinePizza")
        confirmations = []

        def confirm_save(dialog):
            confirmations.append(dialog.message)
            dialog.accept()

        page.once("dialog", confirm_save)
        with page.expect_navigation():
            page.locator("#variantDialog .actions button").first.press("Enter")
        assert confirmations == ["Вариант добавлен в меню"]
        assert page.is_visible("#ready")
        assert not errors
        browser.close()

