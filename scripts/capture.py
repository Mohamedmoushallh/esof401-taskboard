"""Capture the provisioned dashboard from the CI runner, using its Chrome."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

out = Path("evidence")
out.mkdir(exist_ok=True)
with sync_playwright() as pw:
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    browser = pw.chromium.launch(executable_path=chrome, headless=True)
    page = browser.new_page(viewport={"width": 1380, "height": 900}, device_scale_factor=1)
    page.goto("http://127.0.0.1:3000/d/taskboard/taskboard?orgId=1&from=now-2m&to=now&theme=light",
              wait_until="domcontentloaded")
    try:
        page.get_by_text("Task requests", exact=True).first.wait_for(timeout=45000)
        page.get_by_text("50", exact=True).first.wait_for(timeout=18000)
    finally:
        page.wait_for_timeout(3500)
        page.screenshot(path=str(out / "grafana.png"), full_page=True)
        browser.close()
