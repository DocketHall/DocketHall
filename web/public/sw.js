const CACHE_NAME = 'dockethall-shell-v1';
const STATIC_ASSETS = ['/manifest.webmanifest'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS).catch(() => {})),
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;
  if (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/app')) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const cacheControl = (res && res.headers && res.headers.get('Cache-Control') || '').toLowerCase();
          if (res && res.ok && !res.redirected && !cacheControl.includes('no-store')) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((c) => c.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(async () => {
          const cached = await caches.match(req);
          if (cached) return cached;
          const accept = (req.headers.get('Accept') || '').toLowerCase();
          if (req.mode === 'navigate' || accept.includes('text/html')) {
            return new Response(
              '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Offline — DocketHall</title></head>'
              + '<body style="font-family:system-ui,sans-serif;padding:2rem;max-width:34rem;margin:auto">'
              + '<h1>You are offline</h1><p>Reconnect to the network and reload to access this page.</p>'
              + '</body></html>',
              { status: 503, statusText: 'Service Unavailable', headers: { 'Content-Type': 'text/html; charset=utf-8' } },
            );
          }
          return new Response('Offline', { status: 503, statusText: 'Service Unavailable' });
        }),
    );
  }
});
