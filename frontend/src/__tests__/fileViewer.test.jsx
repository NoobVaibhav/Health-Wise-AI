// The in-app viewer, the useFileAction hook, the Download menu and the study file link: opens at once on the tap, shows loading / the file / an error with a retry, closes cleanly,
// releases its object URL, and degrades where a browser has no inline PDF, no Web Share or no print dialog. Nothing here opens a popup.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";

const mocks = vi.hoisted(() => ({ fetchReportSummary: vi.fn(), fetchStudyFile: vi.fn(), toasts: [] }));
vi.mock("../services/reportApi", () => ({ fetchReportSummary: mocks.fetchReportSummary, fetchReportFile: vi.fn() }));
vi.mock("../services/diagnosticsApi", () => ({ fetchStudyFile: mocks.fetchStudyFile }));
vi.mock("../components/PdfPages", () => ({ default: ({ title }) => <div data-testid="pdfjs">PDF.js pages of {title}</div> }));
vi.mock("../components/Toast", () => ({ useToast: () => (message, type) => mocks.toasts.push({ message, type }) }));
import { FileViewerProvider, useFileViewer } from "../context/FileViewerContext";
import useFileAction from "../hooks/useFileAction";
import { DownloadMenu } from "../components/ReportActions";
import StudyFileLink from "../components/StudyFileLink";
import { FileActionError, notice, setNativeFileAdapter } from "../utils/fileActions";

const file = (over = {}) => ({ blob: new Blob(["%PDF-1.4"], { type: "application/pdf" }), name: "Report.pdf", type: "application/pdf", kind: "pdf", size: 8, ...over });
function Opener({ source, title = "Original report" }) {
  const viewer = useFileViewer();
  return <button type="button" onClick={() => viewer.open(source, { title })}>Open it</button>;
}
const show = (source, title) => render(<FileViewerProvider><Opener source={source} title={title} /></FileViewerProvider>);

let urls;
beforeEach(() => {
  mocks.toasts.length = 0;
  mocks.fetchReportSummary.mockReset();
  mocks.fetchStudyFile.mockReset();
  urls = { made: [], revoked: [] };
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => { const u = `blob:test/${urls.made.length + 1}`; urls.made.push(u); return u; }), revokeObjectURL: vi.fn((u) => urls.revoked.push(u)) }));
  vi.stubGlobal("matchMedia", (q) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} }));
  vi.stubGlobal("navigator", { pdfViewerEnabled: false, userAgent: "Mozilla/5.0 (Linux; Android 14)" });
  vi.spyOn(window, "open").mockReturnValue(null);
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); setNativeFileAdapter(null); delete window.Capacitor; });

