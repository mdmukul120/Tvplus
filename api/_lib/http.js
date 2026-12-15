'use strict';

/** Small helpers shared by all serverless endpoints (plain Node.js req/res). */

const CACHE_HEADER = 'public, s-maxage=300, stale-while-revalidate=3600';

function send(res, status, payload, { cache = true } = {}) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');
  res.setHeader('Cache-Control', cache ? CACHE_HEADER : 'no-store');
  res.end(JSON.stringify(payload));
}

function ok(res, payload, options) {
  send(res, 200, payload, options);
}

function fail(res, status, message, extra = {}) {
  send(res, status, { error: message, ...extra }, { cache: false });
}

function method(req, res) {
  if (req.method === 'OPTIONS') {
    send(res, 204, {}, { cache: false });
    return false;
  }
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    fail(res, 405, 'Method not allowed. Use GET.');
    return false;
  }
  return true;
}

function query(req) {
  const url = new URL(req.url || '/', 'http://localhost');
  return Object.fromEntries(url.searchParams.entries());
}

function toInt(value, fallback, min, max) {
  const n = Number.parseInt(value, 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}

function sortApps(apps, sort = 'name', order = 'asc') {
  const dir = order === 'desc' ? -1 : 1;
  const field = ['name', 'rating', 'updated', 'version', 'downloads', 'size'].includes(sort) ? sort : 'name';
  const key = (app) => {
    switch (field) {
      case 'rating': return Number(app.rating) || 0;
      case 'updated': return String(app.updated_at || app.updated_on || '');
      case 'version': return String(app.version || '');
      case 'downloads': return Number(app.download_count || 0);
      case 'size': return Number(app.size_bytes || 0);
      default: return String(app.name || '').toLowerCase();
    }
  };
  return [...apps].sort((a, b) => {
    const av = key(a);
    const bv = key(b);
    if (av < bv) return -1 * dir;
    if (av > bv) return 1 * dir;
    return 0;
  });
}

function searchApps(apps, q) {
  const needle = String(q || '').trim().toLowerCase();
  if (!needle) return apps;
  const terms = needle.split(/\s+/);
  return apps.filter((app) => {
    const haystack = [
      app.name, app.package, app.developer, app.description,
      app.category && (app.category.name || app.category.slug),
      (app.categories || []).join(' '),
    ].filter(Boolean).join(' ').toLowerCase();
    return terms.every((term) => haystack.includes(term));
  });
}

function project(app, fields) {
  if (!fields) return app;
  const wanted = new Set(fields.split(',').map((f) => f.trim()).filter(Boolean));
  if (!wanted.size) return app;
  return Object.fromEntries(Object.entries(app).filter(([k]) => wanted.has(k)));
}

function page(items, q) {
  const limit = toInt(q.limit, 20, 1, 100);
  const pageNumber = toInt(q.page, 1, 1, 100000);
  const total = items.length;
  const pages = Math.max(1, Math.ceil(total / limit));
  const start = (pageNumber - 1) * limit;
  return {
    data: items.slice(start, start + limit),
    meta: { total, page: pageNumber, limit, pages, has_next: pageNumber < pages },
  };
}

module.exports = { send, ok, fail, method, query, toInt, sortApps, searchApps, project, page };
