// All notifications of the signed-in user: grouped by day, filtered by unread or by category, with read, dismiss and "open" actions.
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Settings, X } from "lucide-react";
import usePagedFetch from "../../hooks/usePagedFetch";
import ShowMore from "../../components/ShowMore";
import { useAuth } from "../../context/AuthContext";
import { useNotifications } from "../../context/NotificationsContext";
import { dismissNotification, listNotifications, markAllNotificationsRead, markNotificationRead } from "../../services/notificationApi";
import { PAGE_SIZE } from "../../services/paged";
import { strings } from "../../utils/notificationStrings";
import { timeAgo } from "../../components/DataViews";
import { Button } from "../../components/ui";
import { EmptyState, ErrorBox, Loading, PageTitle } from "../../components/Feedback";

const CATEGORIES = ["medicine", "appointment", "reports", "billing", "health", "work", "security"];

export function dayLabel(iso, t, now = new Date()) {
  const d = new Date(iso);
  const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((start(now) - start(d)) / 86400000);
  if (diff === 0) return t.today;
  if (diff === 1) return t.yesterday;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

export default function NotificationCentre() {
  const { user } = useAuth();
  const { language, refresh } = useNotifications();
  const t = strings(language);
  const navigate = useNavigate();
  const [filter, setFilter] = useState("all");               // all | unread | a category
  const query = filter === "unread" ? { unread: true } : CATEGORIES.includes(filter) ? { category: filter } : {};
  const { data, total, loading, loadingMore, error, reload, loadMore, hasMore } = usePagedFetch(
    (offset) => listNotifications({ ...query, limit: PAGE_SIZE, offset }).then(({ rows, total: all }) => ({ rows, total: all })), [filter]);
  const [gone, setGone] = useState([]);                       // dismissed in this view

  const open = async (n) => {
    if (n.status !== "read") { await markNotificationRead(n.id).catch(() => {}); refresh(); }
    if (n.link) navigate(n.link);
  };
  const dismiss = async (n) => { setGone((g) => [...g, n.id]); await dismissNotification(n.id).catch(() => {}); refresh(); };
  const readAll = async () => { await markAllNotificationsRead().catch(() => {}); await reload(); refresh(); };

  const rows = (data || []).filter((n) => !gone.includes(n.id));
  const groups = [];
  for (const n of rows) {
    const label = dayLabel(n.created_at, t);
    if (!groups.length || groups[groups.length - 1].label !== label) groups.push({ label, items: [] });
    groups[groups.length - 1].items.push(n);
  }
  const chips = [["all", t.all], ["unread", t.unread], ...CATEGORIES.filter((c) => c !== "work" || user.role !== "PATIENT").map((c) => [c, t.categories[c]])];

  return (
    <div className="space-y-5">
      <PageTitle title={t.notifications} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div role="group" aria-label={t.notifications} className="-mx-1 flex max-w-full gap-2 overflow-x-auto px-1 pb-1 sm:flex-wrap sm:overflow-visible">
          {chips.map(([key, label]) => (
            <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}
              className={`min-h-11 shrink-0 rounded-full px-4 text-sm font-semibold ${filter === key ? "bg-brand-600 text-white" : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"}`}>{label}</button>
          ))}
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={readAll}>{t.markAllRead}</Button>
          <Link to="/notification-settings" className="inline-flex min-h-11 items-center gap-1.5 rounded-xl px-3 text-sm font-semibold text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"><Settings size={16} aria-hidden="true" />{t.settings}</Link>
        </div>
      </div>
      {loading && !data ? <Loading text={t.loading} /> : error && !data ? <ErrorBox message={t.loadError} onRetry={reload} /> : rows.length === 0 ? (
        <EmptyState message={filter === "unread" ? t.emptyUnread : t.empty} />
      ) : (
        <div className="space-y-5">
          {groups.map((g) => (
            <section key={g.label} aria-label={g.label}>
              <h2 className="mb-2 text-sm font-bold uppercase tracking-wide text-slate-500">{g.label}</h2>
              <ul className="space-y-2">
                {g.items.map((n) => (
                  <li key={n.id} className={`flex items-start gap-1 rounded-2xl border p-1 ${n.status === "read" ? "border-slate-200 bg-white" : "border-brand-200 bg-brand-50/60"}`}>
                    <button type="button" onClick={() => open(n)} className="min-h-11 flex-1 rounded-xl px-3 py-2 text-left">
                      <span className="flex flex-wrap items-center gap-2 font-bold text-slate-900">
                        {n.status !== "read" && <span aria-label={t.unread} className="h-2.5 w-2.5 shrink-0 rounded-full bg-brand-600" />}
                        {n.priority === "URGENT" && <span className="rounded bg-red-100 px-1.5 text-xs font-bold text-red-700">!</span>}
                        <span className="break-words">{n.title}</span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">{t.categories[n.category] || n.category}</span>
                      </span>
                      <span className="mt-1 block break-words text-slate-700">{n.body}</span>
                      <span className="mt-1 block text-xs text-slate-500">{timeAgo(n.created_at)}</span>
                    </button>
                    <div className="flex shrink-0 flex-col sm:flex-row">
                      {n.status !== "read" && <button type="button" onClick={async () => { await markNotificationRead(n.id).catch(() => {}); reload(); refresh(); }} className="min-h-11 rounded-xl px-3 text-sm font-semibold text-brand-700 hover:bg-brand-50">{t.markRead}</button>}
                      <button type="button" onClick={() => dismiss(n)} aria-label={`${t.dismiss}: ${n.title}`} className="grid h-11 w-11 place-items-center rounded-xl text-slate-500 hover:bg-slate-100"><X size={18} aria-hidden="true" /></button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ))}
          <ShowMore shown={rows.length} total={total} hasMore={hasMore} loading={loadingMore} onMore={loadMore} noun={t.notifications.toLowerCase()} />
        </div>
      )}
    </div>
  );
}
