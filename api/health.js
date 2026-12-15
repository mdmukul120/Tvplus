'use strict';

const { getStore, bases } = require('./_lib/store');
const { send, method } = require('./_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const store = await getStore();
  const meta = store.meta || {};
  const ageMinutes = meta.generated_at
    ? Math.round((Date.now() - new Date(meta.generated_at).getTime()) / 60000)
    : null;

  const body = {
    status: store.apps.length ? 'ok' : 'no_data',
    data: {
      origin: store.origin,
      base: store.base || null,
      generated_at: meta.generated_at || null,
      age_minutes: Number.isFinite(ageMinutes) ? ageMinutes : null,
      app_count: store.apps.length,
      category_count: store.categories.length,
      update_count: (store.updates || []).length,
      data_hash: meta.data_hash || null,
    },
    crawl: meta.crawl || null,
    checked_at: new Date().toISOString(),
    snapshot_sources: bases(),
  };
  send(res, store.apps.length ? 200 : 503, body, { cache: false });
};
