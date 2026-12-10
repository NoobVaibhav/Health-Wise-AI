// The push service worker (public/sw.js), run in a fake worker scope: what it shows, where a tap leads, and that it never caches or fetches anything.
import { beforeEach, describe, expect, it, vi } from "vitest";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";

const SOURCE = fs.readFileSync(path.resolve(__dirname, "../../public/sw.js"), "utf8");

function load() {
  const handlers = {};
  const shown = [];
  const opened = [];
  const focused = [];
  const navigated = [];
  const windows = [];
  const self = {
    location: { origin: "https://app.example.test" },
    addEventListener: (type, fn) => { handlers[type] = fn; },
    skipWaiting: vi.fn(),
    registration: { showNotification: vi.fn((title, options) => { shown.push({ title, options }); return Promise.resolve(); }) },
    clients: {
      claim: vi.fn(), matchAll: vi.fn(async () => windows), openWindow: vi.fn(async (url) => { opened.push(url); }),
    },
    caches: undefined,
  };
  vm.runInNewContext(SOURCE, { self, URL, console, Promise }, { filename: "sw.js" });
  const waits = [];
  const event = (extra) => ({ waitUntil: (p) => waits.push(p), ...extra });
  return { handlers, shown, opened, focused, navigated, windows, self, event, waits };
}

describe("service worker", () => {
  let sw;
  beforeEach(() => { sw = load(); });

  it("handles push and notification clicks and nothing else: no fetch handler, so nothing is cached or intercepted", () => {
    expect(Object.keys(sw.handlers).sort()).toEqual(["activate", "install", "notificationclick", "push"]);
    const code = SOURCE.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");           // the comments explain the rule; only the code is checked
    expect(code).not.toMatch(/\bcaches\b|\bcache\b|addAll|\bfetch\b|XMLHttpRequest/);
  });

  it("shows exactly the generic text it was sent, with a tag, and the app path to open", async () => {
    sw.handlers.push(sw.event({ data: { json: () => ({ title: "HealthWise AI", body: "Time for your medicine.", tag: "n5", url: "/patient/medicines" }) } }));
    await Promise.all(sw.waits);
    expect(sw.shown).toHaveLength(1);
    expect(sw.shown[0].title).toBe("HealthWise AI");
    expect(sw.shown[0].options).toMatchObject({ body: "Time for your medicine.", tag: "n5", data: { url: "/patient/medicines" } });
  });

  it("falls back to the generic text when the message is empty or not readable", async () => {
    sw.handlers.push(sw.event({ data: null }));
    sw.handlers.push(sw.event({ data: { json: () => { throw new Error("not json"); } } }));
    sw.handlers.push(sw.event({ data: { json: () => ({ title: 5, body: {} }) } }));
    await Promise.all(sw.waits);
    for (const n of sw.shown) {
      expect(n.title).toBe("HealthWise AI");
      expect(n.options.body).toBe("You have a new update in HealthWise AI.");
      expect(n.options.data.url).toBe("/");
    }
    expect(sw.shown).toHaveLength(3);
  });

  it("never shows more than a short title and body, whatever the server sends", async () => {
    sw.handlers.push(sw.event({ data: { json: () => ({ title: "T".repeat(500), body: "B".repeat(2000) }) } }));
    await Promise.all(sw.waits);
    expect(sw.shown[0].title.length).toBeLessThanOrEqual(80);
    expect(sw.shown[0].options.body.length).toBeLessThanOrEqual(160);
  });

  it.each(["https://evil.example/x", "//evil.example", "javascript:alert(1)", "/a/../../b", "/has space", "patient/reports", 42, null, undefined])("refuses the link %s and opens the home page instead", async (bad) => {
    sw.handlers.push(sw.event({ data: { json: () => ({ title: "x", body: "y", url: bad }) } }));
    await Promise.all(sw.waits);
    expect(sw.shown[0].options.data.url).toBe("/");
  });

  it("a tap focuses an open window of the app and moves it to the right route", async () => {
    const client = { url: "https://app.example.test/patient", focus: vi.fn(async () => {}), navigate: vi.fn(async () => {}) };
    sw.windows.push({ url: "https://other.example/", focus: vi.fn() }, client);
    const close = vi.fn();
    sw.handlers.notificationclick(sw.event({ notification: { close, data: { url: "/patient/reports/5" } } }));
    await Promise.all(sw.waits);
    expect(close).toHaveBeenCalled();
    expect(client.focus).toHaveBeenCalled();
    expect(client.navigate).toHaveBeenCalledWith("https://app.example.test/patient/reports/5");
    expect(sw.opened).toEqual([]);
  });

  it("a tap opens a new window when the app is not open, and a bad stored link opens the home page", async () => {
    sw.handlers.notificationclick(sw.event({ notification: { close: vi.fn(), data: { url: "/patient/appointments" } } }));
    sw.handlers.notificationclick(sw.event({ notification: { close: vi.fn(), data: { url: "https://evil.example" } } }));
    sw.handlers.notificationclick(sw.event({ notification: { close: vi.fn() } }));
    await Promise.all(sw.waits);
    expect(sw.opened).toEqual(["https://app.example.test/patient/appointments", "https://app.example.test/", "https://app.example.test/"]);
  });

  it("takes over at once when installed", () => {
    sw.handlers.install(sw.event({}));
    sw.handlers.activate(sw.event({}));
    expect(sw.self.skipWaiting).toHaveBeenCalled();
    expect(sw.self.clients.claim).toHaveBeenCalled();
  });
});
