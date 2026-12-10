// The in-app viewer for a private file: a full-screen layer that opens the moment the person taps (so there is no popup to be blocked), shows a loading state, then the file:
// a PDF (by the browser where it can, by PDF.js where it cannot), an image with zoom, or text, with Download, Share, Print and Close. Nothing leaves the app.
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { Download, FileQuestion, Loader2, Printer, RefreshCw, Share2, SquareArrowOutUpRight, X, ZoomIn, ZoomOut } from "lucide-react";
import { readBlobText, canPrint, canShareFile, canShowPdfInline, canOpenInOtherApp, describeFileError, openInOtherApp, printFile, saveFile, shareFile, notice } from "../utils/fileActions";

const PdfPages = lazy(() => import("./PdfPages"));
const MAX_TEXT = 200_000;

function ZoomImage({ url, title }) {
  const [zoom, setZoom] = useState(1);
  const btn = "grid h-11 min-w-11 place-items-center rounded-xl bg-white/10 px-3 text-white hover:bg-white/20 disabled:opacity-40";
  return (
    <div className="flex h-full flex-col">
      <div className="flex shrink-0 items-center justify-center gap-2 border-b border-white/10 py-1.5" role="group" aria-label="Zoom">
        <button type="button" className={btn} onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.5).toFixed(2)))} disabled={zoom <= 0.5} aria-label="Zoom out"><ZoomOut size={20} aria-hidden="true" /></button>
        <button type="button" className={btn} onClick={() => setZoom(1)} aria-label="Fit to screen">{Math.round(zoom * 100)}%</button>
        <button type="button" className={btn} onClick={() => setZoom((z) => Math.min(4, +(z + 0.5).toFixed(2)))} disabled={zoom >= 4} aria-label="Zoom in"><ZoomIn size={20} aria-hidden="true" /></button>
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-2" style={{ touchAction: "pan-x pan-y pinch-zoom" }} onDoubleClick={() => setZoom((z) => (z >= 2 ? 1 : 2))}>
        <img src={url} alt={title} className="mx-auto block max-w-none" style={{ width: `${zoom * 100}%`, maxWidth: zoom <= 1 ? "100%" : "none" }} />
      </div>
    </div>
  );
}

