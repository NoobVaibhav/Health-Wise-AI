// The one place that opens, saves, shares and prints a file. Every screen uses these functions (through useFileAction and the file viewer), so a fix is made once.
//
// Why a blob and not a link: the files are private and the app signs in with a header, which a link or window.open cannot send. The file is fetched with the signed-in client as a Blob,
// so the long-lived token is never put in a URL. A short-lived signed URL was considered and not needed.
//
// Why not window.open: a phone browser (and an installed PWA or WebView) only lets a window open inside the tap itself; after the fetch's `await` the tap is over and the window is
// refused, silently. So the screen opens the in-app viewer at once (no popup) and the viewer shows the file when it has arrived.
import api from "../services/api";

export const MAX_FILE_BYTES = 40 * 1024 * 1024;          // a bigger file is refused with a message instead of freezing a phone
export const NOTICE_EVENT = "hw:notice";                 // anything below that must tell the person something (no print dialog here ...) sends it as an event; the app shows it as a toast
export const notice = (message, type = "error") => { try { window.dispatchEvent(new CustomEvent(NOTICE_EVENT, { detail: { message, type } })); } catch { /* no window: nothing to show */ } };

export class FileActionError extends Error {
  constructor(message, code = "failed", retry = true) { super(message); this.name = "FileActionError"; this.code = code; this.retry = retry; }
}

// ------------------------------------------------------------------ names and kinds
const MIME_BY_EXT = { pdf: "application/pdf", png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg", webp: "image/webp", gif: "image/gif", txt: "text/plain", csv: "text/csv" };

/** A name that is safe on every phone and computer: no folders, no control or reserved characters, not too long, and always with an extension. */
export function safeFileName(name, fallback = "HealthWise_file") {
  let text = String(name ?? "").normalize("NFC").replace(/[\u0000-\u001f\u007f\\/:*?"<>|]+/g, "_").replace(/\s+/g, " ").trim().replace(/^\.+/, "");
  if (!text) text = fallback;
  const ext = (/\.[\p{L}\p{N}]{1,8}$/u.exec(text) || [""])[0];                        // only a real extension (".pdf") counts as one
  const base = ext ? text.slice(0, -ext.length) : text;
  return base.slice(0, 100 - ext.length) + ext;
}

/** HealthWise_Report_2026-11-06.pdf: readable, dated, and without the patient's name or any identifier. */
export const datedFileName = (label, ext, when = new Date()) => `HealthWise_${safeFileName(label, "File").replace(/\.[^.]*$/, "").replace(/\s+/g, "_")}_${when.toISOString().slice(0, 10)}.${ext}`;

export const extensionOf = (name) => (String(name || "").split(".").pop() || "").toLowerCase();

/** "pdf" | "image" | "text" | "other", from the type the server sent and, when that is vague, the file's own name. */
export function fileKind(type, name) {
  const t = (type || "").toLowerCase();
  const byName = MIME_BY_EXT[extensionOf(name)] || "";
  const best = t && t !== "application/octet-stream" ? t : byName;
  if (best.includes("pdf")) return "pdf";
  if (best.startsWith("image/")) return "image";
  if (best.startsWith("text/")) return "text";
  return "other";
}

/** The file name the server wrote in Content-Disposition (filename*= for any script, or filename=), or null. */
export function nameFromDisposition(header) {
  if (!header) return null;
  const star = /filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)/.exec(header);
  if (star) { try { return decodeURIComponent(star[1].trim()); } catch { /* fall through to the plain name */ } }
  const plain = /filename\s*=\s*"?([^";]+)"?/.exec(header);
  return plain ? plain[1].trim() : null;
}

