'use strict';

const { getStore } = require('./_lib/store');
const { ok, fail, method, query, sortApps, searchApps, project, page } = require('./_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const q = query(req);
  const term = (q.q || q.query || '').trim();
  if (!term) return fail(res, 400, 'Missing search term. Example: /api/search?q=whatsapp');

  const store = await getStore();
  const matches = sortApps(searchApps(store.apps, term), q.sort || 'name', q.order || 'asc');
  const result = page(matches, q);
  result.data = result.data.map((app) => project(app, q.fields));
  result.meta.q = term;
  ok(res, result);
};
