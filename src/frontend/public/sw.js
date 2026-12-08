// Інструмент: Claude Code
// Застосування: Service Worker для REL-2 / ADR-001 — кешує оболонку застосунку
// (index.html і файли /assets/), щоб дошка відкривалась без мережі. Запити до
// API не кешує: відкладені переміщення зберігає сторінка в IndexedDB
// (src/offline/queue.ts).
// Верифікація: docs/validation/offline.md.

const CACHE = "tib-shell-v1";
const SHELL = "/index.html";

async function precache() {
  const cache = await caches.open(CACHE);
  const response = await fetch(SHELL, { cache: "no-store" });
  if (!response.ok) throw new Error(`index.html: HTTP ${response.status}`);
  const html = await response.clone().text();
  // Імена файлів у /assets/ містять хеш збірки, тому список береться з index.html.
  const assets = [...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((match) => match[1]);
  await cache.put(SHELL, response);
  await cache.addAll([...assets, "/icon.svg", "/manifest.webmanifest"]);
}

self.addEventListener("install", (event) => {
  event.waitUntil(precache().then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Сторінки: спершу мережа, щоб нове розгортання було видно одразу; кеш — лише без мережі.
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            event.waitUntil(caches.open(CACHE).then((cache) => cache.put(SHELL, copy)));
          }
          return response;
        })
        .catch(async () => (await caches.match(SHELL, { ignoreVary: true })) ?? Response.error()),
    );
    return;
  }

  // Файли збірки незмінні (хеш у назві), тому кеш має пріоритет. ignoreVary:
  // сервер може віддавати Vary (наприклад, Origin), а попередньо закешований
  // запит цих заголовків не мав — без цього збіг у кеші не знаходиться.
  if (url.pathname.startsWith("/assets/") || url.pathname === "/icon.svg" || url.pathname === "/manifest.webmanifest") {
    event.respondWith(
      caches.match(url.pathname, { ignoreVary: true }).then((cached) => cached ?? fetch(request).then((response) => {
        if (response.ok) {
          const copy = response.clone();
          event.waitUntil(caches.open(CACHE).then((cache) => cache.put(url.pathname, copy)));
        }
        return response;
      })),
    );
  }
});
