// What this browser can do about push notifications, and how to switch them on. Nothing here runs until the user presses the button in the settings,
// so the service worker is never registered for someone who did not ask for push.
export const SERVICE_WORKER_URL = "/sw.js";

const isIos = () => /iphone|ipad|ipod/i.test(navigator.userAgent || "") || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const isInstalled = () => window.matchMedia?.("(display-mode: standalone)")?.matches || navigator.standalone === true;

/** "unsupported" | "ios-install" | "blocked" | "default" | "granted" */
export function pushState() {
  if (typeof window === "undefined" || !("Notification" in window) || !("serviceWorker" in navigator)) return isIos() && !isInstalled() ? "ios-install" : "unsupported";
  if (isIos() && !isInstalled()) return "ios-install";
  if (!("PushManager" in window)) return "unsupported";
  return Notification.permission === "denied" ? "blocked" : Notification.permission;
}

export function urlBase64ToUint8Array(base64) {
  const padded = (base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(padded);
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

/** Asks for permission (the page has already explained why), registers the worker and returns the subscription as JSON text, or throws with a plain reason. */
export async function subscribeToPush(publicKey) {
  if (!publicKey) throw new Error("no-key");
  const permission = await Notification.requestPermission();
  if (permission !== "granted") throw new Error(permission === "denied" ? "blocked" : "dismissed");
  const registration = await navigator.serviceWorker.register(SERVICE_WORKER_URL);
  await navigator.serviceWorker.ready;
  const existing = await registration.pushManager.getSubscription();
  const subscription = existing || await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(publicKey) });
  return JSON.stringify(subscription);
}

export async function unsubscribeFromPush() {
  const registration = await navigator.serviceWorker?.getRegistration(SERVICE_WORKER_URL);
  const subscription = await registration?.pushManager.getSubscription();
  await subscription?.unsubscribe();
}
