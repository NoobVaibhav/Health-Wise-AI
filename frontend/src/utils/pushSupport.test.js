import { afterEach, describe, expect, it, vi } from "vitest";
import { pushState, subscribeToPush, urlBase64ToUint8Array } from "./pushSupport";

const setEnv = ({ userAgent = "Mozilla/5.0 (Linux; Android 14) Chrome", platform = "Linux armv8l", touch = 5, standalone = false, notification, serviceWorker, pushManager } = {}) => {
  vi.stubGlobal("navigator", { userAgent, platform, maxTouchPoints: touch, standalone: standalone || undefined, ...(serviceWorker ? { serviceWorker } : {}) });
  vi.stubGlobal("matchMedia", () => ({ matches: standalone }));
  window.matchMedia = () => ({ matches: standalone });
  if (notification) window.Notification = notification; else delete window.Notification;
  if (pushManager) window.PushManager = function PushManager() {}; else delete window.PushManager;
};

afterEach(() => { vi.unstubAllGlobals(); delete window.Notification; delete window.PushManager; });

describe("push support", () => {
  it("is unsupported when the browser has no notifications or service workers", () => {
    setEnv({});
    expect(pushState()).toBe("unsupported");
  });

  it("is blocked when the user said no, and ready when they have not been asked", () => {
    setEnv({ notification: { permission: "denied" }, serviceWorker: {}, pushManager: true });
    expect(pushState()).toBe("blocked");
    setEnv({ notification: { permission: "default" }, serviceWorker: {}, pushManager: true });
    expect(pushState()).toBe("default");
    setEnv({ notification: { permission: "granted" }, serviceWorker: {}, pushManager: true });
    expect(pushState()).toBe("granted");
  });

  it("tells an iPhone user to install the app first, and only then offers push", () => {
    const iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari";
    setEnv({ userAgent: iphone, platform: "iPhone", notification: { permission: "default" }, serviceWorker: {}, pushManager: true });
    expect(pushState()).toBe("ios-install");
    setEnv({ userAgent: iphone, platform: "iPhone", standalone: true, notification: { permission: "default" }, serviceWorker: {}, pushManager: true });
    expect(pushState()).toBe("default");
    setEnv({ userAgent: iphone, platform: "iPhone" });
    expect(pushState()).toBe("ios-install");
  });

  it("has no PushManager means unsupported", () => {
    setEnv({ notification: { permission: "default" }, serviceWorker: {} });
    expect(pushState()).toBe("unsupported");
  });

  it("decodes the server's public key", () => {
    expect(Array.from(urlBase64ToUint8Array("AQID"))).toEqual([1, 2, 3]);
    expect(Array.from(urlBase64ToUint8Array("-_8"))).toEqual([251, 255]);
  });

  it("does not ask the browser anything without a server key, and reports a refusal clearly", async () => {
    const request = vi.fn().mockResolvedValue("denied");
    setEnv({ notification: { permission: "default", requestPermission: request }, serviceWorker: {}, pushManager: true });
    await expect(subscribeToPush(null)).rejects.toThrow("no-key");
    expect(request).not.toHaveBeenCalled();
    await expect(subscribeToPush("AQID")).rejects.toThrow("blocked");
    request.mockResolvedValue("default");
    await expect(subscribeToPush("AQID")).rejects.toThrow("dismissed");
  });

  it("registers the worker and returns the subscription as text when the user allows", async () => {
    const subscription = { endpoint: "https://push.example.test/abc", toJSON() { return { endpoint: this.endpoint }; } };
    const registration = { pushManager: { getSubscription: vi.fn().mockResolvedValue(null), subscribe: vi.fn().mockResolvedValue(subscription) } };
    const serviceWorker = { register: vi.fn().mockResolvedValue(registration), ready: Promise.resolve(registration) };
    setEnv({ notification: { permission: "default", requestPermission: vi.fn().mockResolvedValue("granted") }, serviceWorker, pushManager: true });
    const text = await subscribeToPush("AQID");
    expect(serviceWorker.register).toHaveBeenCalledWith("/sw.js");
    expect(registration.pushManager.subscribe).toHaveBeenCalledWith(expect.objectContaining({ userVisibleOnly: true }));
    expect(JSON.parse(text).endpoint).toBe("https://push.example.test/abc");
  });
});
