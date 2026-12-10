// The signed-in user's notifications: the unread count for the bell, the latest few, and the actions on them.
// New messages are found by asking the server every 45 seconds (and again when the tab comes back); a new unread message shows a toast and is announced to screen readers.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "./AuthContext";
import { useToast } from "../components/Toast";
import NativeReminders from "../components/NativeReminders";
import { dismissNotification, getNotificationPreferences, listNotifications, markAllNotificationsRead, markNotificationRead } from "../services/notificationApi";

export const POLL_MS = 45000;
const Ctx = createContext({ unread: 0, latest: [], language: "en", announcement: "", refresh: async () => {}, markRead: async () => {}, markAllRead: async () => {}, dismiss: async () => {} });
export const useNotifications = () => useContext(Ctx);

export function NotificationsProvider({ children }) {
  const { user } = useAuth();
  const toast = useToast();
  const [state, setState] = useState({ unread: 0, latest: [] });
  const [language, setLanguage] = useState("en");
  const [announcement, setAnnouncement] = useState("");
  const seen = useRef(null);                       // the ids already known, so only a really new message makes a toast

  const refresh = useCallback(async () => {
    if (!user) return;
    try {
      const { rows, unread } = await listNotifications({ limit: 10 });
      if (seen.current) {
        const fresh = rows.filter((n) => !seen.current.has(n.id) && n.status !== "read");
        if (fresh.length) {
          toast(fresh.length === 1 ? fresh[0].title : `${fresh[0].title} (+${fresh.length - 1})`);
          setAnnouncement(fresh.map((n) => `${n.title}. ${n.body}`).join(" "));
        }
      }
      seen.current = new Set(rows.map((n) => n.id));
      setState({ unread, latest: rows });
    } catch {
      /* offline or signed out: keep what is shown, try again at the next poll */
    }
  }, [user, toast]);

  useEffect(() => {
    if (!user) return undefined;
    seen.current = null;
    getNotificationPreferences().then((p) => setLanguage(p.language || "en")).catch(() => {});
    refresh();
    const timer = setInterval(() => { if (!document.hidden) refresh(); }, POLL_MS);
    const onVisible = () => { if (!document.hidden) refresh(); };
    document.addEventListener("visibilitychange", onVisible);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", onVisible); };
  }, [user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const markRead = useCallback(async (id) => {
    setState((s) => ({ unread: Math.max(0, s.unread - (s.latest.find((n) => n.id === id && n.status !== "read") ? 1 : 0)), latest: s.latest.map((n) => (n.id === id ? { ...n, status: "read" } : n)) }));
    try { await markNotificationRead(id); } catch { refresh(); }
  }, [refresh]);
  const markAllRead = useCallback(async () => {
    setState((s) => ({ unread: 0, latest: s.latest.map((n) => ({ ...n, status: "read" })) }));
    try { await markAllNotificationsRead(); } catch { refresh(); }
  }, [refresh]);
  const dismiss = useCallback(async (id) => {
    setState((s) => ({ unread: Math.max(0, s.unread - (s.latest.find((n) => n.id === id && n.status !== "read") ? 1 : 0)), latest: s.latest.filter((n) => n.id !== id) }));
    try { await dismissNotification(id); } catch { refresh(); }
  }, [refresh]);

  const value = useMemo(() => ({ ...state, language, setLanguage, announcement, refresh, markRead, markAllRead, dismiss }), [state, language, announcement, refresh, markRead, markAllRead, dismiss]);
  return (
    <Ctx.Provider value={value}>
      {children}
      <NativeReminders language={language} />
      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">{announcement}</div>
    </Ctx.Provider>
  );
}
