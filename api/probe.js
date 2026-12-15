'use strict';

// Temporary diagnostic endpoint: checks outbound access from Vercel.
module.exports = async (req, res) => {
  const urls = [
    'https://apkpure.com/robots.txt',
    'https://apkpure.com/whatsapp-android/com.whatsapp',
    'https://m.apkpure.com/whatsapp-android/com.whatsapp/download',
    'https://apkpure.com/communication?page=2',
    'https://r.jina.ai/https://apkpure.com/whatsapp-android/com.whatsapp',
    'https://raw.githubusercontent.com/mdmukul120/Tvplus/main/README.md',
  ];
  const results = [];
  for (const url of urls) {
    try {
      const response = await fetch(url, {
        headers: {
          'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
          accept: 'text/html,application/xhtml+xml,text/plain,*/*',
        },
        signal: AbortSignal.timeout(9000),
      });
      const text = await response.text();
      results.push({
        url,
        status: response.status,
        bytes: text.length,
        title: (text.match(/<title>([^<]*)/i) || [])[1] || null,
        head: text.slice(0, 160),
      });
    } catch (error) {
      results.push({ url, error: String(error) });
    }
  }
  res.statusCode = 200;
  res.setHeader('content-type', 'application/json; charset=utf-8');
  res.end(JSON.stringify({ at: new Date().toISOString(), region: process.env.VERCEL_REGION || null, results }, null, 2));
};
