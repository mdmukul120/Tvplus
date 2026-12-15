'use strict';

// Temporary diagnostic endpoint: compact plain-text output.
module.exports = async (req, res) => {
  const target = 'https://apkpure.com/whatsapp-android/com.whatsapp';
  const candidates = [
    ['jina', 'https://r.jina.ai/' + target, { 'x-engine': 'browser', 'x-timeout': '30' }],
    ['jina-plain', 'https://r.jina.ai/' + target, {}],
    ['allorigins', 'https://api.allorigins.win/raw?url=' + encodeURIComponent(target), {}],
    ['codetabs', 'https://api.codetabs.com/v1/proxy?quest=' + encodeURIComponent(target), {}],
    ['corsproxy', 'https://corsproxy.io/?url=' + encodeURIComponent(target), {}],
    ['sitemap', 'https://apkpure.com/sitemap.xml', {}],
    ['cat-sitemap', 'https://apkpure.com/apkpure-sitemaps/category.xml.gz', {}],
    ['download', 'https://d.apkpure.com/b/XAPK/com.whatsapp?version=latest', {}],
    ['m-home', 'https://m.apkpure.com/', {}],
  ];
  const lines = [];
  for (const [name, url, extraHeaders] of candidates) {
    try {
      const response = await fetch(url, {
        headers: {
          'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
          accept: '*/*',
          ...extraHeaders,
        },
        redirect: 'manual',
        signal: AbortSignal.timeout(12000),
      });
      const text = await response.text();
      const title = (text.match(/<title>([^<]*)/i) || [])[1] || '';
      lines.push(`${name} | status=${response.status} | bytes=${text.length} | title=${title.slice(0, 50)} | head=${text.slice(0, 90).replace(/\s+/g, ' ')}`);
    } catch (error) {
      lines.push(`${name} | ERROR ${String(error).slice(0, 120)}`);
    }
  }
  res.statusCode = 200;
  res.setHeader('content-type', 'text/plain; charset=utf-8');
  res.end(lines.join('\n'));
};
