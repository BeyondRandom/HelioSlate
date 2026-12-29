const release = new URL(self.location.href).searchParams.get("v") || "dev";
const cacheName = "helioslate-shell-v5-" + release;
const assetPath = /^\/assets\/[^/]+\.(?:js|css|woff2|webp|png|svg)$/;

// Installation can finish after the browser has fetched the scripts and styles.
// Save the entry files explicitly so an offline Home Screen launch can draw
// Reconnect. The session check and every dashboard API still require the host.
async function installShell() {
  const cache = await caches.open(cacheName);
  const response = await fetch("/", { cache: "reload" });
  if (!response.ok || response.redirected) throw new Error("Dashboard unavailable");
  const html = await response.clone().text();
  const files = [...html.matchAll(/(?:src|href)=["'](\/assets\/[^"'/?#]+\.(?:js|css))["']/g)];
  if (!files.some(([, path]) => path.endsWith(".js"))) throw new Error("Missing dashboard script");
  await cache.addAll(["/manifest.webmanifest", ...new Set(files.map(([, path]) => path))]);
  await cache.put("/", response);
  await self.skipWaiting();
}

self.addEventListener("install", (event) => event.waitUntil(installShell()));

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(key => key.startsWith("helioslate-shell-") && key !== cacheName)
      .map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  const home = url.pathname === "/";
  if (!home && url.pathname !== "/manifest.webmanifest" && !assetPath.test(url.pathname)) return;

  event.respondWith((async () => {
    const cache = await caches.open(cacheName);
    const key = home ? "/" : request;
    const saved = await cache.match(key);
    // The shell contains no readings. Startup always validates access and
    // checks the host build before rendering the dashboard. /install and
    // /refresh bypass this cache, as does a manual reload of the home page.
    if (saved && home && !url.search && request.cache !== "reload" && request.cache !== "no-cache") return saved;
    if (saved && assetPath.test(url.pathname)) return saved;
    const controller = new AbortController();
    const deadline = home && saved ? setTimeout(() => controller.abort(), 4000) : undefined;
    try {
      const response = await fetch(request, {
        signal: controller.signal, cache: home ? "no-store" : "default",
      });
      if (home && saved && response.status >= 500) return saved;
      if (response.ok && !response.redirected) {
        await cache.put(key, response.clone()).catch(() => {});
      }
      return response;
    } catch (error) {
      if (saved) return saved;
      throw error;
    } finally {
      clearTimeout(deadline);
    }
  })());
});
