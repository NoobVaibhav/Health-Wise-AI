// The shared file layer: names, kinds, error messages, the authenticated fetch, and the capability fallbacks (no download attribute, no Web Share, no print dialog, no clipboard).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.hoisted(() => vi.fn());
vi.mock("../services/api", () => ({ default: { get } }));
import {
  FileActionError, MAX_FILE_BYTES, NOTICE_EVENT, canPrint, copyText, datedFileName, describeFileError, extensionOf, fetchFile, fileKind, nameFromDisposition, printFile, printHtml,
  safeFileName, saveFile, setNativeFileAdapter, shareFile,
} from "./fileActions";

const blobOf = (text = "%PDF-1.4 hello", type = "application/pdf") => new Blob([text], { type });
const ok = (blob, headers = {}) => ({ data: blob, headers: { "content-type": blob.type, ...headers } });
const notices = [];
const onNotice = (e) => notices.push(e.detail);

beforeEach(() => { get.mockReset(); notices.length = 0; window.addEventListener(NOTICE_EVENT, onNotice); });
afterEach(() => { window.removeEventListener(NOTICE_EVENT, onNotice); setNativeFileAdapter(null); vi.unstubAllGlobals(); vi.useRealTimers(); delete window.Capacitor; });

describe("names", () => {
  it.each([
    ["Report A.pdf", "Report A.pdf"], ["../../etc/passwd", "_.._etc_passwd"], ["a/b\\c:d*e?f\"g<h>i|j.pdf", "a_b_c_d_e_f_g_h_i_j.pdf"], ["line\nbreak\u0000.pdf", "line_break_.pdf"],
    ["  spaced   out .pdf ", "spaced out .pdf"], [".hidden.pdf", "hidden.pdf"], ["रिपोर्ट.pdf", "रिपोर्ट.pdf"], ["", "HealthWise_file"], [null, "HealthWise_file"],
  ])("safeFileName(%j) is %j", (input, expected) => expect(safeFileName(input)).toBe(expected));

  it("keeps a long name short and keeps its extension", () => {
    const out = safeFileName(`${"x".repeat(300)}.pdf`);
    expect(out.length).toBeLessThanOrEqual(100);
    expect(out.endsWith(".pdf")).toBe(true);
  });

  it("makes a readable dated name that carries no patient identifier", () => {
    expect(datedFileName("Report", "pdf", new Date("2026-11-06T10:00:00Z"))).toBe("HealthWise_Report_2026-11-06.pdf");
    expect(datedFileName("One page summary", "pdf", new Date("2026-01-02T00:00:00Z"))).toBe("HealthWise_One_page_summary_2026-01-02.pdf");
  });

  it.each([
    ['attachment; filename="Report A.pdf"', "Report A.pdf"], ["attachment; filename=plain.pdf", "plain.pdf"],
    ["attachment; filename*=utf-8''Rahul%20P%C3%A2til%20%E2%80%93%20r.pdf", "Rahul Pâtil – r.pdf"], ["attachment; filename=\"fallback.pdf\"; filename*=UTF-8''real%20name.pdf", "real name.pdf"],
    ["attachment", null], ["", null], [undefined, null],
  ])("reads the name from %j", (header, expected) => expect(nameFromDisposition(header)).toBe(expected));

  it("reads the kind from the type, and from the name when the type is vague", () => {
    expect(fileKind("application/pdf", "x")).toBe("pdf");
    expect(fileKind("application/octet-stream", "scan.PNG")).toBe("image");
    expect(fileKind("", "photo.jpeg")).toBe("image");
    expect(fileKind("text/csv", "d.csv")).toBe("text");
    expect(fileKind("application/zip", "a.zip")).toBe("other");
    expect(extensionOf("a.b.PDF")).toBe("pdf");
  });
});

describe("error messages", () => {
  const blobError = (status, detail) => ({ response: { status, data: new Blob([JSON.stringify({ detail })], { type: "application/json" }) } });
  it.each([
    [{ response: { status: 401 } }, /session has ended/], [{ response: { status: 413 } }, /too large/], [{ response: { status: 422 } }, /not accepted/],
    [{ response: { status: 502, data: null } }, /could not prepare/], [{ code: "ECONNABORTED", response: undefined }, /took too long/], [{ message: "Network Error" }, /No connection/],
    [{ response: { status: 418 } }, /could not be opened/],
  ])("describes %j", async (error, pattern) => expect(await describeFileError(error)).toMatch(pattern));

  it("uses the server's own words from a blob error, and a clear default when there are none", async () => {
    expect(await describeFileError(blobError(403, "Patients get the file after the doctor has reviewed the report."))).toMatch(/after the doctor has reviewed/);
    expect(await describeFileError(blobError(404, "The original file is no longer available."))).toBe("The original file is no longer available.");
    expect(await describeFileError({ response: { status: 403, data: new Blob(["<html>"]) } })).toMatch(/do not have permission/);
    expect(await describeFileError({ response: { status: 404, data: null } })).toMatch(/no longer available/);
    expect(await describeFileError(new FileActionError("Own message."))).toBe("Own message.");
  });
});

