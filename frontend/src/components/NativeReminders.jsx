// Keeps the phone's own medicine reminders in line with the patient's schedule (Android app only; in a browser this renders nothing and does nothing).
// It asks the server what is due (today's doses and the confirmed schedules), tells the phone, and refreshes: when the app opens, when it comes back to the front, and every few minutes.
// A tap on a reminder opens the medicines page. All of it is off until the person switched "Reminders on this phone" on in the notification settings.
import { useEffect } from "react";
import { App as CapacitorApp } from "@capacitor/app";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { getMedicineSchedules, getNotificationPreferences, getTodaysDoses } from "../services/notificationApi";
import { isNativeApp, onReminderTap, syncReminders } from "../utils/nativeNotifications";

export const SYNC_MS = 5 * 60 * 1000;

export default function NativeReminders({ language = "en" }) {
  const { user } = useAuth();
  const navigate = useNavigate();
  const patient = user?.role === "PATIENT";

  useEffect(() => {
    if (!isNativeApp() || !patient) return undefined;
    let alive = true;
    const run = async () => {
      try {
        const [doses, schedules, prefs] = await Promise.all([getTodaysDoses(), getMedicineSchedules(), getNotificationPreferences()]);
        if (alive) await syncReminders({ doses, schedules, language: prefs.language || language, enabled: prefs.categories?.medicine !== false });
      } catch { /* offline or signed out: the reminders already on the phone stay, and it is tried again later */ }
    };
    run();
    const timer = setInterval(run, SYNC_MS);
    const onVisible = () => { if (!document.hidden) run(); };
    document.addEventListener("visibilitychange", onVisible);
    let resume = null;
    CapacitorApp.addListener("appStateChange", ({ isActive }) => { if (isActive) run(); }).then((h) => { if (alive) resume = h; else h.remove(); }).catch(() => {});
    const stopTap = onReminderTap((path) => navigate(path));
    return () => { alive = false; clearInterval(timer); document.removeEventListener("visibilitychange", onVisible); resume?.remove?.(); stopTap(); };
  }, [patient, language, navigate]);

  return null;
}
