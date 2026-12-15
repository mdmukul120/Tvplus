'use strict';

const { getStore } = require('./_lib/store');
const { ok, method } = require('./_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const store = await getStore();
  ok(res, {
    name: 'APKPure App Catalog API',
    description: 'Android apps/games from APKPure with download links, images and metadata, grouped by category. Auto-refreshed by a scheduled scraper.',
    version: 1,
    source: 'https://m.apkpure.com/',
    data: {
      origin: store.origin,
      base: store.base || null,
      generated_at: store.meta.generated_at || null,
      app_count: store.apps.length,
      category_count: store.categories.length,
      fetched_at: store.fetchedAt,
    },
    endpoints: {
      '/api/apps': 'List/filter apps: ?category=&group=&q=&page=&limit=&sort=&order=&fields=',
      '/api/apps/{package}': 'One app by package name, e.g. /api/apps/com.whatsapp',
      '/api/categories': 'All categories with app counts',
      '/api/categories/{slug}': 'Apps inside one category, e.g. /api/categories/communication',
      '/api/search?q=': 'Search by name, package, developer or description',
      '/api/updates': 'Recently detected version changes (old_version -> new_version)',
      '/api/health': 'Snapshot health, counts and freshness',
      '/api/refresh': 'Force reload of the newest snapshot (also used by Vercel Cron)',
      '/data/apps.json': 'Raw static snapshot',
      '/data/categories.json': 'Raw category list',
      '/data/updates.json': 'Raw update feed',
    },
  });
};
