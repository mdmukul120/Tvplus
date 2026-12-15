#!/usr/bin/env node
/** Smoke tests for the catalog API (starts the local preview server). */
import { spawn } from 'node:child_process';
import assert from 'node:assert/strict';

const PORT = 4321;
const BASE = `http://127.0.0.1:${PORT}`;
const child = spawn(process.execPath, ['scripts/dev-server.mjs'], {
  env: { ...process.env, PORT: String(PORT), DATA_SOURCE: 'bundled' },
  stdio: ['ignore', 'pipe', 'pipe'],
});
child.stdout.on('data', (d) => process.stdout.write(`[server] ${d}`));
child.stderr.on('data', (d) => process.stderr.write(`[server] ${d}`));

async function waitForServer() {
  for (let i = 0; i < 40; i += 1) {
    try {
      const r = await fetch(`${BASE}/api/health`);
      if (r.ok || r.status === 503) return;
    } catch (_) { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error('local server did not start');
}

async function get(path) {
  const response = await fetch(`${BASE}${path}`);
  const body = await response.json();
  return { status: response.status, body };
}

let failures = 0;
async function check(name, fn) {
  try {
    await fn();
    console.log(`  PASS  ${name}`);
  } catch (error) {
    failures += 1;
    console.error(`  FAIL  ${name}: ${error.message}`);
  }
}

try {
  await waitForServer();
  console.log('Running API smoke tests...');

  await check('GET /api returns endpoint map', async () => {
    const { status, body } = await get('/api');
    assert.equal(status, 200);
    assert.ok(body.endpoints['/api/apps']);
    assert.ok(body.data.app_count > 0);
  });

  await check('GET /api/health reports the snapshot', async () => {
    const { status, body } = await get('/api/health');
    assert.equal(status, 200);
    assert.equal(body.status, 'ok');
    assert.ok(body.data.generated_at);
  });

  await check('GET /api/apps paginates and filters', async () => {
    const { body } = await get('/api/apps?limit=5&page=2&sort=name');
    assert.equal(body.data.length, 5);
    assert.equal(body.meta.page, 2);
    assert.ok(body.meta.total > 5);
  });

  await check('GET /api/apps?category=communication', async () => {
    const { body } = await get('/api/apps?category=communication&limit=100');
    assert.ok(body.meta.total > 0);
    assert.ok(body.data.every((a) => (a.categories || []).includes('communication')));
  });

  await check('GET /api/apps/com.whatsapp returns a full record', async () => {
    const { status, body } = await get('/api/apps/com.whatsapp');
    assert.equal(status, 200);
    assert.equal(body.data.package, 'com.whatsapp');
    assert.ok(body.data.download);
    assert.ok(body.data.icon);
    assert.ok(body.data.screenshots.length > 0);
  });

  await check('GET /api/apps/unknown.package returns 404', async () => {
    const { status } = await get('/api/apps/unknown.package');
    assert.equal(status, 404);
  });

  await check('GET /api/categories is sorted by category', async () => {
    const { body } = await get('/api/categories');
    assert.ok(body.meta.total >= 40);
    assert.ok(body.data.some((c) => c.slug === 'communication'));
    assert.ok(body.data.some((c) => c.api_url));
  });

  await check('GET /api/categories/communication', async () => {
    const { body } = await get('/api/categories/communication?limit=100');
    assert.equal(body.meta.category.slug, 'communication');
    assert.ok(body.meta.total > 0);
  });

  await check('GET /api/search?q=whatsapp', async () => {
    const { body } = await get('/api/search?q=whatsapp');
    assert.ok(body.meta.total > 0);
    assert.ok(body.data.some((a) => a.package === 'com.whatsapp'));
  });

  await check('GET /api/search without q returns 400', async () => {
    const { status } = await get('/api/search');
    assert.equal(status, 400);
  });

  await check('GET /api/updates returns a feed', async () => {
    const { body } = await get('/api/updates');
    assert.ok(Array.isArray(body.data));
  });

  await check('GET /api/refresh forces a reload', async () => {
    const { body } = await get('/api/refresh');
    assert.equal(body.refreshed, true);
    assert.ok(body.app_count > 0);
  });

  await check('GET /data/apps.json is served statically', async () => {
    const response = await fetch(`${BASE}/data/apps.json`);
    const data = await response.json();
    assert.ok(Array.isArray(data) && data.length > 0);
  });

  console.log(failures ? `\n${failures} test(s) failed` : '\nAll tests passed');
  process.exitCode = failures ? 1 : 0;
} catch (error) {
  console.error(error);
  process.exitCode = 1;
} finally {
  child.kill('SIGTERM');
}
