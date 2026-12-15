'use strict';

const { getStore } = require('./_lib/store');
const { ok, method, query, sortApps } = require('./_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const q = query(req);
  const store = await getStore();

  const categories = store.categories.map((category) => {
    const apps = store.byCategory.get(category.slug) || [];
    const top = sortApps(apps, 'rating', 'desc').slice(0, 4).map((app) => ({
      package: app.package,
      name: app.name,
      icon: app.icon,
    }));
    return {
      ...category,
      app_count: apps.length,
      icon: category.icon || (apps[0] && apps[0].icon) || null,
      top_apps: top,
      api_url: `/api/categories/${category.slug}`,
    };
  });

  if (q.group) categories = categories.filter((c) => c.group === q.group);
  categories.sort((a, b) => (a.name || '').localeCompare(b.name || ''));

  ok(res, {
    data: categories,
    meta: {
      total: categories.length,
      generated_at: store.meta.generated_at || null,
      origin: store.origin,
    },
  });
};
