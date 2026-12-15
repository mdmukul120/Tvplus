#!/usr/bin/env python3
"""Offline unit test for the crawler using synthetic APKPure HTML pages.

No network is used: the `cache` transport reads HTML files from a temp folder.
It verifies discovery, detail/download parsing, JSON output and change
detection between two consecutive runs.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scraper.apkpure import Fetcher, discover_categories, extract_app_links, run  # noqa: E402

BASE = "https://apkpure.com"

APP_HTML = """
<html><head><title>Best Apps</title></head><body>
<div class="category">
  <a href="/communication"><img src="https://apkpure.com/static/image/grey.gif">Communication</a>
  <a href="/tools"><img src="https://apkpure.com/static/image/grey.gif">Tools</a>
</div></body></html>
"""

GAME_HTML = """
<html><body><div class="category">
  <a href="/game_action"><img src="https://apkpure.com/static/image/grey.gif">Action</a>
</div></body></html>
"""

CATEGORY_HTML = """
<html><body>
<ul>
 <li><a href="/whatsapp-android/com.whatsapp" title="WhatsApp Messenger APK">
      <img src="https://image.winudf.com/v2/image1/abc/icon.webp?w=160"></a>
     <a href="/whatsapp-android/com.whatsapp">WhatsApp Messenger</a>
     <span>WhatsApp LLC | 7.9</span>
     <a href="/whatsapp-android/com.whatsapp/download">Download</a></li>
 <li><a href="/telegram/org.telegram.messenger" title="Telegram APK">
      <img src="https://image.winudf.com/v2/image1/def/icon.webp?w=160"></a>
     <a href="/telegram/org.telegram.messenger">Telegram</a>
     <a href="/telegram/org.telegram.messenger/download">Download</a></li>
</ul></body></html>
"""

DETAIL_HTML = """
<html><head>
 <meta property="og:title" content="WhatsApp APK for Android Download">
 <meta property="og:image" content="https://image.winudf.com/v2/image1/abc/icon.webp?w=140">
 <script type="application/ld+json">
 {"@context":"https://schema.org","@type":"SoftwareApplication","name":"WhatsApp",
  "softwareVersion":"2.26.48.78","fileSize":"173.0 MB","dateModified":"Dec 10, 2026",
  "operatingSystem":"Android 6.0+","contentRating":"Everyone",
  "author":{"@type":"Organization","name":"WhatsApp LLC"},
  "aggregateRating":{"@type":"AggregateRating","ratingValue":"7.9","ratingCount":"5900"},
  "description":"Private messaging and calling for everyone."}
 </script></head><body>
 <h1>WhatsApp</h1>
 <a href="/developer/WhatsApp%20LLC">WhatsApp LLC</a>
 <a href="/whatsapp-android/com.whatsapp/download">Download APK (173.0 MB)</a>
 <p>100M+ Downloads</p>
 <h2>What's New in the Latest Version 2.26.48.78</h2>
 <p>Share recent group history with new members.</p>
 <div><a href="/communication">Free Communication App</a></div>
 <img src="https://image.winudf.com/v2/image1/abc/screen-0.webp?h=200">
 <img src="https://image.winudf.com/v2/image1/abc/screen-1.webp?h=200">
 <img src="https://image.winudf.com/v2/image1/abc/banner.webp">
</body></html>
"""

DOWNLOAD_HTML = """
<html><body>
 <a href="https://d.apkpure.com/b/XAPK/com.whatsapp?version=latest">Download XAPK (173.0 MB)</a>
 <p>2.26.48.78</p><p>Update date Dec 10, 2026</p>
</body></html>
"""

TELEGRAM_DETAIL = """
<html><head><meta property="og:title" content="Telegram APK"></head>
<script type="application/ld+json">
{"@type":"MobileApplication","name":"Telegram","softwareVersion":"11.2.3",
 "author":{"name":"Telegram FZ-LLC"},"aggregateRating":{"ratingValue":"8.5"},
 "description":"Fast secure messaging.","image":"https://image.winudf.com/v2/image1/def/icon.webp"}
</script></head><body><h1>Telegram</h1>
<a href="/communication">Communication</a>
<a href="/telegram/org.telegram.messenger/download">Download APK (70 MB)</a>
</body></html>
"""

TELEGRAM_DOWNLOAD = """
<html><body><a href="https://d.apkpure.com/b/APK/org.telegram.messenger?version=latest">Download APK (70 MB)</a></body></html>
"""

# Jina reader / other proxies may return markdown instead of HTML.
MARKDOWN_CATEGORY = """
Title: Best Communication Apps for Android Free Download

