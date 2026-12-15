#!/usr/bin/env node
/**
 * Local preview server that behaves like Vercel:
 *   - serves /public as static files
 *   - runs the CommonJS handlers in /api with a Node req/res
 *
 * Usage: npm run dev   (then open http://localhost:3000)
 */
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PUBLIC = path.join(ROOT, 'public');
const PORT = Number(process.env.PORT || 3000);

// Offline preview: use the snapshot that ships with the repository.
process.env.DATA_SOURCE = process.env.DATA_SOURCE || 'bundled';

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
};

function handlerFor(pathname) {
  const parts = pathname.replace(/^\/+|\/+$/g, '').split('/').filter(Boolean);
  if (parts[0] !== 'api') return null;
  const rest = parts.slice(1);
  if (rest.length === 0) return { file: 'api/index.js', params: {} };
  if (rest[0] === 'apps' && rest.length === 1) return { file: 'api/apps.js', params: {} };
  if (rest[0] === 'apps' && rest.length === 2) return { file: 'api/apps/[package].js', params: { package: decodeURIComponent(rest[1]) } };
  if (rest[0] === 'categories' && rest.length === 1) return { file: 'api/categories.js', params: {} };
  if (rest[0] === 'categories' && rest.length === 2) return { file: 'api/categories/[slug].js', params: { slug: decodeURIComponent(rest[1]) } };
  const flat = ['search', 'updates', 'health', 'refresh'];
  if (flat.includes(rest[0]) && rest.length === 1) return { file: `api/${rest[0]}.js`, params: {} };
  return null;
}

function serveStatic(pathname, res) {
  let rel = decodeURIComponent(pathname);
  if (rel === '/' || rel === '') rel = '/index.html';
  const target = path.join(PUBLIC, rel);
  if (!target.startsWith(PUBLIC)) {
    res.writeHead(403).end('Forbidden');
    return;
  }
  fs.readFile(target, (err, data) => {
    if (err) {
      res.writeHead(404, { 'content-type': 'text/plain; charset=utf-8' }).end('Not found');
      return;
    }
    res.writeHead(200, {
      'content-type': MIME[path.extname(target)] || 'application/octet-stream',
      'cache-control': rel.startsWith('/data/') ? 'public, max-age=300' : 'no-cache',
    });
    res.end(data);
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
  const route = handlerFor(url.pathname);
  if (!route) return serveStatic(url.pathname, res);

  let ended = false;
  const originalEnd = res.end.bind(res);
  res.end = (...args) => {
    ended = true;
    return originalEnd(...args);
  };

  try {
    const handler = require(path.join(ROOT, route.file));
    req.query = { ...Object.fromEntries(url.searchParams.entries()), ...route.params };
    await handler(req, res);
    if (!ended) res.end();
  } catch (error) {
    console.error(error);
    res.statusCode = 500;
    res.setHeader('content-type', 'application/json; charset=utf-8');
    res.end(JSON.stringify({ error: String(error) }));
  }
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`APK catalog preview running at http://0.0.0.0:${PORT}`);
});
