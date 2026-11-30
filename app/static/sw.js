// Service worker (rutas relativas: funciona en usuario.github.io/daily-news/ y en un dominio propio)
//  - estáticos: cache-first (cambian con la versión)
//  - página y noticias.json: network-first, con la última copia si no hay red
const VERSION = "v11";
const STATIC_CACHE = `static-${VERSION}`;
const PAGES_CACHE = `pages-${VERSION}`;
const PRECACHE = [
  "static/style.css?v=11", "static/app.js?v=11", "static/icon-192.png",
  "static/fonts/inter.woff2", "static/fonts/source-serif-4.woff2",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(STATIC_CACHE).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => !k.endsWith(VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;

  if (url.pathname.includes("/static/")) {
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        const copy = res.clone();
        caches.open(STATIC_CACHE).then((c) => c.put(req, copy));
        return res;
      }))
    );
    return;
  }

  if (req.mode === "navigate" || url.pathname.endsWith("/noticias.json")) {
    // Todas las navegaciones comparten una copia (la URL lleva los filtros en ?query)
    const clave = req.mode === "navigate" ? new URL("./", location).href : req;
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) {
            const copy = res.clone();
            caches.open(PAGES_CACHE).then((c) => c.put(clave, copy));
          }
          return res;
        })
        .catch(() => caches.match(clave))
    );
  }
});