describe("fetchFile", () => {
  it("fetches with the signed-in client as a blob and returns the name, type, kind and size", async () => {
    get.mockResolvedValue(ok(blobOf(), { "content-disposition": "attachment; filename*=utf-8''Rahul%20%E2%80%93%20Report.pdf" }));
    const file = await fetchFile("/reports/5/file", { fallbackName: "x.pdf" });
    expect(get).toHaveBeenCalledWith("/reports/5/file", expect.objectContaining({ responseType: "blob" }));
    expect(file).toMatchObject({ name: "Rahul – Report.pdf", type: "application/pdf", kind: "pdf" });
    expect(file.size).toBeGreaterThan(0);
  });

  it("never puts a token in the address", async () => {
    get.mockResolvedValue(ok(blobOf()));
    await fetchFile("/reports/5/file", { params: { mode: "short" } });
    expect(get.mock.calls[0][0]).not.toMatch(/token|bearer|auth/i);
    expect(JSON.stringify(get.mock.calls[0][1].params)).not.toMatch(/token|bearer|auth/i);
  });

  it("falls back to the name it was given, and to the type from the name when the server's type is vague", async () => {
    get.mockResolvedValue({ data: new Blob(["x"], { type: "" }), headers: { "content-type": "application/octet-stream" } });
    const file = await fetchFile("/f", { fallbackName: "Scan 1.png" });
    expect(file).toMatchObject({ name: "Scan 1.png", type: "image/png", kind: "image" });
  });

  it("reports progress as a percentage", async () => {
    get.mockImplementation(async (url, opts) => { opts.onDownloadProgress({ loaded: 50, total: 200 }); opts.onDownloadProgress({ loaded: 200, total: 200 }); return ok(blobOf()); });
    const seen = [];
    await fetchFile("/f", { onProgress: (p) => seen.push(p) });
    expect(seen).toEqual([25, 100]);
  });

  it("turns a failed request into one clear message and says whether a retry can help", async () => {
    get.mockRejectedValue({ response: { status: 404, data: new Blob([JSON.stringify({ detail: "The original file is no longer available." })]) } });
    await expect(fetchFile("/f")).rejects.toMatchObject({ name: "FileActionError", message: "The original file is no longer available.", retry: false });
    get.mockRejectedValue({ message: "Network Error" });
    await expect(fetchFile("/f")).rejects.toMatchObject({ message: expect.stringMatching(/No connection/), retry: true });
  });

  it("refuses an empty file, a file that is too big, and an error page sent in place of the file", async () => {
    get.mockResolvedValue(ok(new Blob([], { type: "application/pdf" })));
    await expect(fetchFile("/f")).rejects.toMatchObject({ code: "empty" });
    get.mockResolvedValue(ok({ size: MAX_FILE_BYTES + 1, type: "application/pdf" }));
    await expect(fetchFile("/f")).rejects.toMatchObject({ code: "too-large" });
    get.mockResolvedValue(ok(new Blob(["<!doctype html><title>app</title>"], { type: "text/html" })));
    await expect(fetchFile("/f")).rejects.toThrow(/sent a page instead of the file/);
    get.mockResolvedValue(ok(new Blob([JSON.stringify({ detail: "Not for you." })], { type: "application/json" })));
    await expect(fetchFile("/f")).rejects.toThrow("Not for you.");
  });

  it("a cancelled request is not an error message", async () => {
    get.mockRejectedValue({ code: "ERR_CANCELED" });
    await expect(fetchFile("/f")).rejects.toMatchObject({ code: "cancelled" });
  });
});