// ------------------------------------------------------------------ errors that say something
/** The text of a Blob. Blob.text() is missing in some older WebViews, so FileReader is the fallback. */
export function readBlobText(blob) {
  if (typeof blob?.text === "function") return blob.text();
  return new Promise((resolve, reject) => {
    if (typeof FileReader !== "function") return reject(new Error("no reader"));
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
}

async function blobErrorText(data) {
  try {
    if (data && typeof data === "object" && "size" in data) {
      const parsed = JSON.parse(await readBlobText(data));
      if (typeof parsed?.detail === "string") return parsed.detail;
    }
  } catch { /* not JSON: use the plain message */ }
  return null;
}

/** Turns anything that can go wrong while fetching a file into one clear sentence. */
export async function describeFileError(error) {
  if (error instanceof FileActionError) return error.message;
  const status = error?.response?.status;
  if (error?.code === "ERR_CANCELED") return "Cancelled.";
  if (status === 401) return "Your session has ended. Please log in again.";
  if (status === 403) return (await blobErrorText(error.response.data)) || "You do not have permission to open this file.";
  if (status === 404) return (await blobErrorText(error.response.data)) || "The file is no longer available.";
  if (status === 413) return "This file is too large to open here.";
  if (status === 422) return "The request was not accepted. Please go back and try again.";
  if (status >= 500) return (await blobErrorText(error.response.data)) || "The server could not prepare the file. Please try again.";
  if (error?.code === "ECONNABORTED") return "The server took too long to respond. The file may be large; please try again.";
  if (!error?.response) return "No connection to the server. Check your internet and try again.";
  return "The file could not be opened. Please try again.";
}

// ------------------------------------------------------------------ fetching
/** Fetches a private file with the signed-in client. Returns { blob, name, type, kind, size }. Checks the status and the type, enforces the size limit, reports progress (0-100). */
export async function fetchFile(url, { params, fallbackName = "HealthWise_file", onProgress, signal } = {}) {
  let res;
  try {
    res = await api.get(url, {
      params, signal, responseType: "blob",
      onDownloadProgress: (e) => { if (onProgress && e.total) onProgress(Math.min(100, Math.round((100 * e.loaded) / e.total))); },
    });
  } catch (error) {
    throw new FileActionError(await describeFileError(error), error?.code === "ERR_CANCELED" ? "cancelled" : "failed", error?.response?.status !== 403 && error?.response?.status !== 404);
  }
  const blob = res.data;
  if (!blob || typeof blob.size !== "number") throw new FileActionError("The server did not send a file.");
  if (blob.size === 0) throw new FileActionError("The file is empty, so there is nothing to show.", "empty", false);
  if (blob.size > MAX_FILE_BYTES) throw new FileActionError(`This file is ${(blob.size / 1048576).toFixed(0)} MB, which is too large to open here.`, "too-large", false);
  const headerType = (res.headers?.["content-type"] || blob.type || "").split(";")[0].trim().toLowerCase();
  if (headerType === "application/json" || headerType === "text/html") {                       // an error page or the app shell instead of the file
    throw new FileActionError((await blobErrorText(blob)) || "The server sent a page instead of the file. Please try again.");
  }
  const name = safeFileName(nameFromDisposition(res.headers?.["content-disposition"]) || fallbackName, fallbackName);
  const type = headerType && headerType !== "application/octet-stream" ? headerType : MIME_BY_EXT[extensionOf(name)] || headerType || "application/octet-stream";
  const typed = blob.type === type ? blob : new Blob([blob], { type });
  return { blob: typed, name, type, kind: fileKind(type, name), size: typed.size };
}

// ------------------------------------------------------------------ what this device can do (detected, never guessed from the browser's name)
const isNative = () => typeof window !== "undefined" && !!window.Capacitor?.isNativePlatform?.();
let nativeAdapter = null;                                                                                          // the Capacitor build sets this (see docs/FILES.md)

/** The Capacitor build calls this once with { save(file), share(file), open(file) } built on the Filesystem, Share and FileOpener plugins. Nothing else changes. */
export const setNativeFileAdapter = (adapter) => { nativeAdapter = adapter; };
export const canOpenInOtherApp = () => !!nativeAdapter?.open;

export const toFile = (file) => (typeof File === "function" ? new File([file.blob], file.name, { type: file.type }) : file.blob);
export const canShareFile = (file) => { if (nativeAdapter?.share) return true; try { return typeof navigator !== "undefined" && typeof navigator.share === "function" && typeof navigator.canShare === "function" && navigator.canShare({ files: [toFile(file)] }); } catch { return false; } };
const touchFirst = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches;
export const canPrint = () => typeof window !== "undefined" && typeof window.print === "function" && !isNative();
export const canShowPdfInline = () => typeof navigator !== "undefined" && navigator.pdfViewerEnabled === true && !isNative();

// ------------------------------------------------------------------ saving, sharing, printing
const KEEP_URL_MS = 60_000;                       // an object URL is released a minute after a download starts, never at once (some browsers read it late)

function downloadWithAnchor(file) {
  const url = URL.createObjectURL(file.blob);
  const a = document.createElement("a");
  a.href = url; a.download = file.name; a.rel = "noopener"; a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), KEEP_URL_MS);
}

