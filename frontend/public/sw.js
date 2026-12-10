/* HealthWise AI service worker: push notifications only.
   - It shows what the server sent, which is always a short GENERIC text (never a medicine, a result or a name). If the payload is missing or unreadable it shows the same generic text.
   - A tap opens the app at the path in the message (a path inside this site, nothing else).
   - It never touches the network and never caches anything: there is no fetch handler, so no health data can end up in a cache. */
const GENERIC = { title: "HealthWise AI", body: "You have a new update in HealthWise AI." };

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

function safePath(value) {
  return typeof value === "string" && /^\/[A-Za-z0-9_\-./?=&#%]*$/.test(value) && !value.startsWith("//") && !value.includes("..") ? value : "/";
}

self.addEventListener("push", (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = {}; }
  const title = typeof data.title === "string" && data.title ? data.title.slice(0, 80) : GENERIC.title;
  const body = typeof data.body === "string" && data.body ? data.body.slice(0, 160) : GENERIC.body;
  event.waitUntil(self.registration.showNotification(title, {
    body,
    tag: typeof data.tag === "string" ? data.tag.slice(0, 40) : "healthwise",
    icon: "/icon-192.png",
    badge: "/icon-192.png",
    data: { url: safePath(data.url) },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(safePath(event.notification.data && event.notification.data.url), self.location.origin).href;
  event.waitUntil((async () => {
    const open = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of open) {
      if (new URL(client.url).origin === self.location.origin) {
        await client.focus();
        if ("navigate" in client) await client.navigate(target);
        return;
      }
    }
    await self.clients.openWindow(target);
  })());
});
