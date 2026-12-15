'use strict';

/**
 * Data store for the APKPure catalog API.
 *
 * Priority:
 *  1. Fresh snapshot published on GitHub (raw.githubusercontent.com). The
 *     scraper commits new JSON there on every cron run, so endpoints pick up
 *     updated app versions without needing a new Vercel deployment.
 *  2. The snapshot bundled inside this deployment (offline / first boot).
 *
 * The resolved snapshot is cached in the lambda instance for a few minutes and
 * every response is additionally cached on the Vercel edge network.
 */

const fs = require('fs');
const path = require('path');

const REPO = 'mdmukul120/Tvplus';
const DEFAULT_BASES = [
  `https://raw.githubusercontent.com/${REPO}/main/public/data`,
  `https://raw.githubusercontent.com/${REPO}/arena/4411593f-tvplus/public/data`,
];

const TTL_MS = Number(process.env.DATA_TTL_MS || 5 * 60 * 1000);
const TIMEOUT_MS = Number(process.env.DATA_FETCH_TIMEOUT_MS || 4500);

let cache = null;
let cacheTime = 0;
let inflight = null;

function bundledPaths() {
  return [
    path.join(process.cwd(), 'public', 'data'),
    path.join(__dirname, '..', '..', 'public', 'data'),
    path.join(__dirname, '..', '..', 'data'),
  ];
}

function readBundled(base) {
  const read = (file, fallback) => {
    try {
      return JSON.parse(fs.readFileSync(path.join(base, file), 'utf8'));
    } catch (_) {
      return fallback;
    }
  };
  return {
    meta: read('meta.json', {}),
    apps: read('apps.json', []),
    categories: read('categories.json', []),
    updates: read('updates.json', []),
  };
}

function loadBundled() {
  for (const base of bundledPaths()) {
    const data = readBundled(base);
    if (Array.isArray(data.apps) && data.apps.length) {
      return { ...data, origin: 'bundled', base };
    }
  }
  return {
    meta: { generated_at: null, app_count: 0, status: 'no snapshot yet' },
    apps: [],
    categories: [],
    updates: [],
    origin: 'empty',
  };
}

async function fetchJson(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(url, {
      signal: controller.signal,
      headers: { accept: 'application/json', 'user-agent': 'Tvplus-APK-Catalog/1.0' },
      cache: 'no-store',
    });
    if (!response.ok) throw new Error(`${response.status} ${url}`);
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

function bases() {
  const configured = (process.env.DATA_BASE_URLS || '').trim();
  return (configured ? configured.split(',') : DEFAULT_BASES)
    .map((s) => s.trim().replace(/\/$/, ''))
    .filter(Boolean);
}

async function loadRemote() {
  const candidates = await Promise.all(
    bases().map(async (base) => {
      try {
        const meta = await fetchJson(`${base}/meta.json`);
        return { base, meta };
      } catch (_) {
        return null;
      }
    })
  );

  const usable = candidates.filter(Boolean);
  usable.sort((a, b) => String(b.meta.generated_at || '').localeCompare(String(a.meta.generated_at || '')));
  const bundledMeta = loadBundled().meta;

  for (const candidate of usable) {
    if (String(candidate.meta.generated_at || '') < String(bundledMeta.generated_at || '')) continue;
    try {
      const [apps, categories, updates] = await Promise.all([
        fetchJson(`${candidate.base}/apps.json`),
        fetchJson(`${candidate.base}/categories.json`).catch(() => []),
        fetchJson(`${candidate.base}/updates.json`).catch(() => []),
      ]);
      if (!Array.isArray(apps) || !apps.length) continue;
      return {
        meta: candidate.meta,
        apps,
        categories,
        updates,
        origin: 'github',
        base: candidate.base,
      };
    } catch (_) {
      // try the next mirror
    }
  }
  return null;
}

function index(store) {
  const byPackage = new Map();
  for (const app of store.apps) {
    if (app && app.package) byPackage.set(app.package, app);
  }
  const byCategory = new Map();
  for (const app of store.apps) {
    const slugs = new Set((app.categories || []).concat(app.category ? [app.category.slug || app.category] : []));
    for (const slug of slugs) {
      if (!slug) continue;
      if (!byCategory.has(slug)) byCategory.set(slug, []);
      byCategory.get(slug).push(app);
    }
  }
  return { ...store, byPackage, byCategory, fetchedAt: new Date().toISOString() };
}

async function getStore({ force = false } = {}) {
  if (!force && cache && Date.now() - cacheTime < TTL_MS) return cache;
  if (inflight) return inflight;

  inflight = (async () => {
    let resolved = null;
    if (process.env.DATA_SOURCE !== 'bundled') {
      resolved = await loadRemote().catch(() => null);
    }
    const snapshot = resolved || loadBundled();
    cache = index(snapshot);
    cacheTime = Date.now();
    return cache;
  })().finally(() => {
    inflight = null;
  });

  return inflight;
}

module.exports = { getStore, loadBundled, bases };