- [![WhatsApp Messenger APK](https://image.winudf.com/v2/image1/abc/icon.webp?w=160)](https://apkpure.com/whatsapp-android/com.whatsapp "WhatsApp Messenger APK")
[WhatsApp Messenger](https://apkpure.com/whatsapp-android/com.whatsapp) [Download](https://apkpure.com/whatsapp-android/com.whatsapp/download)
- [Telegram](https://apkpure.com/telegram/org.telegram.messenger "Telegram APK") [Download](https://apkpure.com/telegram/org.telegram.messenger/download)
"""


def write_fixture(fetcher, url, content):
    path = fetcher._cache_path(url)
    path.write_text(content, encoding="utf-8")


def args_for(out_dir, cache_dir):
    class Args:
        output_dir = str(out_dir)
        transport = "cache"
        proxy_url = ""
        html_cache = str(cache_dir)
        categories = "communication"
        pages_per_category = 1
        max_apps = 10
        min_apps = 1
        max_updates = 50
        delay = 0.0
        timeout = 5
        retries = 0
        dry_run = False
    return Args()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cache, out = tmp / "html", tmp / "data"
        cache.mkdir()
        out.mkdir()
        fetcher = Fetcher(["cache"], delay=0, cache_dir=str(cache))

        fixtures = {
            f"{BASE}/app": APP_HTML,
            f"{BASE}/game": GAME_HTML,
            f"{BASE}/communication": CATEGORY_HTML,
            f"{BASE}/whatsapp-android/com.whatsapp": DETAIL_HTML,
            f"{BASE}/whatsapp-android/com.whatsapp/download": DOWNLOAD_HTML,
            f"{BASE}/telegram/org.telegram.messenger": TELEGRAM_DETAIL,
            f"{BASE}/telegram/org.telegram.messenger/download": TELEGRAM_DOWNLOAD,
        }
        for url, content in fixtures.items():
            write_fixture(fetcher, url, content)

        found = {c["slug"] for c in discover_categories(fetcher)}
        assert {"communication", "tools", "game_action"} <= found, f"category discovery failed: {found}"

        # Markdown reader output is converted into HTML the parsers understand.
        write_fixture(fetcher, f"{BASE}/communication", MARKDOWN_CATEGORY)
        md_items = extract_app_links(fetcher.soup(f"{BASE}/communication"), "communication")
        assert "com.whatsapp" in md_items and "org.telegram.messenger" in md_items, "markdown link parsing failed"
        assert md_items["com.whatsapp"]["icon"].startswith("https://image.winudf.com")
        write_fixture(fetcher, f"{BASE}/communication", CATEGORY_HTML)

        assert run(args_for(out, cache)) == 0, "first crawl failed"
        apps = json.loads((out / "apps.json").read_text())
        meta = json.loads((out / "meta.json").read_text())
        categories = json.loads((out / "categories.json").read_text())
        assert len(apps) == 2, f"expected 2 apps, got {len(apps)}"
        assert meta["app_count"] == 2 and meta["data_hash"]
        assert categories[0]["app_count"] == 2
        assert (out / "by-category" / "communication.json").exists()

        whatsapp = next(a for a in apps if a["package"] == "com.whatsapp")
        assert whatsapp["name"] == "WhatsApp"
        assert whatsapp["version"] == "2.26.48.78"
        assert whatsapp["size"] == "173.0 MB"
        assert whatsapp["developer"] == "WhatsApp LLC"
        assert whatsapp["rating"] == 7.9
        assert whatsapp["updated_on"] == "2026-12-10"
        assert whatsapp["requires_android"] == "Android 6.0+"
        assert whatsapp["download_url"].startswith("https://d.apkpure.com/b/XAPK/")
        assert whatsapp["download_type"] == "XAPK"
        assert whatsapp["download"] == whatsapp["download_url"]
        assert len(whatsapp["screenshots"]) == 2
        assert whatsapp["icon"].startswith("https://image.winudf.com")
        assert whatsapp["category"]["slug"] == "communication"
        assert whatsapp["whats_new"]

        telegram = next(a for a in apps if a["package"] == "org.telegram.messenger")
        assert telegram["download_type"] == "APK"
        assert telegram["name"] == "Telegram"

        # Second run with a new version -> one update entry, first_seen preserved.
        write_fixture(fetcher, f"{BASE}/whatsapp-android/com.whatsapp", DETAIL_HTML.replace("2.26.48.78", "2.26.50.10"))
        write_fixture(fetcher, f"{BASE}/whatsapp-android/com.whatsapp/download", DOWNLOAD_HTML.replace("2.26.48.78", "2.26.50.10"))
        assert run(args_for(out, cache)) == 0, "second crawl failed"
        updates = json.loads((out / "updates.json").read_text())
        apps2 = json.loads((out / "apps.json").read_text())
        whatsapp2 = next(a for a in apps2 if a["package"] == "com.whatsapp")
        assert len(updates) == 1, f"expected 1 update, got {len(updates)}"
        assert updates[0]["old_version"] == "2.26.48.78"
        assert updates[0]["new_version"] == "2.26.50.10"
        assert whatsapp2["first_seen"] == whatsapp["first_seen"]
        assert whatsapp2["last_changed"] >= whatsapp["last_changed"]

    print("scraper offline tests passed")


if __name__ == "__main__":
    main()
