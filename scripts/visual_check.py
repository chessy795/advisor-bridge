from pathlib import Path

from playwright.sync_api import sync_playwright

out = Path("build")
out.mkdir(exist_ok=True)
with sync_playwright() as w:
    browser = w.chromium.launch(channel="msedge", headless=True)
    p = browser.new_page(viewport={"width": 1240, "height": 400})
    p.route("https://**", lambda r: r.abort())
    p.goto(Path("assets/hero.svg").resolve().as_uri())
    p.screenshot(path=out / "hero.png", omit_background=True)
    p.set_viewport_size(dict(width=1140, height=735))
    p.goto(Path("advisor_bridge/demo.html").resolve().as_uri())
    p.screenshot(path=out / "compare.png", full_page=True)
    p.locator(".card").first.click()
    p.locator("#run").click()
    print(p.locator("#verdict").inner_text(), p.locator("tbody").inner_text()[:170])
    assert p.locator("#verdict").inner_text().startswith("B passes")
    p.set_viewport_size(dict(width=375, height=820))
    assert p.evaluate("document.body.scrollWidth<=innerWidth")
    p.goto(Path("assets/hero.svg").resolve().as_uri())
    print(p.evaluate("document.querySelector('svg').getBoundingClientRect().width"))
    browser.close()
