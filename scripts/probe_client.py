"""Temporary diagnostic: check which HTTP client can read APKPure pages."""
import os
import time
from pathlib import Path

from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
from playwright.sync_api import sync_playwright

OUT = Path("probe")
OUT.mkdir(exist_ok=True)

URLS = {
    "detail": "https://apkpure.com/whatsapp-android/com.whatsapp",
    "detail_m": "https://m.apkpure.com/whatsapp-android/com.whatsapp",
    "category": "https://apkpure.com/communication?page=2",
    "category_m": "https://m.apkpure.com/communication?page=2",
    "download_m": "https://m.apkpure.com/whatsapp-android/com.whatsapp/download",
    "app": "https://apkpure.com/app",
    "game": "https://apkpure.com/game",
}

report = []


def record(name, label, status, text):
    line = f"{name:12s} {label:10s} status={status} bytes={len(text)} title={BeautifulSoup(text, 'html.parser').title.string.strip()[:60] if BeautifulSoup(text, 'html.parser').title else 'n/a'}"
    print(line, flush=True)
    report.append(line)


# 1. curl_cffi with browser TLS impersonation
for name, url in URLS.items():
    try:
        r = cffi_requests.get(url, impersonate="chrome", timeout=30)
        (OUT / f"{name}_cffi.html").write_text(r.text, encoding="utf-8")
        record(name, "curl_cffi", r.status_code, r.text)
    except Exception as exc:
        record(name, "curl_cffi", "ERR", str(exc))

# 2. Real Chromium via Playwright
with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
    )
    context = browser.new_context(
        viewport={"width": 1366, "height": 900},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        locale="en-US",
    )
    context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    for name, url in URLS.items():
        page = context.new_page()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            for _ in range(6):
                if "just a moment" not in page.title().lower():
                    break
                time.sleep(3)
            html = page.content()
            (OUT / f"{name}_pw.html").write_text(html, encoding="utf-8")
            record(name, "playwright", resp.status if resp else "?", html)
        except Exception as exc:
            record(name, "playwright", "ERR", str(exc))
        finally:
            page.close()
    browser.close()

(OUT / "report.txt").write_text("\n".join(report), encoding="utf-8")
