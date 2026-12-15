'use strict';

const { getStore } = require('./_lib/store');
const { ok, method, query, sortApps, searchApps, project, page } = require('./_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const q = query(req);
  const store = await getStore();

  let apps = store.apps;
  if (q.category) {
    const slug = String(q.category).toLowerCase();
    apps = store.byCategory.get(slug) || [];
  }
  if (q.group) {
    const group = String(q.group).toLowerCase();
    apps = apps.filter((app) => String(app.group || '').toLowerCase() === group);
  }
  if (q.developer) {
    const dev = String(q.developer).toLowerCase();
    apps = apps.filter((app) => String(app.developer || '').toLowerCase().includes(dev));
  }
  if (q.q) apps = searchApps(apps, q.q);
  if (q.min_rating) {
    const min = Number(q.min_rating);
    if (Number.isFinite(min)) apps = apps.filter((app) => Number(app.rating) >= min);
  }

  apps = sortApps(apps, q.sort || 'name', q.order || 'asc');
  const result = page(apps, q);
  result.data = result.data.map((app) => project(app, q.fields));
  result.meta.filters = {
    category: q.category || null,
    group: q.group || null,
    q: q.q || null,
    sort: q.sort || 'name',
    order: q.order || 'asc',
  };
  ok(res, result);
};