/** `source` is a file that is already here ({ blob, name, type, kind }) or a function that fetches it: ({ onProgress, signal }) => Promise<file>. */
export default function FileViewer({ title, source, onClose }) {
  const [state, setState] = useState({ status: "loading", progress: 0, file: null, message: "", retry: true });
  const [url, setUrl] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState("");
  const closeButton = useRef(null);
  const run = useRef(0);
  const controller = useRef(null);

  const load = useCallback(async () => {
    const mine = ++run.current;
    controller.current?.abort();
    controller.current = new AbortController();
    const { signal } = controller.current;
    setState({ status: "loading", progress: 0, file: null, message: "" });
    try {
      const file = typeof source === "function" ? await source({ onProgress: (p) => mine === run.current && setState((s) => ({ ...s, progress: p })), signal }) : source;
      if (mine !== run.current) return;
      setState({ status: "ready", progress: 100, file, message: "" });
    } catch (e) {
      if (mine !== run.current || e?.code === "cancelled") return;
      setState({ status: "error", progress: 0, file: null, message: await describeFileError(e), retry: !(e?.retry === false || e?.response?.status === 403 || e?.response?.status === 404) });
    }
  }, [source]);

  useEffect(() => { load(); return () => { run.current += 1; controller.current?.abort(); }; }, [load]);

  // the object URL lives as long as the viewer is open, and is released when it closes or the file changes (never earlier)
  useEffect(() => {
    const file = state.file;
    if (!file) { setUrl(null); return undefined; }
    const made = URL.createObjectURL(file.blob);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [state.file]);

  useEffect(() => {
    if (state.file?.kind !== "text") { setText(""); return; }
    let alive = true;
    readBlobText(state.file.blob).then((t) => alive && setText(t.length > MAX_TEXT ? `${t.slice(0, MAX_TEXT)}\n\n(The rest is not shown. Use Download to read all of it.)` : t)).catch(() => alive && setText(""));
    return () => { alive = false; };
  }, [state.file]);

  useEffect(() => {
    closeButton.current?.focus();
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = overflow; };
  }, [onClose]);

  const file = state.file;
  const act = (name, fn) => async () => {
    setBusy(name);
    try { await fn(); } catch (e) { notice(await describeFileError(e)); } finally { setBusy(""); }
  };
  const save = act("save", async () => { const how = await saveFile(file); if (how === "download") notice("The file was saved to your downloads.", "success"); });
  const share = act("share", () => shareFile(file));
  const print = act("print", () => printFile(file));
  const other = act("other", () => openInOtherApp(file));
  const btn = "inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-white/10 px-3 text-sm font-semibold text-white hover:bg-white/20 disabled:opacity-50";

  return (
    <div role="dialog" aria-modal="true" aria-label={title || "File"} className="fixed inset-0 z-[70] flex flex-col bg-slate-900/95 pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)]">
      <div className="flex shrink-0 flex-wrap items-center gap-2 border-b border-white/10 px-3 py-2">
        <h2 className="min-w-0 flex-1 truncate text-base font-bold text-white">{title || file?.name || "File"}</h2>
        {file && (
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className={btn} onClick={save} disabled={!!busy}><Download size={18} aria-hidden="true" /> Download</button>
            {canShareFile(file) && <button type="button" className={btn} onClick={share} disabled={!!busy}><Share2 size={18} aria-hidden="true" /> Share</button>}
            {(file.kind === "pdf" || file.kind === "image") && canPrint() && <button type="button" className={btn} onClick={print} disabled={!!busy}><Printer size={18} aria-hidden="true" /> Print</button>}
            {canOpenInOtherApp() && <button type="button" className={btn} onClick={other} disabled={!!busy}><SquareArrowOutUpRight size={18} aria-hidden="true" /> Open in another app</button>}
          </div>
        )}
        <button ref={closeButton} type="button" onClick={onClose} aria-label="Close" className="grid h-11 w-11 place-items-center rounded-xl bg-white/10 text-white hover:bg-white/20"><X size={22} aria-hidden="true" /></button>
      </div>

      <div className="min-h-0 flex-1">
        {state.status === "loading" && (
          <div role="status" aria-live="polite" className="grid h-full place-items-center text-white">
            <div className="text-center"><Loader2 size={36} className="mx-auto animate-spin" aria-hidden="true" /><p className="mt-3 text-sm font-semibold">Opening the file{state.progress ? ` (${state.progress}%)` : "..."}</p></div>
          </div>
        )}
        {state.status === "error" && (
          <div role="alert" className="grid h-full place-items-center p-6">
            <div className="max-w-sm rounded-2xl bg-white p-5 text-center">
              <FileQuestion size={32} className="mx-auto text-red-600" aria-hidden="true" />
              <p className="mt-2 font-semibold text-slate-900">{state.message}</p>
              <div className="mt-4 flex justify-center gap-2">
                {state.retry && <button type="button" onClick={load} className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-brand-600 px-4 text-sm font-bold text-white"><RefreshCw size={16} aria-hidden="true" /> Try again</button>}
                <button type="button" onClick={onClose} className="min-h-11 rounded-xl bg-slate-100 px-4 text-sm font-semibold text-slate-800">Close</button>
              </div>
            </div>
          </div>
        )}
        {state.status === "ready" && file && url && (
          file.kind === "image" ? <ZoomImage url={url} title={file.name} />
            : file.kind === "pdf" ? (canShowPdfInline()
              ? <iframe title={title || file.name} src={url} className="h-full w-full border-0 bg-white" />
              : <Suspense fallback={<div role="status" className="grid h-full place-items-center text-white"><Loader2 size={32} className="animate-spin" aria-hidden="true" /></div>}><PdfPages blob={file.blob} title={title || file.name} /></Suspense>)
              : file.kind === "text" ? <pre tabIndex={0} aria-label={file.name} className="h-full overflow-auto whitespace-pre-wrap break-words bg-white p-4 text-sm text-slate-900">{text}</pre>
                : <div className="grid h-full place-items-center p-6"><p className="max-w-sm rounded-2xl bg-white p-5 text-center font-semibold text-slate-900">This kind of file cannot be shown inside the app. Use Download or Share to open it in another app.</p></div>
        )}
      </div>
    </div>
  );
}
