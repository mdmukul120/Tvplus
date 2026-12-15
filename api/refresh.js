'use strict';

const { getStore } = require('./_lib/store');
const { ok, method, query } = require('./_lib/http');

/**
 * Forces a reload of the newest catalog snapshot from GitHub.
 * Called by the Vercel Cron job in vercel.json (and safe to call manually).
 * If CRON_SECRET is configured, Vercel sends it as a bearer token.
 */
module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const q = query(req);

  const secret = process.env.CRON_SECRET;
  if (secret) {
    const bearer = String(req.headers.authorization || '').replace(/^Bearer\s+/i, '');
    if (bearer !== secret && q.secret !== secret) {
      return require('./_lib/http').fail(res, 401, 'Invalid cron secret');
    }
  }

  const store = await getStore({ force: true });
  ok(res, {
    refreshed: true,
    origin: store.origin,
    base: store.base || null,
    generated_at: store.meta.generated_at || null,
    app_count: store.apps.length,
    category_count: store.categories.length,
    checked_at: store.fetchedAt,
  }, { cache: false });
};
