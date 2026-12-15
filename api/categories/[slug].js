'use strict';

const { getStore } = require('../_lib/store');
const { ok, fail, method, query, sortApps, searchApps, project, page } = require('../_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const q = query(req);
  const slug = String(q.slug || req.query?.slug || '').toLowerCase();
  const store = await getStore();

  const category = store.categories.find((c) => c.slug === slug);
  const apps = store.byCategory.get(slug) || [];
  if (!category && !apps.length) {
    return fail(res, 404, `Category not found: ${slug}`, {
      hint: 'Use /api/categories to list valid category slugs.',
    });
  }

  let items = q.q ? searchApps(apps, q.q) : apps;
  items = sortApps(items, q.sort || 'name', q.order || 'asc');
  const result = page(items, q);
  result.data = result.data.map((app) => project(app, q.fields));
  result.meta.category = category || { slug, name: slug, group: 'apps' };
  ok(res, result);
};
