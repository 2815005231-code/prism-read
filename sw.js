const CACHE_NAME = "prism-read-shell-v1";

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Never intercept API calls or MP3 audio streams
  const path = url.pathname.toLowerCase();
  if (path.includes("/api/") || path.endsWith(".mp3")) return;

  const isHtmlOrJson =
    req.mode === "navigate" ||
    path.endsWith(".html") ||
    path.endsWith(".json") ||
    (req.headers.get("accept") || "").includes("text/html");

  if (!isHtmlOrJson) return;

  // Network-First for HTML/JSON to avoid stale content
  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
        }
        return res;
      })
      .catch(() => caches.match(req))
  );
});