describe("file viewer", () => {
  it("opens at once on the tap with a loading state, then shows the file, and never opens a popup", async () => {
    let resolve;
    show(() => new Promise((r) => { resolve = r; }));
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    expect(await screen.findByRole("dialog", { name: "Original report" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/Opening the file/);
    await act(async () => resolve(file()));
    expect(await screen.findByTestId("pdfjs")).toBeTruthy();
    expect(window.open).not.toHaveBeenCalled();
  });

  it("uses the browser's own PDF viewer where it has one, and PDF.js where it does not", async () => {
    vi.stubGlobal("navigator", { pdfViewerEnabled: true });
    const { unmount } = show(async () => file());
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    const frame = await screen.findByTitle("Original report");
    expect(frame.tagName).toBe("IFRAME");
    expect(frame.getAttribute("src")).toMatch(/^blob:/);
    expect(screen.queryByTestId("pdfjs")).toBeNull();
    unmount();
    vi.stubGlobal("navigator", { pdfViewerEnabled: false });
    show(async () => file());
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    expect(await screen.findByTestId("pdfjs")).toBeTruthy();
  });

  it("shows an image with zoom controls", async () => {
    show(async () => file({ kind: "image", type: "image/png", name: "scan.png", blob: new Blob(["x"], { type: "image/png" }) }), "Scan");
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    const img = await screen.findByRole("img", { name: "scan.png" });
    expect(img.style.width).toBe("100%");
    await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(screen.getByRole("img", { name: "scan.png" }).style.width).toBe("150%");
    await userEvent.click(screen.getByRole("button", { name: "Fit to screen" }));
    expect(screen.getByRole("img", { name: "scan.png" }).style.width).toBe("100%");
  });

  it("shows text, and says plainly when a kind of file cannot be shown inside the app", async () => {
    const { unmount } = show(async () => file({ kind: "text", type: "text/plain", name: "n.txt", blob: new Blob(["Hello patient"], { type: "text/plain" }) }));
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    expect(await screen.findByText("Hello patient")).toBeTruthy();
    unmount();
    show(async () => file({ kind: "other", type: "application/zip", name: "a.zip" }));
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    expect(await screen.findByText(/cannot be shown inside the app/)).toBeTruthy();
  });

  it("shows a clear message with Try again, and the retry loads the file", async () => {
    const loader = vi.fn().mockRejectedValueOnce(new FileActionError("The original file is no longer available.", "failed", true)).mockResolvedValueOnce(file());
    show(loader);
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/no longer available/);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByTestId("pdfjs")).toBeTruthy();
    expect(loader).toHaveBeenCalledTimes(2);
  });

  it("an error with no message of its own still says something useful, and a refusal has no pointless Try again", async () => {
    show(() => Promise.reject({ response: { status: 403 } }));
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/do not have permission/);
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Close" })).toHaveLength(2);                 // the header X and the one in the message
  });

  it("closes with the button and with Escape, and releases the object URL only when it closes", async () => {
    show(async () => file());
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    await screen.findByTestId("pdfjs");
    expect(urls.made).toHaveLength(1);
    expect(urls.revoked).toEqual([]);
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(urls.revoked).toEqual(urls.made);
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    await userEvent.click(await screen.findByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(urls.revoked.length).toBe(urls.made.length);
  });

  it("the Close button has the focus when it opens, and the page behind does not scroll", async () => {
    show(async () => file());
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    const close = await screen.findByRole("button", { name: "Close" });
    expect(document.activeElement).toBe(close);
    expect(document.body.style.overflow).toBe("hidden");
    await userEvent.click(close);
    expect(document.body.style.overflow).not.toBe("hidden");
  });

  it("Download saves the file and says so; Share appears only where the device can share files; Print only where there is a print dialog", async () => {
    const clicks = [];
    const real = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag) => { const el = real(tag); if (tag === "a") el.click = () => clicks.push(el.download); return el; });
    window.print = vi.fn();
    const { unmount } = show(async () => file());
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    await screen.findByTestId("pdfjs");
    expect(screen.queryByRole("button", { name: /Share/ })).toBeNull();
    expect(screen.getByRole("button", { name: /Print/ })).toBeTruthy();
    const events = [];
    const on = (e) => events.push(e.detail.message);
    window.addEventListener("hw:notice", on);
    await userEvent.click(screen.getByRole("button", { name: /Download/ }));
    await waitFor(() => expect(clicks).toEqual(["Report.pdf"]));
    expect(events.join(" ")).toMatch(/saved to your downloads/);
    window.removeEventListener("hw:notice", on);
    unmount();
    vi.stubGlobal("navigator", { pdfViewerEnabled: false, share: vi.fn(), canShare: () => true });
    window.Capacitor = { isNativePlatform: () => true };
    show(async () => file());
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    await screen.findByTestId("pdfjs");
    expect(screen.getByRole("button", { name: /Share/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Print/ })).toBeNull();                 // the native app has no print dialog
  });

  it("the native app can offer 'Open in another app' through its adapter", async () => {
    const open = vi.fn().mockResolvedValue();
    setNativeFileAdapter({ save: vi.fn(), share: vi.fn(), open });
    show(async () => file());
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    await userEvent.click(await screen.findByRole("button", { name: /Open in another app/ }));
    expect(open).toHaveBeenCalled();
  });

  it("a notice from the file layer becomes a message the person can see", async () => {
    render(<FileViewerProvider><p>page</p></FileViewerProvider>);
    act(() => notice("Printing is not available here."));
    expect(mocks.toasts).toEqual([{ message: "Printing is not available here.", type: "error" }]);
    act(() => notice("Saved.", "success"));
    expect(mocks.toasts.at(-1)).toEqual({ message: "Saved.", type: "success" });
  });
});

describe("useFileAction", () => {
  it("is busy while it works, then done", async () => {
    let finish;
    const { result } = renderHook(() => useFileAction(() => new Promise((r) => { finish = r; })));
    let promise;
    act(() => { promise = result.current.run(); });
    expect(result.current.busy).toBe(true);
    await act(async () => { finish("done"); await promise; });
    expect(result.current.busy).toBe(false);
    expect(result.current.error).toBe("");
  });

  it("turns a failure into a message (also as a toast), and retry repeats the same call", async () => {
    const action = vi.fn().mockRejectedValueOnce({ response: { status: 404 } }).mockResolvedValueOnce("ok");
    const { result } = renderHook(() => useFileAction(action));
    await act(async () => { await result.current.run("a", 2); });
    expect(result.current.error).toMatch(/no longer available/);
    expect(mocks.toasts.at(-1)).toMatchObject({ type: "error", message: expect.stringMatching(/no longer available/) });
    await act(async () => { await result.current.retry(); });
    expect(action).toHaveBeenLastCalledWith("a", 2);
    expect(result.current.error).toBe("");
  });

  it("a cancelled action (the share sheet was closed) is not an error", async () => {
    const { result } = renderHook(() => useFileAction(() => Promise.reject(new FileActionError("x", "cancelled"))));
    await act(async () => { await result.current.run(); });
    expect(result.current.error).toBe("");
    expect(mocks.toasts).toEqual([]);
  });
});

