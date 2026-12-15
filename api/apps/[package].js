'use strict';

const { getStore } = require('../_lib/store');
const { ok, fail, method, query } = require('../_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const q = query(req);
  const pkg = q.package || req.query?.package || '';
  const store = await getStore();
  const app = store.byPackage.get(pkg);
  if (!app) {
    return fail(res, 404, `App not found: ${pkg}`, {
      hint: 'Use /api/apps to list packages, or /api/search?q=name to find one.',
    });
  }
  ok(res, { data: app, meta: { generated_at: store.meta.generated_at || null, origin: store.origin } });
};
