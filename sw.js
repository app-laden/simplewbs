// simplewbs – Service Worker (Offline-Betrieb)
// Bei jeder neuen Version VERSION hier UND in index.html gleich erhöhen.
const VERSION = '1.1.0';
const PREFIX = 'simplewbs-';
const CACHE = PREFIX + VERSION;
const FILES = ['./', './index.html', './manifest.webmanifest', './icon-180.png', './icon-192.png', './icon-512.png', './jspdf.umd.min.js'];

self.addEventListener('install', e => {
  // Jede Datei frisch vom Server holen (cache: 'reload'), nie aus dem Browser-Zwischenspeicher –
  // sonst könnte eine alte index.html in den neuen Cache geraten.
  e.waitUntil(caches.open(CACHE).then(cache => Promise.all(FILES.map(f =>
    fetch(new Request(f, {cache:'reload'})).then(res => {
      if (!res.ok) throw new Error('Laden fehlgeschlagen: ' + f);
      return cache.put(f, res);
    })
  ))));
});
self.addEventListener('activate', e => {
  // Nur eigene, alte Caches löschen – andere Apps unter app-laden.github.io nicht anfassen.
  e.waitUntil(caches.keys()
    .then(keys => Promise.all(keys.filter(k => k.startsWith(PREFIX) && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('message', e => { if (e.data === 'SKIP_WAITING') self.skipWaiting(); });
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  const scope = new URL('./', self.location).pathname;
  if (url.origin !== self.location.origin || !url.pathname.startsWith(scope)) return;
  e.respondWith(
    caches.open(CACHE).then(cache => cache.match(req, {ignoreSearch:true}).then(hit => {
      if (hit) return hit;
      return fetch(req).then(res => {
        if (res.ok) cache.put(req, res.clone());
        return res;
      }).catch(() => req.mode === 'navigate' ? cache.match('./index.html') : Response.error());
    }))
  );
});
