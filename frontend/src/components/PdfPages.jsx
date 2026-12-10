// A PDF drawn inside the app, page by page, for the phones whose browser cannot show a PDF itself (Android Chrome, WebViews). PDF.js is loaded only when this is needed:
// a computer that shows PDFs itself, and every other screen, never downloads it.
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";

const MAX_PIXELS = 16_000_000;                       // a limit on one page's canvas, so a huge page cannot freeze a phone

export default function PdfPages({ blob, title }) {
  const box = useRef(null);
  const canvas = useRef(null);
  const [doc, setDoc] = useState(null);
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const [problem, setProblem] = useState("");
  const [drawing, setDrawing] = useState(true);
  const [boxWidth, setBoxWidth] = useState(0);                  // the page is drawn again when the screen turns or the window changes size

  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver !== "function") return undefined;
    const watch = new ResizeObserver(([entry]) => setBoxWidth(Math.round(entry.contentRect.width / 24) * 24));              // rounded, so a small change does not redraw
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  useEffect(() => {
    let cancelled = false;
    let loaded = null;
    (async () => {
      try {
        const pdfjs = await import("pdfjs-dist/legacy/build/pdf.min.mjs");
        const worker = (await import("pdfjs-dist/legacy/build/pdf.worker.min.mjs?url")).default;
        pdfjs.GlobalWorkerOptions.workerSrc = worker;
        const data = new Uint8Array(await blob.arrayBuffer());
        loaded = await pdfjs.getDocument({ data }).promise;
        if (cancelled) { loaded.destroy(); return; }
        setDoc(loaded);
      } catch {
        if (!cancelled) setProblem("This PDF could not be shown here. Use Download or Share to open it in another app.");
      }
    })();
    return () => { cancelled = true; if (loaded) loaded.destroy(); };
  }, [blob]);

  useEffect(() => {
    if (!doc || !canvas.current) return undefined;
    let task = null;
    let cancelled = false;
    setDrawing(true);
    (async () => {
      try {
        const p = await doc.getPage(page);
        const width = Math.max(240, (box.current?.clientWidth || 360) - 16);
        const base = p.getViewport({ scale: 1 });
        let scale = (width / base.width) * zoom;
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const pixels = base.width * scale * dpr * base.height * scale * dpr;
        if (pixels > MAX_PIXELS) scale *= Math.sqrt(MAX_PIXELS / pixels);
        const viewport = p.getViewport({ scale: scale * dpr });
        const c = canvas.current;
        c.width = Math.floor(viewport.width); c.height = Math.floor(viewport.height);
        c.style.width = `${Math.floor(viewport.width / dpr)}px`; c.style.height = `${Math.floor(viewport.height / dpr)}px`;
        task = p.render({ canvasContext: c.getContext("2d"), viewport });
        await task.promise;
        if (!cancelled) setDrawing(false);
      } catch (e) {
        if (!cancelled && e?.name !== "RenderingCancelledException") setProblem("This page could not be drawn. Use Download or Share to open the file in another app.");
      }
    })();
    return () => { cancelled = true; if (task) task.cancel(); };
  }, [doc, page, zoom, boxWidth]);

  if (problem) return <p role="alert" className="m-6 rounded-2xl bg-amber-50 p-4 text-sm font-medium text-amber-900">{problem}</p>;
  const pages = doc?.numPages || 0;
  const btn = "grid h-11 min-w-11 place-items-center rounded-xl bg-white/10 px-3 text-white hover:bg-white/20 disabled:opacity-40";
  return (
    <div ref={box} className="flex h-full flex-col">
      <div className="flex shrink-0 items-center justify-center gap-2 border-b border-white/10 py-1.5" role="group" aria-label={`${title || "PDF"}: pages and zoom`}>
        <button type="button" className={btn} onClick={() => setPage((n) => Math.max(1, n - 1))} disabled={page <= 1} aria-label="Previous page"><ChevronLeft size={20} aria-hidden="true" /></button>
        <span className="min-w-24 text-center text-sm font-semibold text-white" aria-live="polite">{pages ? `Page ${page} of ${pages}` : "Loading..."}</span>
        <button type="button" className={btn} onClick={() => setPage((n) => Math.min(pages, n + 1))} disabled={page >= pages} aria-label="Next page"><ChevronRight size={20} aria-hidden="true" /></button>
        <button type="button" className={btn} onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))} disabled={zoom <= 0.5} aria-label="Zoom out"><ZoomOut size={20} aria-hidden="true" /></button>
        <button type="button" className={btn} onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))} disabled={zoom >= 4} aria-label="Zoom in"><ZoomIn size={20} aria-hidden="true" /></button>
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-2 text-center" style={{ touchAction: "pan-x pan-y pinch-zoom" }}>
        <canvas ref={canvas} role="img" aria-label={`${title || "PDF"}, page ${page}`} className={`mx-auto bg-white shadow-xl ${drawing ? "opacity-60" : ""}`} />
      </div>
    </div>
  );
}