describe("download menu", () => {
  const report = { id: 14 };

  it("makes the PDF on the server and saves it, with a busy button while it works", async () => {
    const clicks = [];
    const real = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag) => { const el = real(tag); if (tag === "a") el.click = () => clicks.push(el.download); return el; });
    let finish;
    mocks.fetchReportSummary.mockImplementation(() => new Promise((r) => { finish = r; }));
    render(<FileViewerProvider><DownloadMenu report={report} /></FileViewerProvider>);
    await userEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: /One-page summary/ }));
    expect((await screen.findByRole("button", { name: /Making the PDF/ })).disabled).toBe(true);
    await act(async () => finish(file({ name: "HealthWise_Summary_2026-11-06.pdf" })));
    await waitFor(() => expect(clicks).toEqual(["HealthWise_Summary_2026-11-06.pdf"]));
    expect(mocks.fetchReportSummary).toHaveBeenCalledWith(14, "short");
    expect(window.open).not.toHaveBeenCalled();
  });

  it("shows the reason and a retry when the server cannot make it", async () => {
    mocks.fetchReportSummary.mockRejectedValueOnce(new FileActionError("The server could not prepare the file. Please try again.")).mockResolvedValueOnce(file());
    const real = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag) => { const el = real(tag); if (tag === "a") el.click = () => {}; return el; });
    render(<FileViewerProvider><DownloadMenu report={report} /></FileViewerProvider>);
    await userEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: /Full analysis/ }));
    const retry = await screen.findByRole("button", { name: /could not prepare the file.*Try again/ });
    await userEvent.click(retry);
    await waitFor(() => expect(mocks.fetchReportSummary).toHaveBeenCalledTimes(2));
    expect(mocks.fetchReportSummary).toHaveBeenLastCalledWith(14, "full");
    await waitFor(() => expect(screen.queryByRole("button", { name: /Try again/ })).toBeNull());
  });

  it("when the share sheet needs a fresh tap, the viewer opens with the file and its Save and Share buttons", async () => {
    vi.stubGlobal("matchMedia", (q) => ({ matches: q.includes("coarse"), media: q, addEventListener() {}, removeEventListener() {} }));
    vi.stubGlobal("navigator", { pdfViewerEnabled: false, canShare: () => true, share: vi.fn().mockRejectedValue(Object.assign(new Error("x"), { name: "NotAllowedError" })) });
    mocks.fetchReportSummary.mockResolvedValue(file());
    render(<FileViewerProvider><DownloadMenu report={report} /></FileViewerProvider>);
    await userEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: /Full analysis/ }));
    const dialog = await screen.findByRole("dialog", { name: "Full analysis" });
    expect(within(dialog).getByRole("button", { name: /Download/ })).toBeTruthy();
  });

  it("View opens the summary in the viewer without any download", async () => {
    mocks.fetchReportSummary.mockImplementation(async () => file());
    render(<FileViewerProvider><DownloadMenu report={report} /></FileViewerProvider>);
    await userEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    await userEvent.click(screen.getByRole("menuitem", { name: "View summary" }));
    expect(await screen.findByRole("dialog", { name: "One-page summary" })).toBeTruthy();
    await waitFor(() => expect(mocks.fetchReportSummary).toHaveBeenCalledWith(14, "short", expect.anything()));
  });

  it("the menu closes with Escape and a tap outside", async () => {
    render(<FileViewerProvider><DownloadMenu report={report} /><p>elsewhere</p></FileViewerProvider>);
    await userEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    expect(screen.getByRole("menu")).toBeTruthy();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Download PDF/ }));
    await userEvent.click(screen.getByText("elsewhere"));
    expect(screen.queryByRole("menu")).toBeNull();
  });
});

describe("scan file link", () => {
  it("opens the scan in the viewer, with the file's own name as the title", async () => {
    mocks.fetchStudyFile.mockImplementation(async () => file({ kind: "image", type: "image/png", name: "chest.png", blob: new Blob(["x"], { type: "image/png" }) }));
    render(<FileViewerProvider><StudyFileLink file={{ id: 3, filename: "chest.png" }} /></FileViewerProvider>);
    await userEvent.click(screen.getByRole("button", { name: "chest.png" }));
    expect(await screen.findByRole("dialog", { name: "chest.png" })).toBeTruthy();
    expect(await screen.findByRole("img", { name: "chest.png" })).toBeTruthy();
    expect(window.open).not.toHaveBeenCalled();
  });
});

describe("accessibility of the viewer (axe-core)", () => {
  it("has no violations while loading, with a file, and with an error", async () => {
    const check = async (container) => (await axe.run(container, { rules: { "color-contrast": { enabled: false } }, resultTypes: ["violations"] })).violations.map((v) => `${v.id}: ${v.nodes[0]?.target?.join(" ")}`);
    let resolve;
    const { container, unmount } = show(() => new Promise((r) => { resolve = r; }));
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    await screen.findByRole("dialog");
    expect(await check(document.body)).toEqual([]);
    await act(async () => resolve(file()));
    await screen.findByTestId("pdfjs");
    expect(await check(document.body)).toEqual([]);
    unmount();
    show(() => Promise.reject({ response: { status: 404 } }));
    await userEvent.click(screen.getByRole("button", { name: "Open it" }));
    await screen.findByRole("alert");
    expect(await check(document.body)).toEqual([]);
    void container;
  });
});