describe("saving, sharing and the capability fallbacks", () => {
  const file = { blob: blobOf(), name: "HealthWise_Report_2026-11-06.pdf", type: "application/pdf", kind: "pdf", size: 14 };
  const phone = (coarse) => vi.stubGlobal("matchMedia", (q) => ({ matches: coarse && q.includes("coarse"), media: q, addEventListener() {}, removeEventListener() {} }));
  const spyAnchor = () => {
    const clicks = [];
    const real = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag) => { const el = real(tag); if (tag === "a") el.click = () => clicks.push({ href: el.href, download: el.download }); return el; });
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:test/1"), revokeObjectURL: vi.fn() }));
    return clicks;
  };

  it("a computer downloads with the anchor and releases the object URL only after a minute, never at once", async () => {
    vi.useFakeTimers();
    phone(false);
    const clicks = spyAnchor();
    expect(await saveFile(file)).toBe("download");
    expect(clicks).toEqual([{ href: "blob:test/1", download: "HealthWise_Report_2026-11-06.pdf" }]);
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(59_000);
    expect(URL.revokeObjectURL).not.toHaveBeenCalled();
    vi.advanceTimersByTime(2_000);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:test/1");
  });

  it("a phone that can share files is offered the share sheet instead of a download the browser may ignore", async () => {
    phone(true);
    const share = vi.fn().mockResolvedValue();
    vi.stubGlobal("navigator", { share, canShare: () => true });
    expect(await saveFile(file)).toBe("share");
    expect(share.mock.calls[0][0].files[0].name).toBe("HealthWise_Report_2026-11-06.pdf");
  });

  it("when the share sheet is refused because the tap is over, it says a new tap is needed (the viewer then offers one)", async () => {
    phone(true);
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(Object.assign(new Error("x"), { name: "NotAllowedError" })), canShare: () => true });
    expect(await saveFile(file)).toBe("needs-tap");
  });

  it("closing the share sheet is not an error, and another refusal falls back to the download", async () => {
    phone(true);
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(Object.assign(new Error("x"), { name: "AbortError" })), canShare: () => true });
    expect(await saveFile(file)).toBe("cancelled");
    const clicks = spyAnchor();
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(new Error("weird")), canShare: () => true });
    expect(await saveFile(file)).toBe("download");
    expect(clicks).toHaveLength(1);
  });

  it("a phone without Web Share falls back to the download", async () => {
    phone(true);
    vi.stubGlobal("navigator", {});
    const clicks = spyAnchor();
    expect(await saveFile(file)).toBe("download");
    expect(clicks).toHaveLength(1);
  });

  it("the native app's adapter replaces all of it without the screens knowing", async () => {
    const adapter = { save: vi.fn().mockResolvedValue(), share: vi.fn().mockResolvedValue(), open: vi.fn() };
    setNativeFileAdapter(adapter);
    expect(await saveFile(file)).toBe("native");
    expect(await shareFile(file)).toBe("native");
    expect(adapter.save).toHaveBeenCalledWith(file);
  });

  it("sharing says plainly when this device cannot share a file", async () => {
    vi.stubGlobal("navigator", {});
    await expect(shareFile(file)).rejects.toMatchObject({ code: "no-share", message: expect.stringMatching(/Use Download/) });
  });

  it("a share the person closes is quiet; a failed one is a message", async () => {
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(Object.assign(new Error("x"), { name: "AbortError" })), canShare: () => true });
    expect(await shareFile(file)).toBe("cancelled");
    vi.stubGlobal("navigator", { share: vi.fn().mockRejectedValue(new Error("boom")), canShare: () => true });
    await expect(shareFile(file)).rejects.toMatchObject({ code: "share-failed" });
  });

  it("printing says so, and does nothing else, where there is no print dialog (the native app)", async () => {
    window.Capacitor = { isNativePlatform: () => true };
    expect(canPrint()).toBe(false);
    expect(await printFile(file)).toBe(false);
    expect(await printHtml("Bill", "<p>x</p>")).toBe(false);
    expect(notices.map((n) => n.message).join(" ")).toMatch(/Printing is not available/);
  });

  it("printing a page uses a hidden frame and never window.open (a popup is refused after an await)", async () => {
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    const printed = vi.fn();
    const real = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag) => {
      const el = real(tag);
      if (tag === "iframe") Object.defineProperty(el, "contentWindow", { value: { focus() {}, print: printed } });
      return el;
    });
    const done = printHtml("Invoice 1", "<h1>Bill</h1>");
    const frame = document.querySelector("iframe");
    expect(frame.getAttribute("aria-hidden")).toBe("true");
    expect(frame.srcdoc).toContain("<h1>Bill</h1>");
    frame.onload();
    expect(await done).toBe(true);
    frame.remove();
    expect(printed).toHaveBeenCalledTimes(1);
    expect(open).not.toHaveBeenCalled();
  });
});

describe("copying", () => {
  it("uses the clipboard, then the old way, and tells the person when neither works", async () => {
    vi.stubGlobal("navigator", { clipboard: { writeText: vi.fn().mockResolvedValue() } });
    expect(await copyText("abc")).toBe(true);
    vi.stubGlobal("navigator", { clipboard: { writeText: vi.fn().mockRejectedValue(new Error("denied")) } });
    document.execCommand = vi.fn(() => true);
    expect(await copyText("abc")).toBe(true);
    document.execCommand = vi.fn(() => false);
    expect(await copyText("abc")).toBe(false);
    expect(notices.at(-1).message).toMatch(/Copying is not available/);
  });
});
