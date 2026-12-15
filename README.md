# Tvplus — APKPure App Catalog API

<div dir="auto">

[m.apkpure.com](https://m.apkpure.com/) থেকে অ্যাপ/গেমের **পেজে পেজে** তথ্য সংগ্রহ করে ক্যাটাগরি অনুযায়ী সাজানো একটি **REST API**। প্রতিটি অ্যাপের নাম, প্যাকেজ, ভার্সন, সাইজ, রেটিং, ডেভেলপার, ডেসক্রিপশন, What's New, আইকন, স্ক্রিনশট, ব্যানার ও **ডাউনলোড লিংক** থাকে। কোনো অ্যাপ আপডেট হলে (নতুন ভার্সন) স্বয়ংক্রিয়ভাবে স্ন্যাপশট, `/api/updates` ফিড এবং বাকি সব endpoint আপডেট হয়।

**লাইভ API:** https://apkpure-catalog.vercel.app · **Vercel project:** `apkpure-catalog`

> ⚠️ APKPure শুধুমাত্র public metadata/index করা হয়েছে; কোনো APK/XAPK ফাইল এখানে হোস্ট করা হয় না। ডাউনলোড লিংক সরাসরি APKPure-এর নিজস্ব পেইজ/CDN-এ নির্দেশ করে। ব্যবহারের আগে APKPure-এর Terms ও [robots.txt](https://apkpure.com/robots.txt) মেনে চলুন।

</div>

---

## ১. API endpoints

| Endpoint | কাজ |
|---|---|
| `GET /api` | সব endpoint ও ডেটার অবস্থা |
| `GET /api/apps` | সব অ্যাপ — `category`, `group`, `q`, `developer`, `min_rating`, `page`, `limit`, `sort`, `order`, `fields` |
| `GET /api/apps/{package}` | একটি অ্যাপের পূর্ণ তথ্য, যেমন `/api/apps/com.whatsapp` |
| `GET /api/categories` | সব ক্যাটাগরি + অ্যাপ সংখ্যা + নমুনা আইকন |
| `GET /api/categories/{slug}` | ক্যাটাগরিভিত্তিক অ্যাপ, যেমন `/api/categories/communication` |
| `GET /api/search?q=` | নাম/প্যাকেজ/ডেভেলপার/ডেসক্রিপশনে খোঁজা |
| `GET /api/updates` | কোন অ্যাপের `old_version → new_version` কখন ধরা পড়েছে |
| `GET /api/health` | স্ন্যাপশটের বয়স, hash, ক্রল পরিসংখ্যান |
| `GET /api/refresh` | নতুন স্ন্যাপশট জোর করে লোড (Vercel Cron কল করে) |
| `GET /data/*.json` | কাঁচা ডেটা: `apps.json`, `categories.json`, `updates.json`, `meta.json`, `by-category/<slug>.json` |

সব রেসপন্সে CORS header আছে এবং `{ data, meta }` বা `{ meta, data }` ফরম্যাটে ফেরত দেয়।

```bash
curl "https://apkpure-catalog.vercel.app/api/apps?category=communication&limit=5&sort=rating&order=desc"
curl "https://apkpure-catalog.vercel.app/api/apps/com.whatsapp"
curl "https://apkpure-catalog.vercel.app/api/search?q=spotify"
```

<details><summary>একটি অ্যাপ রেকর্ডের উদাহরণ</summary>

```json
{
  "package": "com.whatsapp",
  "name": "WhatsApp",
  "slug": "whatsapp-android",
  "category": { "slug": "communication", "name": "Communication" },
  "categories": ["communication"],
  "group": "apps",
  "version": "2.26.48.78",
  "size": "173.0 MB",
  "developer": "WhatsApp LLC",
  "rating": 7.9,
  "downloads": "100M+",
  "updated_on": "2026-12-10",
  "requires_android": "Android 6.0+",
  "description": "...",
  "whats_new": "...",
  "icon": "https://image.winudf.com/.../icon.webp",
  "screenshots": ["https://image.winudf.com/.../screen-0.webp"],
  "detail_url": "https://apkpure.com/whatsapp-android/com.whatsapp",
  "download_page": "https://apkpure.com/whatsapp-android/com.whatsapp/download",
  "download_url": "https://d.apkpure.com/b/XAPK/com.whatsapp?version=latest",
  "download": "https://d.apkpure.com/b/XAPK/com.whatsapp?version=latest",
  "download_type": "XAPK",
  "first_seen": "2026-12-15T...Z",
  "last_changed": "2026-12-15T...Z"
}
```

</details>

---

## ২. স্বয়ংক্রিয় আপডেট কীভাবে কাজ করে

```
GitHub Actions (cron: 30 */6 * * *)
        │  python3 -m scraper.apkpure
        ▼
public/data/*.json  ──commit──▶  GitHub repository
        │                              │
        │ (runtime fetch, ~5 min TTL)   │ (Vercel Git deploy)
        ▼                              ▼
   /api/* endpoints  ◀────────  Vercel production
        ▲
        └── Vercel Cron: GET /api/refresh (প্রতিদিন 04:00 UTC)
```

1. **Crawler** (`scraper/apkpure.py`) ক্যাটাগরি ডিসকভার করে → প্রতিটি ক্যাটাগরির `?page=1..N` পেইজ → প্রতিটি অ্যাপের ডিটেইল পেইজ + ডাউনলোড পেইজ ভিজিট করে।
2. **Change detection:** আগের `apps.json`-এর সাথে `version`, `size`, `updated_on`, `download_url` তুলনা করে নতুন ভার্সন হলে `updates.json`-এ এন্ট্রি যোগ করে এবং `meta.data_hash` বদলায়। যেসব অ্যাপ এই রানে ক্রল হয়নি তারা ক্যাটালগে থেকে যায় (ডেটা হারায় না)।
3. **Workflow** বদল থাকলে `public/data/` কমিট করে (`[skip ci]`)। ঐচ্ছিক `VERCEL_DEPLOY_HOOK_URL` সিক্রেট থাকলে Deploy Hook-এ POST করে।
4. **API runtime:** প্রতিটি serverless function `raw.githubusercontent.com` থেকে `main` ও এই ব্রাঞ্চের সবচেয়ে নতুন `meta.json` খুঁজে নেয় (৫ মিনিট ক্যাশ) — অর্থাৎ নতুন ডেটা কমিট হলেই endpoint আপডেট হয়ে যায়, নতুন ডিপ্লয় না হলেও। GitHub নাগালে না এলে ডিপ্লয়মেন্টের সাথে বান্ডেল করা স্ন্যাপশট ব্যবহার হয়।
5. **Vercel Cron** (`vercel.json`) প্রতিদিন `/api/refresh` ডাকে যাতে ক্যাশ ওয়ার্ম থাকে।

> **GitHub নোট:** `schedule` ইভেন্ট শুধুমাত্র repository-র **default branch** (`main`)-এ চলে। তাই এই ব্রাঞ্চ থেকে `main`-এ [PR #1](https://github.com/mdmukul120/Tvplus/pull/1) খোলা আছে; PR মার্জ হলেই ৬ ঘণ্টার cron নিজে থেকে চলবে। এছাড়া GitHub ৬০ দিন নিষ্ক্রিয় থাকলে schedule বন্ধ করে দেয় — মাঝে মাঝে একটি কমিট/ম্যানুয়াল রান রাখুন।

### ম্যানুয়ালি ডেটা রিফ্রেশ

```bash
pip install -r requirements.txt
python3 -m scraper.apkpure --pages-per-category 5 --max-apps 1500
git add public/data && git commit -m "chore(catalog): refresh" && git push

# অথবা GitHub Actions → "Refresh APK Catalog" → Run workflow
```

পুরো সাইটে লক্ষাধিক অ্যাপ আছে, তাই ডিফল্টে প্রতি ক্যাটাগরির ৩টি পেইজ + সর্বোচ্চ ৫০০ ডিটেইল পেইজ ক্রল করা হয়। বাড়াতে চাইলে `--pages-per-category`, `--max-apps` বা workflow inputs ব্যবহার করুন।

---

## ৩. Cloudflare / transport (গুরুত্বপূর্ণ)

APKPure-এর HTML পেইজে Cloudflare bot-challenge আছে। GitHub Actions ও Vercel-এর ডেটাসেন্টার IP থেকে পরীক্ষা করে দেখা গেছে: `robots.txt` ২০০ পেলেও অ্যাপ/ক্যাটাগরি পেইজ `403 Just a moment...` দেয় (curl, curl_cffi, Playwright/Chromium, Jina Reader — সব ক্ষেত্রে)। তাই ক্রলারে একাধিক transport আছে:

| Transport | ব্যবহার |
|---|---|
| `direct` | বাড়ি/অফিস/রেসিডেনশিয়াল নেটওয়ার্ক থেকে (সাধারণত কাজ করে) |
| `jina` | `https://r.jina.ai/` reader fallback (markdown কে HTML লিংক/ইমেজে রূপান্তর করে) |
| `proxy` | নিজের proxy: `--proxy-url 'https://your-proxy.example/?url={url}'` অথবা `APKPURE_PROXY_URL` |
| `cache` | আগে থেকে সেভ করা HTML: `--html-cache ./html_cache` |

```bash
python3 -m scraper.apkpure --transport direct,jina,proxy \
  --proxy-url 'https://your-proxy.example/?url={url}'
```

সব transport ব্লক হলে ক্রলার প্রিফ্লাইটেই থেমে যায় (**exit 2**); workflow আগের ভালো স্ন্যাপশট অক্ষত রেখে শুধু warning লেখে — API কখনোই খালি হয়ে যায় না এবং অপ্রয়োজনীয়ভাবে শত শত পেইজে retry করে না। GitHub Actions-এ `APKPURE_PROXY_URL` সিক্রেট সেট করলে cron নিজে থেকেই আপডেট চালিয়ে যেতে পারবে।

---

## ৪. লোকালি চালানো / টেস্ট

```bash
npm run dev        # http://localhost:3000 — ডকুমেন্টেশন + লাইভ API এক্সপ্লোরার
npm test           # সব endpoint-এর smoke test
python3 scripts/build_seed.py   # বর্তমান সীড স্ন্যাপশট পুনর্নির্মাণ
```

`scripts/dev-server.mjs` Vercel-এর মতো করেই `/api/*` হ্যান্ডলারগুলো চালায় ও `/public` স্ট্যাটিক সার্ভ করে, তাই ডিপ্লয় ছাড়াই সবকিছু পরীক্ষা করা যায়।

---

## ৫. ফাইল কাঠামো

```
scraper/apkpure.py                 crawler, parsers, change detection
scraper/categories.py               category registry (offline fallback)
scripts/build_seed.py               bootstrap snapshot (APKPure public pages)
scripts/dev-server.mjs              local Vercel-like preview
scripts/test_api.mjs                endpoint smoke tests
public/data/*.json                  published snapshot (auto-generated)
public/data/by-category/*.json       per-category files
public/index.html                   API docs + live explorer
api/_lib/store.js                   GitHub-raw runtime loader + bundled fallback
api/_lib/http.js                    CORS / filtering / pagination helpers
api/*.js, api/apps/*.js, ...        serverless endpoints
vercel.json                          CORS headers, includeFiles, daily cron
.github/workflows/update-app-catalog.yml   scheduled refresh + commit + deploy hook
```

---

## ৬. Vercel ডিপ্লয়

Project `apkpure-catalog` ইতিমধ্যে তৈরি ও production-এ ডিপ্লয় করা আছে (`https://apkpure-catalog.vercel.app`)। নতুন ডিপ্লয় দরকার হলে:

- Vercel Dashboard → `apkpure-catalog` → **Deployments** → Redeploy, অথবা
- Repository-টি Vercel-এর সাথে Git-connect করলে প্রতিটি push-এ স্বয়ংক্রিয়ভাবে deploy হবে, অথবা
- Deploy Hook তৈরি করে GitHub secret `VERCEL_DEPLOY_HOOK_URL`-এ বসালে প্রতি সফল ক্রলের পর নিজে থেকে ডিপ্লয় হবে।

Project settings: framework `vite` (custom build/install = `echo no-build`), **output directory `public`** — শুধু `api/` serverless functions ও `public/` স্ট্যাটিক ফাইল ব্যবহার করা হয়, কোনো build step নেই। output directory `public` না হলে স্ট্যাটিক ফাইল `/public/...` পাথে সার্ভ হয়।
