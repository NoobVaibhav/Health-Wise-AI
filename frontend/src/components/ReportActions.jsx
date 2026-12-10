// The buttons at the top of a report page, and the "at a glance" strip under its title.
import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Copy, Download, FileText, ListChecks, Loader2 } from "lucide-react";
import { Button } from "./ui";
import useFileAction from "../hooks/useFileAction";
import { useFileViewer } from "../context/FileViewerContext";
import { fetchReportSummary } from "../services/reportApi";
import { copyText, notice, saveFile } from "../utils/fileActions";

/** One button, two real PDFs made by the server: the full analysis, or one page with only what matters. Each can be saved, viewed in the app, or printed.
 *  On a phone the file goes to the share sheet or the in-app viewer (whose buttons are a fresh tap); on a computer it downloads. A failure is always a message with a retry, never silence. */
export function DownloadMenu({ report }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const viewer = useFileViewer();
  useEffect(() => {
    const away = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("touchstart", away, { passive: true });
    const esc = (e) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("touchstart", away); document.removeEventListener("keydown", esc); };
  }, []);

  const save = useFileAction(async (mode) => {
    const file = await fetchReportSummary(report.id, mode);
    const how = await saveFile(file);
    if (how === "needs-tap") viewer.open(file, { title: mode === "short" ? "One-page summary" : "Full analysis" });         // the tap is over: the viewer's Save and Share buttons are a fresh one
    else if (how === "download") notice("The PDF was saved to your downloads.", "success");
  });
  const show = (mode) => { setOpen(false); viewer.open((opts) => fetchReportSummary(report.id, mode, opts), { title: mode === "short" ? "One-page summary" : "Full analysis" }); };
  const go = (mode) => { setOpen(false); save.run(mode); };

  const item = "flex w-full min-h-11 items-start gap-3 rounded-xl p-3 text-left hover:bg-slate-50";
  return (
    <div className="relative" ref={box}>
      <Button onClick={() => setOpen(!open)} disabled={save.busy} aria-haspopup="menu" aria-expanded={open}>
        {save.busy ? <Loader2 size={18} className="animate-spin" aria-hidden="true" /> : <Download size={18} aria-hidden="true" />} {save.busy ? "Making the PDF..." : "Download PDF"} <ChevronDown size={16} aria-hidden="true" />
      </Button>
      {save.error && !save.busy && <button type="button" onClick={save.retry} className="mt-1 block text-sm font-semibold text-red-700 underline">{save.error} Try again</button>}
      {open && (
        <div role="menu" className="absolute right-0 z-20 mt-2 w-[min(18rem,calc(100vw-2rem))] rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl">
          <button role="menuitem" onClick={() => go("short")} className={item}>
            <ListChecks size={20} className="mt-0.5 shrink-0 text-brand-700" aria-hidden="true" />
            <span><b className="block text-slate-900">One-page summary</b><span className="text-sm text-slate-500">Only what to look at first. Easy to show or send.</span></span>
          </button>
          <button role="menuitem" onClick={() => go("full")} className={item}>
            <FileText size={20} className="mt-0.5 shrink-0 text-brand-700" aria-hidden="true" />
            <span><b className="block text-slate-900">Full analysis</b><span className="text-sm text-slate-500">Every result, the numbers and the tips.</span></span>
          </button>
          <div className="mt-1 flex gap-1 border-t border-slate-100 pt-1">
            <button role="menuitem" onClick={() => show("short")} className="min-h-11 flex-1 rounded-xl px-2 text-sm font-semibold text-brand-700 hover:bg-brand-50">View summary</button>
            <button role="menuitem" onClick={() => show("full")} className="min-h-11 flex-1 rounded-xl px-2 text-sm font-semibold text-brand-700 hover:bg-brand-50">View analysis</button>
          </div>
        </div>
      )}
    </div>
  );
}

export function CopySummary({ text }) {
  const [done, setDone] = useState(false);
  if (!text) return null;
  const copy = async () => {
    if (await copyText(text)) { setDone(true); setTimeout(() => setDone(false), 2000); }
  };
  return <Button variant="secondary" onClick={copy}>{done ? <><Check size={18} className="text-emerald-600" /> Copied</> : <><Copy size={18} /> Copy summary</>}</Button>;
}

/** What matters most, in one line under the title, with a link down to the details. Built only from what the report already holds. */
export function AtAGlance({ report }) {
  if (!report.analysis_visible) return null;
  const ins = report.insights || {};
  const c = ins.counts;
  let tone, head, detail;
  if (c) {
    const names = (ins.priority || []).slice(0, 3).map((e) => e.name).join(", ");
    if (c.important) { tone = "border-amber-300 bg-amber-50 text-amber-900"; head = `${c.important} result${c.important === 1 ? "" : "s"} to look at first`; detail = `${names}${c.important > 3 ? " and more" : ""}. ${c.slight ? `${c.slight} slightly outside, ` : ""}${c.normal} normal.`; }
    else { tone = "border-emerald-300 bg-emerald-50 text-emerald-900"; head = "No result is far outside its range"; detail = `${c.normal} normal${c.slight ? `, ${c.slight} slightly outside` : ""}.`; }
  } else if (ins.metrics?.length || ins.key_findings?.length) {
    const look = [...(ins.metrics || []), ...(ins.key_findings || [])].filter((x) => x.concern === "attention");
    if (look.length) { tone = "border-amber-300 bg-amber-50 text-amber-900"; head = `${look.length} point${look.length === 1 ? "" : "s"} worth a look`; detail = look.slice(0, 3).map((x) => x.label || x.text).join("; ").slice(0, 160); }
    else { tone = "border-emerald-300 bg-emerald-50 text-emerald-900"; head = "Nothing in the report was marked as worth a look"; detail = "Please still read the full report."; }
  } else return null;
  const jump = () => document.getElementById("report-results")?.scrollIntoView({ behavior: "smooth", block: "start" });
  return (
    <div className={`flex flex-wrap items-center justify-between gap-2 rounded-2xl border px-4 py-3 ${tone}`}>
      <p><b>{head}.</b> <span className="text-sm">{detail}</span></p>
      <button onClick={jump} className="text-sm font-bold underline">See details</button>
    </div>
  );
}