/** Saves a file. Returns "native" | "share" | "download" | "needs-tap" | "cancelled".
 *  A touch device is offered the share sheet first (it can save to Files or Drive, and works where the download attribute is ignored); if the browser refuses it because the tap is over,
 *  "needs-tap" tells the caller to show the viewer, whose Save and Share buttons are a fresh tap. A computer simply downloads. */
export async function saveFile(file) {
  if (nativeAdapter?.save) { await nativeAdapter.save(file); return "native"; }
  if (touchFirst() && canShareFile(file)) {
    try { await navigator.share({ files: [toFile(file)], title: file.name }); return "share"; }
    catch (e) { if (e?.name === "AbortError") return "cancelled"; if (e?.name === "NotAllowedError") return "needs-tap"; /* any other refusal: try the download */ }
  }
  if (typeof document === "undefined") return "needs-tap";
  downloadWithAnchor(file);
  return "download";
}

export async function shareFile(file) {
  if (nativeAdapter?.share) { await nativeAdapter.share(file); return "native"; }
  if (!canShareFile(file)) throw new FileActionError("Sharing a file is not available on this device. Use Download instead.", "no-share", false);
  try { await navigator.share({ files: [toFile(file)], title: file.name }); return "share"; }
  catch (e) { if (e?.name === "AbortError") return "cancelled"; throw new FileActionError("The file could not be shared. Please try Download instead.", "share-failed", false); }
}

/** Opens the file in another app (the Capacitor build, through FileOpener); in a browser the viewer is the place to look, so this returns false. */
export async function openInOtherApp(file) {
  if (nativeAdapter?.open) { await nativeAdapter.open(file); return true; }
  return false;
}

function printFrame(src, isBlob) {
  return new Promise((resolve) => {
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
    const done = (ok) => { setTimeout(() => { frame.remove(); if (isBlob) URL.revokeObjectURL(src); }, 60_000); resolve(ok); };
    frame.onload = () => {
      try { frame.contentWindow.focus(); frame.contentWindow.print(); done(true); } catch { done(false); }
    };
    if (isBlob) frame.src = src; else frame.srcdoc = src;
    document.body.appendChild(frame);
  });
}

/** Prints a PDF or image file through a hidden frame. Returns false (and says why) where there is no print dialog; the person is then pointed to Download or Share. */
export async function printFile(file) {
  if (!canPrint()) { notice("Printing is not available on this device. Use Download or Share and print from there."); return false; }
  if (file.kind === "image") {
    const url = URL.createObjectURL(file.blob);
    const ok = await printFrame(`<!doctype html><html><head><title>${safeFileName(file.name)}</title><style>@page{margin:10mm}body{margin:0}img{max-width:100%}</style></head><body><img src="${url}" alt=""></body></html>`, false);
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
    if (!ok) notice("The print window could not be opened. Use Download or Share instead.");
    return ok;
  }
  const url = URL.createObjectURL(file.blob);
  const ok = await printFrame(url, true);
  if (!ok) notice("The print window could not be opened. Use Download or Share instead.");
  return ok;
}

/** Prints a page of HTML (a bill, a receipt) through a hidden frame: no popup, so it works in an installed PWA and after an await. */
export async function printHtml(title, html) {
  if (!canPrint()) { notice("Printing is not available on this device. Please use the Share button, or open this page in a browser to print."); return false; }
  const doc = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${safeFileName(title)}</title></head><body>${html}</body></html>`;
  const ok = await printFrame(doc, false);
  if (!ok) notice("The print window could not be opened. Please try again.");
  return ok;
}

/** Copies text. Uses the clipboard where the browser gives it, an old-style copy where it does not, and says so when neither works (so the person can select it by hand). */
export async function copyText(text) {
  try { if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(text); return true; } } catch { /* try the old way */ }
  try {
    const box = document.createElement("textarea");
    box.value = text; box.setAttribute("readonly", ""); box.style.cssText = "position:fixed;top:0;left:0;opacity:0";
    document.body.appendChild(box); box.select();
    const ok = document.execCommand?.("copy");
    box.remove();
    if (ok) return true;
  } catch { /* nothing worked */ }
  notice("Copying is not available here. Please select the text and copy it by hand.");
  return false;
}
