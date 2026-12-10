// The bell in the top bar: an unread badge, and a short list of the latest notifications. "See all" opens the full page.
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, X } from "lucide-react";
import { useNotifications } from "../context/NotificationsContext";
import { strings } from "../utils/notificationStrings";
import { timeAgo } from "./DataViews";

export default function NotificationBell() {
  const { unread, latest, language, markRead, markAllRead, dismiss } = useNotifications();
  const t = strings(language);
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === "Escape") setOpen(false); };
    const onClick = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onClick);
    document.addEventListener("touchstart", onClick, { passive: true });
    return () => { document.removeEventListener("keydown", onKey); document.removeEventListener("mousedown", onClick); document.removeEventListener("touchstart", onClick); };
  }, [open]);

  const openOne = (n) => {
    markRead(n.id);
    setOpen(false);
    if (n.link) navigate(n.link);
  };

  return (
    <div ref={box} className="relative">
      <button type="button" onClick={() => setOpen((v) => !v)} aria-haspopup="true" aria-expanded={open} aria-label={unread ? t.bellUnread(unread) : t.bell}
        className="relative grid h-11 w-11 place-items-center rounded-xl text-slate-700 hover:bg-slate-100 focus:outline-none focus-visible:ring-4 focus-visible:ring-brand-100">
        <Bell size={22} aria-hidden="true" />
        {unread > 0 && <span aria-hidden="true" className="absolute right-1 top-1 min-w-[1.15rem] rounded-full bg-red-600 px-1 text-center text-[11px] font-bold leading-[1.15rem] text-white">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div role="dialog" aria-label={t.notifications} className="fixed inset-x-3 top-16 z-40 max-h-[75dvh] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-2 shadow-2xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-12 sm:w-96">
          <div className="flex items-center justify-between gap-2 px-2 py-1.5">
            <h2 className="text-base font-bold text-slate-900">{t.notifications}</h2>
            {unread > 0 && <button type="button" onClick={markAllRead} className="min-h-11 rounded-lg px-2 text-sm font-semibold text-brand-700 hover:bg-brand-50">{t.markAllRead}</button>}
          </div>
          {latest.length === 0 ? <p className="px-3 py-6 text-center text-sm text-slate-500">{t.empty}</p> : (
            <ul className="divide-y divide-slate-100">
              {latest.slice(0, 8).map((n) => (
                <li key={n.id} className="flex items-start gap-1">
                  <button type="button" onClick={() => openOne(n)} className={`min-h-11 flex-1 rounded-xl px-3 py-2.5 text-left hover:bg-slate-50 ${n.status === "read" ? "" : "bg-brand-50/60"}`}>
                    <span className="flex items-center gap-2 text-sm font-bold text-slate-900">
                      {n.status !== "read" && <span aria-label={t.unread} className="h-2 w-2 shrink-0 rounded-full bg-brand-600" />}
                      {n.priority === "URGENT" && <span className="rounded bg-red-100 px-1.5 text-[11px] font-bold text-red-700">!</span>}
                      <span className="break-words">{n.title}</span>
                    </span>
                    <span className="mt-0.5 block break-words text-sm text-slate-600">{n.body}</span>
                    <span className="mt-1 block text-xs text-slate-500">{timeAgo(n.created_at)}</span>
                  </button>
                  <button type="button" onClick={() => dismiss(n.id)} aria-label={`${t.dismiss}: ${n.title}`} className="grid h-11 w-11 shrink-0 place-items-center rounded-xl text-slate-500 hover:bg-slate-100"><X size={18} aria-hidden="true" /></button>
                </li>
              ))}
            </ul>
          )}
          <div className="flex items-center justify-between gap-2 border-t border-slate-100 px-1 pt-2">
            <Link to="/notifications" onClick={() => setOpen(false)} className="grid min-h-11 flex-1 place-items-center rounded-xl text-sm font-bold text-brand-700 hover:bg-brand-50">{t.seeAll}</Link>
            <Link to="/notification-settings" onClick={() => setOpen(false)} className="grid min-h-11 flex-1 place-items-center rounded-xl text-sm font-semibold text-slate-700 hover:bg-slate-100">{t.settings}</Link>
          </div>
        </div>
      )}
    </div>
  );
}
