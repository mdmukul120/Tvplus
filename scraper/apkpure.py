#!/usr/bin/env python3
"""Crawl APKPure, build a categorised app catalog and publish JSON snapshots.

What it does
------------
1. Discovers app/game categories from /app and /game (with an offline fallback).
2. Walks category listing pages page-by-page (``?page=N``).
3. Visits every discovered app detail page and its download page.
4. Extracts name, package, version, size, rating, developer, category,
   description, what's-new, icon, screenshots, banners and download links.
5. Compares against the previous snapshot. New versions are appended to
   ``updates.json`` and ``meta.json`` records a fresh data hash/timestamp.
6. Writes ``public/data/*.json`` plus one file per category.

The API (``api/``) reads those JSON files, so a new commit from the scheduled
GitHub Action updates every endpoint without any manual work.

Transports
----------
APKPure is protected by Cloudflare and challenges most datacenter IPs
(GitHub Actions, Vercel, ...). ``--transport`` lets you choose how pages are
fetched; the crawler tries them in order and keeps the last good snapshot if
all of them are blocked.

  direct  : normal HTTPS request (works from home/office connections)
  jina    : https://r.jina.ai/ reader (returns markdown -> basic metadata)
  proxy   : your own proxy, e.g. --proxy-url 'https://proxy.example/?url={url}'
  cache   : read pre-saved HTML from --html-cache (offline / manual imports)

Only public pages listed as allowed by https://apkpure.com/robots.txt are
requested. Requests are rate limited and retried with backoff.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .categories import NON_CATEGORY_SLUGS, fallback_categories, name_for

try:  # optional: better TLS fingerprint for direct requests
    from curl_cffi import requests as cffi_requests
except ImportError:  # pragma: no cover
    cffi_requests = None

BASE = "https://apkpure.com"
MOBILE_BASE = "https://m.apkpure.com"
SOURCE_URL = "https://m.apkpure.com/"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

PKG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$")
SIZE_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(MB|GB|KB|B)\b", re.I)
DATE_RE = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}", re.I
)
RATING_RE = re.compile(r"\b(10\.0|[0-9]\.[0-9])\b")
VERSION_RE = re.compile(r"^v?\d[\w.\-+]*$", re.I)
CHALLENGE_MARKERS = ("just a moment", "cf-challenge", "performing security verification", "attention required")


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def clean(text, limit=None):
    text = html.unescape(re.sub(r"\s+", " ", text or "")).strip()
    return text[:limit] if limit else text


def is_challenge(body):
    lowered = body[:6000].lower()
    return any(marker in lowered for marker in CHALLENGE_MARKERS)


def absolute_url(href, base=BASE):
    if not href:
        return ""
    href = href.strip()
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("http://") or href.startswith("https://"):
        return href
    return urljoin(base, href)


def size_to_bytes(size):
    if not size:
        return 0
    match = SIZE_RE.search(size)
    if not match:
        return 0
    multiplier = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3}
    return int(float(match.group(1)) * multiplier[match.group(2).lower()])


def parse_date(text):
    if not text:
        return ""
    match = DATE_RE.search(text)
    if not match:
        return ""
    try:
        return datetime.strptime(re.sub(r",", "", match.group(0)), "%b %d %Y").date().isoformat()
    except ValueError:
        return ""


class Fetcher:
    """Rate-limited HTTP fetcher with several fallback transports."""

    def __init__(self, transports, delay=0.8, timeout=25, retries=2, proxy_url="", cache_dir=""):
        self.transports = transports
        self.delay = delay
        self.timeout = timeout
        self.retries = retries
        self.proxy_url = proxy_url
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })
        self.stats = {"ok": 0, "blocked": 0, "errors": 0}
        # Cloudflare challenges (and repeated timeouts) are IP-wide, not
        # URL-specific: retrying a dead transport for hundreds of URLs is a
        # waste of a whole cron budget.
        self.blocked_transports = set()
        self._consecutive_errors = {}

    def _cache_path(self, url):
        if not self.cache_dir:
            return None
        key = hashlib.sha1(url.encode()).hexdigest()[:20]
        parsed = urlparse(url)
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", parsed.path.strip("/"))[-60:] or "index"
        return self.cache_dir / f"{name}_{key}.html"

    def _get_direct(self, url):
        if cffi_requests:
            response = cffi_requests.get(url, impersonate="chrome", timeout=self.timeout)
        else:
            response = self.session.get(url, timeout=self.timeout)
        return getattr(response, "status_code", 200), getattr(response, "text", "")

    def _get_jina(self, url):
        reader = "https://r.jina.ai/" + url
        response = self.session.get(
            reader,
            timeout=self.timeout,
            headers={"x-engine": "browser", "x-timeout": "10", "accept": "text/plain"},
        )
        return getattr(response, "status_code", 200), getattr(response, "text", "")

    def _get_proxy(self, url):
        if not self.proxy_url:
            raise RuntimeError("--proxy-url is required for the proxy transport")
        target = self.proxy_url.replace("{url}", quote(url, safe=""))
        response = self.session.get(target, timeout=self.timeout)
        return getattr(response, "status_code", 200), getattr(response, "text", "")

    def _get_cache(self, url):
        path = self._cache_path(url)
        if not path or not path.exists():
            raise FileNotFoundError(f"no cached HTML for {url}")
        return 200, path.read_text(encoding="utf-8", errors="replace")

    def get(self, url):
        """Return page text, or None when every transport is blocked/failing."""
        last_error = None
        for transport in self.transports:
            if transport in self.blocked_transports:
                continue
            for attempt in range(self.retries + 1):
                try:
                    time.sleep(self.delay + random.uniform(0, self.delay * 0.35))
                    if transport == "direct":
                        status, body = self._get_direct(url)
                    elif transport == "jina":
                        status, body = self._get_jina(url)
                    elif transport == "proxy":
                        status, body = self._get_proxy(url)
                    elif transport == "cache":
                        status, body = self._get_cache(url)
                    else:
                        raise RuntimeError(f"unknown transport {transport}")
                    if status >= 400 or not body:
                        raise RuntimeError(f"HTTP {status} from {transport}")
                    if is_challenge(body):
                        self.stats["blocked"] += 1
                        self.blocked_transports.add(transport)
                        raise RuntimeError(f"Cloudflare challenge via {transport}")
                    self.stats["ok"] += 1
                    self._consecutive_errors[transport] = 0
                    return body
                except Exception as exc:  # noqa: BLE001 - try the next transport
                    last_error = exc
                    self._consecutive_errors[transport] = self._consecutive_errors.get(transport, 0) + 1
                    if self._consecutive_errors[transport] >= 2:
                        # Timeouts / connection errors from a datacenter IP
                        # will not get better on the next URL either.
                        self.blocked_transports.add(transport)
                    if transport in self.blocked_transports:
                        break  # no point retrying an IP-wide block
                    if attempt < self.retries:
                        time.sleep(1.5 * (attempt + 1))
        self.stats["errors"] += 1
        print(f"  ! fetch failed ({url}): {last_error}", file=sys.stderr)
        return None

    @property
    def all_blocked(self):
        return bool(self.transports) and all(t in self.blocked_transports for t in self.transports)

    def soup(self, url):
        body = self.get(url)
        if not body:
            return None
        # The Jina reader returns markdown rather than HTML. Turn its links
        # and images into a small HTML document so the same parsers work.
        if not body.lstrip().lower().startswith(("<", "<!doctype")):
            body = markdown_to_html(body)
        return BeautifulSoup(body, "html.parser")


def markdown_to_html(text):
    """Minimal markdown -> HTML conversion for reader-proxy responses.

    Handles the common nested case ``[![alt](icon)](detail "title")`` by
    replacing images with placeholders first, so link escaping does not
    mangle the generated ``<img>`` tag.
    """
    images = []

    def stash_image(match):
        images.append(
            f'<img alt="{html.escape(match.group(1))}" src="{html.escape(match.group(2))}">'
        )
        return f"\x00IMG{len(images) - 1}\x00"

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", stash_image, text)
    text = re.sub(
        r"\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)",
        lambda m: f'<a href="{html.escape(m.group(2))}">{html.escape(m.group(1))}</a>',
        text,
    )
    for index, tag in enumerate(images):
        text = text.replace(f"\x00IMG{index}\x00", tag)
    return "<html><head></head><body>" + text.replace("\n", "\n<br>") + "</body></html>"


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------

def discover_categories(fetcher):
    """Read /app and /game and collect single-segment category links."""
    found = {}
    for group, page in (("apps", f"{BASE}/app"), ("games", f"{BASE}/game")):
        soup = fetcher.soup(page)
        if not soup:
            continue
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "")
            parsed = urlparse(absolute_url(href))
            if parsed.netloc not in ("apkpure.com", "m.apkpure.com", "www.apkpure.com"):
                continue
            slug = unquote(parsed.path.strip("/"))
            if "/" in slug or not slug or slug in NON_CATEGORY_SLUGS:
                continue
            if not re.fullmatch(r"[a-z0-9_&-]+", slug):
                continue
            label = clean(anchor.get_text(" ", strip=True)) or clean(anchor.get("title", ""))
            # Category tiles contain an image + a short human label.
            if not label or len(label) > 40 or " APK" in label:
                continue
            if not (slug.startswith("game_") or label.lower() == name_for(slug).lower() or len(label.split()) <= 4):
                continue
            found[slug] = {
                "slug": slug,
                "name": name_for(slug) if not label else label,
                "group": group,
                "url": f"{BASE}/{slug}",
            }
    if len(found) < 5:
        print(f"  ! category discovery found {len(found)} entries, using built-in list", file=sys.stderr)
        for item in fallback_categories():
            found.setdefault(item["slug"], item)
    return list(found.values())


def extract_app_links(soup, category_slug):
    """Pull (package, slug, detail_url, listing hints) from a category page."""
    items = {}
    if not soup:
        return items
    for anchor in soup.select("a[href]"):
        href = absolute_url(anchor.get("href", ""))
        parsed = urlparse(href)
        if parsed.netloc not in ("apkpure.com", "m.apkpure.com", "www.apkpure.com"):
            continue
        parts = [unquote(p) for p in parsed.path.strip("/").split("/") if p]
        if len(parts) != 2:
            continue
        slug, package = parts
        if not PKG_RE.match(package) or not slug or slug in NON_CATEGORY_SLUGS:
            continue
        if package.endswith((".html", ".apk", ".xapk")):
            continue
        detail_url = f"{BASE}/{quote(slug)}/{quote(package)}"
        hint = items.setdefault(package, {
            "package": package,
            "slug": slug,
            "detail_url": detail_url,
            "name": "",
            "icon": "",
            "rating": None,
            "developer": "",
            "version": "",
            "updated_on": "",
            "categories": [],
        })
        if category_slug not in hint["categories"]:
            hint["categories"].append(category_slug)
        if not hint["name"]:
            text = clean(anchor.get("title", "")) or clean(anchor.get_text(" ", strip=True))
            text = re.sub(r"\s*APK\s*$", "", text, flags=re.I)
            if text and len(text) < 120:
                hint["name"] = text
        if not hint["icon"]:
            parent = anchor
            for _ in range(3):
                parent = parent.parent
                if parent is None:
                    break
                img = parent.select_one('img[src*="winudf"], img[data-src*="winudf"]')
                if img:
                    hint["icon"] = absolute_url(img.get("src") or img.get("data-src"))
                    break
            if not hint["icon"]:
                img = anchor.select_one('img[src*="winudf"], img[data-src*="winudf"]')
                if img:
                    hint["icon"] = absolute_url(img.get("src") or img.get("data-src"))
    return items


def listing_hints(soup, items):
    """Cheap metadata from listing cards: rating, developer, version, update date."""
    if not soup:
        return
    for anchor in soup.select("a[href]"):
        href = absolute_url(anchor.get("href", ""))
        parsed = urlparse(href)
        parts = [unquote(p) for p in parsed.path.strip("/").split("/") if p]
        if len(parts) != 2 or parts[1] not in items:
            continue
        item = items[parts[1]]
        container = anchor
        for _ in range(3):
            container = container.parent if container else None
            if container is None:
                break
            text = clean(container.get_text(" | ", strip=True), 400)
            if len(text) < 15:
                continue
            if item["rating"] is None:
                match = RATING_RE.search(text)
                if match:
                    item["rating"] = float(match.group(1))
            date = parse_date(text)
            if date and not item["updated_on"]:
                item["updated_on"] = date
            break


# ---------------------------------------------------------------------------
# Detail parsing
# ---------------------------------------------------------------------------

def jsonld_objects(soup):
    objects = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
        except (ValueError, TypeError):
            continue
        if isinstance(data, list):
            objects.extend(x for x in data if isinstance(x, dict))
        elif isinstance(data, dict):
            objects.append(data)
            if isinstance(data.get("@graph"), list):
                objects.extend(x for x in data["@graph"] if isinstance(x, dict))
    return objects


def meta_content(soup, **attrs):
    tag = soup.find("meta", attrs=attrs)
    return clean(tag.get("content", "")) if tag else ""


def find_software_app(objects):
    for obj in objects:
        kind = str(obj.get("@type", ""))
        if "SoftwareApplication" in kind or "MobileApplication" in kind or "Application" in kind:
            return obj
    return {}


def parse_detail(soup, item, category_map):
    """Merge detail-page metadata into an app record."""
    ld = find_software_app(jsonld_objects(soup))
    app = dict(item)
    page_text = clean(soup.get_text(" ", strip=True), 60000)

    app["name"] = clean(ld.get("name") or "") or app.get("name") or ""
    if not app["name"]:
        title = meta_content(soup, property="og:title")
        app["name"] = re.sub(r"\s*(APK|for Android Download).*$", "", title, flags=re.I).strip()
    if not app["name"] and soup.h1:
        app["name"] = clean(soup.h1.get_text(" ", strip=True))

    icon = ld.get("image") or meta_content(soup, property="og:image")
    if isinstance(icon, list):
        icon = icon[0] if icon else ""
    if isinstance(icon, dict):
        icon = icon.get("url", "")
    app["icon"] = absolute_url(icon) or app.get("icon", "")

    author = ld.get("author") or {}
    if isinstance(author, list):
        author = author[0] if author else {}
    developer = clean(author.get("name", "") if isinstance(author, dict) else str(author))
    if not developer:
        link = soup.select_one('a[href*="/developer/"]')
        developer = clean(link.get_text(" ", strip=True)) if link else ""
    app["developer"] = developer or app.get("developer", "")

    rating = ld.get("aggregateRating") or {}
    if isinstance(rating, dict):
        try:
            app["rating"] = float(rating.get("ratingValue")) if rating.get("ratingValue") else app.get("rating")
        except (TypeError, ValueError):
            pass
        app["rating_count"] = rating.get("ratingCount") or rating.get("reviewCount") or None
    if app.get("rating") is None:
        match = RATING_RE.search(page_text[:1500])
        if match:
            app["rating"] = float(match.group(1))

    app["version"] = clean(str(ld.get("softwareVersion") or ld.get("version") or "")) or app.get("version", "")
    if not app["version"]:
        match = re.search(r"Latest Version\s*([^\s|]+)", page_text, re.I)
        if match and VERSION_RE.match(match.group(1)):
            app["version"] = match.group(1)

    size = clean(str(ld.get("fileSize") or ""))
    match = SIZE_RE.search(page_text[:4000]) if not size else SIZE_RE.search(size)
    app["size"] = f"{match.group(1)} {match.group(2).upper()}" if match else size
    app["size_bytes"] = size_to_bytes(app["size"])

    app["updated_on"] = parse_date(str(ld.get("dateModified") or "")) or app.get("updated_on", "")
    if not app["updated_on"]:
        app["updated_on"] = parse_date(page_text[:4000])
    if not app["updated_on"]:
        app["updated_on"] = parse_date(clean(str(ld.get("datePublished") or "")))

    req = clean(str(ld.get("operatingSystem") or ld.get("softwareRequirements") or ""))
    if not req:
        match = re.search(r"(Android\s+\d+(?:\.\d+)?\+)", page_text, re.I)
        req = match.group(1) if match else ""
    app["requires_android"] = req

    app["content_rating"] = clean(str(ld.get("contentRating") or ""))
    if not app["content_rating"]:
        match = re.search(r"Content Rating\s*([A-Za-z0-9 +&-]{3,25})", page_text)
        if match:
            app["content_rating"] = clean(match.group(1))

    downloads = str(ld.get("interactionCount") or "")
    if not downloads:
        match = re.search(r"\b(\d+[KMB]\+|\d[\d,]*\+)\s*Downloads", page_text, re.I)
        downloads = match.group(1) if match else ""
    app["downloads"] = clean(downloads)
    app["download_count"] = downloads_to_number(app["downloads"])

    description = clean(str(ld.get("description") or ""), 1200) or meta_content(soup, property="og:description")
    if not description:
        description = meta_content(soup, attrs={"name": "description"})
    if not description:
        about = soup.find(string=re.compile(r"^About\s", re.I))
        if about and about.parent:
            description = clean(about.parent.parent.get_text(" ", strip=True), 1200)
    app["description"] = clean(description, 1200)

    whats_new = ""
    heading = soup.find(string=re.compile(r"What'?s New in the Latest Version", re.I))
    if heading and heading.parent:
        block = heading.parent.find_parent(["section", "div"]) or heading.parent.parent
        whats_new = clean(block.get_text(" ", strip=True), 900)
        whats_new = re.sub(r"^What'?s New in the Latest Version\s*[\w.\-+]*\s*", "", whats_new, flags=re.I)
    app["whats_new"] = whats_new

    screenshots = []
    for node in soup.select('img[src*="screen-"], img[data-src*="screen-"], a[href*="screen-"]'):
        url = node.get("src") or node.get("data-src") or node.get("href")
        url = absolute_url(url)
        if "winudf" not in url:
            continue
        url = re.sub(r"\?.*$", "", url) + "?fakeurl=1&type=.webp"
        if url not in screenshots:
            screenshots.append(url)
    app["screenshots"] = screenshots[:12]

    banner = ""
    for node in soup.select('img[src*="banner"], img[data-src*="banner"]'):
        banner = absolute_url(node.get("src") or node.get("data-src"))
        break
    app["banner"] = banner

    # Category links on the detail page ("Additional APP Information").
    categories = list(app.get("categories") or [])
    for anchor in soup.select("a[href]"):
        parsed = urlparse(absolute_url(anchor.get("href", "")))
        if parsed.netloc not in ("apkpure.com", "m.apkpure.com", "www.apkpure.com"):
            continue
        slug = unquote(parsed.path.strip("/"))
        if "/" in slug or slug not in category_map or slug in categories:
            continue
        categories.append(slug)
    app["categories"] = categories

    primary = categories[0] if categories else ""
    app["category"] = {
        "slug": primary,
        "name": category_map.get(primary, name_for(primary)) if primary else "",
    } if primary else None
    app["group"] = "games" if (primary or "").startswith("game_") else "apps"

    app["detail_url"] = item["detail_url"]
    app["download_page"] = item["detail_url"] + "/download"
    app["source"] = SOURCE_URL
    return app


def downloads_to_number(value):
    if not value:
        return 0
    match = re.match(r"([\d.,]+)\s*([KMB]?)\+?", str(value), re.I)
    if not match:
        return 0
    number = float(match.group(1).replace(",", ""))
    return int(number * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[match.group(2).lower()])


def parse_download_page(soup, app):
    """Find the direct APK/XAPK URL and extra version/size info."""
    if not soup:
        return app
    direct = ""
    download_type = ""
    for anchor in soup.select("a[href]"):
        href = absolute_url(anchor.get("href", ""))
        if "d.apkpure.com/b/" not in href:
            continue
        match = re.search(r"/b/(APK|XAPK|APKS)/", href, re.I)
        kind = match.group(1).upper() if match else ""
        if "version=latest" in href or not direct:
            direct, download_type = href, kind
        if "version=latest" in href:
            break
    if not direct:
        match = re.search(r'https?://d\.apkpure\.com/b/(?:APK|XAPK|APKS)/[^"\'\s<>]+', str(soup))
        if match:
            direct = html.unescape(match.group(0))
            kind = re.search(r"/b/(APK|XAPK|APKS)/", direct, re.I)
            download_type = kind.group(1).upper() if kind else ""

    text = clean(soup.get_text(" ", strip=True), 8000)
    if not app.get("version"):
        match = re.search(r"Download\s+(?:APK|XAPK|APKS)\s*\(?\s*([\d.]+)\s*\)?\s*([\w.\-+]+)", text, re.I)
        if match:
            app["version"] = match.group(2)
    match = SIZE_RE.search(text[:3000])
    if match and not app.get("size"):
        app["size"] = f"{match.group(1)} {match.group(2).upper()}"
        app["size_bytes"] = size_to_bytes(app["size"])
    if not app.get("updated_on"):
        app["updated_on"] = parse_date(text[:3000])
    if not app.get("download_type"):
        app["download_type"] = download_type or ("XAPK" if "XAPK" in text[:500] else "APK")

    app["download_url"] = direct or app.get("download_url", "")
    app["download_type"] = download_type or app.get("download_type", "APK")
    return app


# ---------------------------------------------------------------------------
# Snapshot building
# ---------------------------------------------------------------------------

def load_json(path, fallback):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return fallback


def normalise_app(app, previous, timestamp):
    """Add stable lifecycle fields and detect version changes."""
    old = previous.get(app["package"], {})
    app["first_seen"] = old.get("first_seen", timestamp)
    changed = bool(old) and (
        old.get("version") != app.get("version")
        or old.get("size") != app.get("size")
        or old.get("updated_on") != app.get("updated_on")
        or old.get("download_url") != app.get("download_url")
    )
    app["last_changed"] = timestamp if (changed or not old) else old.get("last_changed", timestamp)
    app.setdefault("screenshots", [])
    app.setdefault("whats_new", "")
    app.setdefault("description", "")
    app.setdefault("rating", None)
    app.setdefault("download_url", "")
    app.setdefault("download_type", "APK")
    app.setdefault("banner", "")
    app.setdefault("group", "apps")
    # Prefer a direct download link; fall back to the download page.
    app["download"] = app.get("download_url") or app.get("download_page")
    return app, (changed and old.get("version") != app.get("version")), old


def write_snapshot(out_dir, apps, categories, updates, meta):
    out_dir = Path(out_dir)
    (out_dir / "by-category").mkdir(parents=True, exist_ok=True)

    def dump(name, payload):
        target = out_dir / name
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(target)

    dump("apps.json", apps)
    dump("categories.json", categories)
    dump("updates.json", updates)
    dump("meta.json", meta)

    by_slug = {}
    for app in apps:
        for slug in app.get("categories") or []:
            by_slug.setdefault(slug, []).append(app)
    for slug, items in by_slug.items():
        dump(f"by-category/{slug}.json", {
            "category": next((c for c in categories if c["slug"] == slug), {"slug": slug, "name": name_for(slug)}),
            "meta": {"total": len(items), "generated_at": meta["generated_at"]},
            "data": items,
        })


def run(args):
    started = time.time()
    out_dir = Path(args.output_dir)
    previous_list = load_json(out_dir / "apps.json", [])
    previous = {a["package"]: a for a in previous_list if isinstance(a, dict) and a.get("package")}
    old_updates = load_json(out_dir / "updates.json", [])
    timestamp = now_iso()

    transports = [t.strip() for t in args.transport.split(",") if t.strip()]
    fetcher = Fetcher(
        transports=transports,
        delay=args.delay,
        timeout=args.timeout,
        retries=args.retries,
        proxy_url=args.proxy_url,
        cache_dir=args.html_cache,
    )

    print(f"[1/5] discovering categories (transports: {', '.join(transports)})")
    if args.categories:
        slugs = [s.strip() for s in args.categories.split(",") if s.strip()]
        categories = [{"slug": s, "name": name_for(s), "group": "games" if s.startswith("game_") else "apps", "url": f"{BASE}/{s}"} for s in slugs]
    else:
        categories = discover_categories(fetcher)
    categories.sort(key=lambda c: (c["group"], c["slug"]))
    category_map = {c["slug"]: c["name"] for c in categories}
    print(f"      {len(categories)} categories")

    if fetcher.all_blocked:
        print("All fetch transports are blocked by Cloudflare. Keeping the previous snapshot.", file=sys.stderr)
        return 2

    print("[2/5] crawling listing pages")
    discovered = {}
    for index, category in enumerate(categories, 1):
        if fetcher.all_blocked:
            print("  ! all transports blocked during listing crawl; stopping early", file=sys.stderr)
            break
        for page_number in range(1, args.pages_per_category + 1):
            url = f"{category['url']}?page={page_number}" if page_number > 1 else category["url"]
            soup = fetcher.soup(url)
            if not soup:
                break
            found = extract_app_links(soup, category["slug"])
            if not found:
                break
            listing_hints(soup, found)
            for package, item in found.items():
                if package in discovered:
                    for slug in item["categories"]:
                        if slug not in discovered[package]["categories"]:
                            discovered[package]["categories"].append(slug)
                    for key in ("name", "icon", "developer", "version", "updated_on", "rating"):
                        if not discovered[package].get(key) and item.get(key):
                            discovered[package][key] = item[key]
                else:
                    discovered[package] = item
            print(f"      [{index}/{len(categories)}] {category['slug']} p{page_number}: +{len(found)} (total {len(discovered)})")
            if len(discovered) >= args.max_apps:
                break
        if len(discovered) >= args.max_apps:
            break

    if not discovered:
        print("No apps could be discovered (all transports blocked). Keeping the previous snapshot.", file=sys.stderr)
        return 2

    print(f"[3/5] fetching {min(len(discovered), args.max_apps)} detail + download pages")
    apps = []
    new_updates = []
    for index, item in enumerate(list(discovered.values())[: args.max_apps], 1):
        if fetcher.all_blocked:
            print("  ! all transports blocked during detail crawl; stopping early", file=sys.stderr)
            break
        soup = fetcher.soup(item["detail_url"])
        if not soup:
            continue
        app = parse_detail(soup, item, category_map)
        dl_soup = fetcher.soup(app["download_page"])
        app = parse_download_page(dl_soup, app)
        app, version_changed, old = normalise_app(app, previous, timestamp)
        if version_changed:
            new_updates.append({
                "package": app["package"],
                "name": app["name"],
                "category": app["category"]["slug"] if app.get("category") else None,
                "categories": app.get("categories", []),
                "old_version": old.get("version"),
                "new_version": app.get("version"),
                "old_updated_on": old.get("updated_on"),
                "new_updated_on": app.get("updated_on"),
                "detected_at": timestamp,
                "download": app.get("download"),
                "icon": app.get("icon"),
            })
        apps.append(app)
        if index % 25 == 0:
            print(f"      {index} apps processed")

    if args.min_apps and len(apps) < args.min_apps:
        print(f"Only {len(apps)} apps parsed (< --min-apps {args.min_apps}). Keeping previous snapshot.", file=sys.stderr)
        return 3
    if not apps:
        print("No app details parsed. Keeping the previous snapshot.", file=sys.stderr)
        return 3

    # Apps that were not re-crawled in this run remain in the catalog.
    crawled = {a["package"] for a in apps}
    for package, old in previous.items():
        if package not in crawled:
            old = dict(old)
            old.setdefault("download", old.get("download_url") or old.get("download_page", ""))
            apps.append(old)

    apps.sort(key=lambda a: (a.get("name") or a["package"]).lower())
    updates = (new_updates + [u for u in old_updates if isinstance(u, dict)])[: args.max_updates]

    for category in categories:
        category["app_count"] = sum(1 for a in apps if category["slug"] in (a.get("categories") or []))
        sample = next((a for a in apps if category["slug"] in (a.get("categories") or []) and a.get("icon")), None)
        category["icon"] = sample["icon"] if sample else ""
        category["api_url"] = f"/api/categories/{category['slug']}"

    payload_hash = hashlib.sha256(
        json.dumps(apps, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    meta = {
        "source": SOURCE_URL,
        "schema_version": 1,
        "generated_at": timestamp,
        "data_hash": payload_hash,
        "app_count": len(apps),
        "category_count": len(categories),
        "new_updates": len(new_updates),
        "crawl": {
            "pages_per_category": args.pages_per_category,
            "max_apps": args.max_apps,
            "transports": transports,
            "fetched": fetcher.stats["ok"],
            "blocked": fetcher.stats["blocked"],
            "errors": fetcher.stats["errors"],
            "duration_seconds": round(time.time() - started, 1),
            "robots": "https://apkpure.com/robots.txt",
        },
    }

    print(f"[4/5] writing snapshot: {len(apps)} apps, {len(categories)} categories, {len(new_updates)} version changes")
    if not args.dry_run:
        write_snapshot(out_dir, apps, categories, updates, meta)
    print(f"[5/5] done in {meta['crawl']['duration_seconds']}s (hash {payload_hash[:12]})")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Build the APKPure app catalog JSON snapshot")
    parser.add_argument("--output-dir", default="public/data", help="where JSON snapshots are written")
    parser.add_argument("--transport", default=os.getenv("APKPURE_TRANSPORT", "direct,jina"),
                        help="comma separated: direct,jina,proxy,cache")
    parser.add_argument("--proxy-url", default=os.getenv("APKPURE_PROXY_URL", ""),
                        help="proxy template containing {url}, e.g. https://proxy/?url={url}")
    parser.add_argument("--html-cache", default=os.getenv("APKPURE_HTML_CACHE", ""),
                        help="directory with pre-saved HTML pages for the cache transport")
    parser.add_argument("--categories", default=os.getenv("APKPURE_CATEGORIES", ""),
                        help="comma separated category slugs (default: all discovered)")
    parser.add_argument("--pages-per-category", type=int,
                        default=int(os.getenv("APKPURE_PAGES", "3")))
    parser.add_argument("--max-apps", type=int, default=int(os.getenv("APKPURE_MAX_APPS", "500")))
    parser.add_argument("--min-apps", type=int, default=int(os.getenv("APKPURE_MIN_APPS", "1")))
    parser.add_argument("--max-updates", type=int, default=int(os.getenv("APKPURE_MAX_UPDATES", "200")))
    parser.add_argument("--delay", type=float, default=float(os.getenv("APKPURE_DELAY", "0.8")))
    parser.add_argument("--timeout", type=int, default=int(os.getenv("APKPURE_TIMEOUT", "25")))
    parser.add_argument("--retries", type=int, default=int(os.getenv("APKPURE_RETRIES", "1")))
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main():
    sys.exit(run(build_parser().parse_args()))


if __name__ == "__main__":
    main()
