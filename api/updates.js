'use strict';

const { getStore } = require('./_lib/store');
const { ok, method, query, page } = require('./_lib/http');

module.exports = async (req, res) => {
  if (!method(req, res)) return;
  const q = query(req);
  const store = await getStore();
  const updates = [...(store.updates || [])];
  if (q.package) updates = updates.filter((u) => u.package === q.package);
  if (q.category) updates = updates.filter((u) => (u.categories || []).includes(q.category) || u.category === q.category);
  updates.sort((a, b) => String(b.detected_at || '').localeCompare(String(a.detected_at || '')));

  const result = page(updates, q);
  result.meta.generated_at = store.meta.generated_at || null;
  result.meta.note = 'New entries appear here whenever the scheduled scraper detects a new app version.';
  ok(res, result);
};
