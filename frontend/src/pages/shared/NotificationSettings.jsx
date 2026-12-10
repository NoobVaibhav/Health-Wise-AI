// Notification settings: channels (opt-in), categories, quiet hours, language, reminder times, the lock-screen warning, the user's devices and a test button.
import { useEffect, useMemo, useState } from "react";
import { BellRing, Smartphone, Trash2 } from "lucide-react";
import { useNotifications } from "../../context/NotificationsContext";
import { useAuth } from "../../context/AuthContext";
import { getErrorMessage } from "../../services/api";
import { getNotificationPreferences, getPushConfig, listDevices, registerDevice, removeDevice, saveNotificationPreferences, sendTestNotification } from "../../services/notificationApi";
import { LANGUAGES, strings } from "../../utils/notificationStrings";
import { pushState, subscribeToPush, unsubscribeFromPush } from "../../utils/pushSupport";
import { isClockTime, isWholeBetween, parseHourList } from "../../utils/validators";
import { Section } from "../../components/HealthCard";
import NativeReminderToggle from "../../components/NativeReminderToggle";
import { Button, Field, Input, Select } from "../../components/ui";
import { ErrorBox, Loading, PageTitle } from "../../components/Feedback";
import { useToast } from "../../components/Toast";

const CATEGORIES = ["medicine", "appointment", "reports", "billing", "health", "work", "security", "system"];
const SLOTS = ["morning", "afternoon", "evening", "bedtime"];

function Toggle({ id, label, checked, onChange, disabled, hint }) {
  return (
    <div className="flex min-h-11 items-start justify-between gap-3 py-1.5">
      <label htmlFor={id} className="text-sm font-semibold text-slate-800">{label}{hint && <span className="mt-0.5 block text-xs font-normal text-slate-600">{hint}</span>}</label>
      <input id={id} type="checkbox" role="switch" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 h-6 w-11 shrink-0 cursor-pointer accent-brand-600 disabled:opacity-60" />
    </div>
  );
}

export default function NotificationSettings() {
  const { user } = useAuth();
  const { setLanguage, refresh } = useNotifications();
  const toast = useToast();
  const [prefs, setPrefs] = useState(null);
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [serverError, setServerError] = useState("");
  const [saving, setSaving] = useState(false);
  const [devices, setDevices] = useState([]);
  const [config, setConfig] = useState({ public_key: null, enabled: false, log_only: true });
  const [push, setPush] = useState(pushState());
  const [pushNote, setPushNote] = useState("");

  const load = async () => {
    setError("");
    try {
      const [p, d, c] = await Promise.all([getNotificationPreferences(), listDevices(), getPushConfig()]);
      setPrefs(p); setDevices(d); setConfig(c);
      setForm({ ...p, appointmentHours: p.lead_times.appointment_hours.join(", "), refillDays: String(p.lead_times.refill_days), dailyCap: String(p.daily_cap) });
    } catch (e) { setError(getErrorMessage(e)); }
  };
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const t = strings(form?.language || prefs?.language || "en");
  const problems = useMemo(() => {
    if (!form) return {};
    const p = {};
    if (!isClockTime(form.quiet_start)) p.quiet_start = t.invalidTime;
    if (!isClockTime(form.quiet_end)) p.quiet_end = t.invalidTime;
    SLOTS.forEach((s) => { if (!isClockTime(form.medicine_times[s])) p[`m_${s}`] = t.invalidTime; });
    if (!parseHourList(form.appointmentHours)) p.appointmentHours = t.invalidHours;
    if (!isWholeBetween(form.refillDays, 1, 14)) p.refillDays = t.invalidDays;
    if (!isWholeBetween(form.dailyCap, 1, 20)) p.dailyCap = t.invalidCap;
    return p;
  }, [form, t]);

  if (error && !form) return <ErrorBox message={error} onRetry={load} />;
  if (!form) return <Loading />;

  const set = (patch) => setForm((f) => ({ ...f, ...patch }));
  const setChannel = (key, on) => set({ channels: { ...form.channels, [key]: on } });

  const turnOnPush = async (on) => {
    setPushNote("");
    if (!on) {
      setChannel("push", false);
      await unsubscribeFromPush().catch(() => {});
      return;
    }
    if (push === "granted" || push === "default") {
      try {
        const token = await subscribeToPush(config.public_key);
        const device = await registerDevice({ platform: "web", token, label: navigator.userAgent.slice(0, 50) });
        setDevices((d) => [...d.filter((x) => x.id !== device.id), device]);
        setChannel("push", true);
        setPush(pushState());
      } catch (e) {
        setPush(pushState());
        setPushNote(e.message === "no-key" ? t.pushNoKey : e.message === "blocked" ? t.pushBlocked : getErrorMessage(e));
      }
    }
  };

  const save = async () => {
    if (Object.keys(problems).length) return;
    setSaving(true); setServerError("");
    try {
      const saved = await saveNotificationPreferences({
        categories: form.categories, channels: form.channels, quiet_start: form.quiet_start, quiet_end: form.quiet_end, language: form.language,
        lead_times: { appointment_hours: parseHourList(form.appointmentHours), refill_days: Number(form.refillDays) }, medicine_times: form.medicine_times,
        show_details_on_lock_screen: form.show_details_on_lock_screen, daily_cap: Number(form.dailyCap),
      });
      setPrefs(saved); setLanguage(saved.language); refresh();
      toast(strings(saved.language).saved);
    } catch (e) { setServerError(getErrorMessage(e)); } finally { setSaving(false); }
  };

  const pushHelp = { unsupported: t.pushUnsupported, "ios-install": t.pushIosInstall, blocked: t.pushBlocked }[push];

  return (
    <div className="space-y-5">
      <PageTitle title={t.settings} icon={BellRing} />

      <Section title={t.languageTitle}>
        <Select aria-label={t.languageTitle} value={form.language} onChange={(e) => set({ language: e.target.value })}>
          {LANGUAGES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
        </Select>
      </Section>

      {user?.role === "PATIENT" && <NativeReminderToggle language={form.language} />}

      <Section title={t.channelsTitle}>
        <p className="mb-2 text-sm text-slate-600">{t.channelsHint}</p>
        <div className="divide-y divide-slate-100">
          <div>
            <Toggle id="ch-push" label={t.channel.push} checked={!!form.channels.push} disabled={push === "unsupported" || push === "ios-install" || push === "blocked"} onChange={turnOnPush} />
            <p className="pb-2 text-sm text-slate-600">{t.pushWhy}</p>
            {pushHelp && <p role="note" className="mb-2 rounded-xl bg-amber-50 p-3 text-sm font-medium text-amber-900">{pushHelp}</p>}
            {pushNote && <p role="alert" className="mb-2 rounded-xl bg-red-50 p-3 text-sm font-medium text-red-800">{pushNote}</p>}
            {form.channels.push && push === "granted" && <p className="mb-2 text-sm font-semibold text-green-800">{t.pushOn}</p>}
            {config.log_only && <p className="mb-2 text-sm text-slate-600">{t.pushLogOnly}</p>}
          </div>
          <Toggle id="ch-email" label={t.channel.email} checked={!!form.channels.email} onChange={(on) => setChannel("email", on)} />
          <Toggle id="ch-sms" label={t.channel.sms} checked={!!form.channels.sms} onChange={(on) => setChannel("sms", on)} hint={config.log_only ? t.notSentYet : undefined} />
          <Toggle id="ch-whatsapp" label={t.channel.whatsapp} checked={!!form.channels.whatsapp} onChange={(on) => setChannel("whatsapp", on)} hint={t.notSentYet} />
        </div>
      </Section>

      <Section title={t.categoriesTitle}>
        <div className="divide-y divide-slate-100">
          {CATEGORIES.filter((c) => c !== "work" || user.role !== "PATIENT").map((c) => {
            const locked = prefs.essential_categories.includes(c);
            return <Toggle key={c} id={`cat-${c}`} label={t.categories[c]} checked={locked || form.categories[c] !== false} disabled={locked} hint={locked ? t.essential : undefined}
              onChange={(on) => set({ categories: { ...form.categories, [c]: on } })} />;
          })}
        </div>
      </Section>

      <Section title={t.quietTitle}>
        <p className="mb-3 text-sm text-slate-600">{t.quietHint}</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t.from} error={problems.quiet_start}><Input type="time" value={form.quiet_start} aria-invalid={!!problems.quiet_start} onChange={(e) => set({ quiet_start: e.target.value })} /></Field>
          <Field label={t.to} error={problems.quiet_end}><Input type="time" value={form.quiet_end} aria-invalid={!!problems.quiet_end} onChange={(e) => set({ quiet_end: e.target.value })} /></Field>
        </div>
      </Section>

      <Section title={t.leadTitle}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t.appointmentHours} error={problems.appointmentHours}><Input inputMode="numeric" value={form.appointmentHours} aria-invalid={!!problems.appointmentHours} onChange={(e) => set({ appointmentHours: e.target.value })} /></Field>
          <Field label={t.refillDays} error={problems.refillDays}><Input inputMode="numeric" value={form.refillDays} aria-invalid={!!problems.refillDays} onChange={(e) => set({ refillDays: e.target.value })} /></Field>
        </div>
      </Section>

      {user.role === "PATIENT" && (
        <Section title={t.medTimesTitle}>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {SLOTS.map((s) => (
              <Field key={s} label={t.medTimes[s]} error={problems[`m_${s}`]}>
                <Input type="time" value={form.medicine_times[s]} aria-invalid={!!problems[`m_${s}`]} onChange={(e) => set({ medicine_times: { ...form.medicine_times, [s]: e.target.value } })} />
              </Field>
            ))}
          </div>
        </Section>
      )}

      <Section title={t.lockTitle}>
        <Toggle id="lock-details" label={t.lockTitle} checked={!!form.show_details_on_lock_screen} onChange={(on) => set({ show_details_on_lock_screen: on })} />
        <p role="note" className="mt-1 rounded-xl bg-amber-50 p-3 text-sm font-medium text-amber-900">{t.lockWarn}</p>
        <div className="mt-4 max-w-xs"><Field label={t.capTitle} error={problems.dailyCap}><Input inputMode="numeric" value={form.dailyCap} aria-invalid={!!problems.dailyCap} onChange={(e) => set({ dailyCap: e.target.value })} /></Field></div>
      </Section>

      <Section title={t.devices}>
        {devices.length === 0 ? <p className="text-sm text-slate-600">{t.noDevices}</p> : (
          <ul className="divide-y divide-slate-100">
            {devices.map((d) => (
              <li key={d.id} className="flex min-h-11 items-center justify-between gap-3 py-1.5">
                <span className="flex items-center gap-2 text-sm font-semibold text-slate-800"><Smartphone size={18} aria-hidden="true" />{d.label || d.platform} <span className="text-xs font-normal text-slate-500">({d.platform})</span></span>
                <button type="button" aria-label={`${t.remove}: ${d.label || d.platform}`} onClick={async () => { await removeDevice(d.id).catch(() => {}); setDevices((x) => x.filter((y) => y.id !== d.id)); }}
                  className="grid h-11 w-11 place-items-center rounded-xl text-red-700 hover:bg-red-50"><Trash2 size={18} aria-hidden="true" /></button>
              </li>
            ))}
          </ul>
        )}
        <div className="mt-3"><Button variant="secondary" onClick={async () => { try { await sendTestNotification(); toast(t.testSent); refresh(); } catch (e) { toast(getErrorMessage(e), "error"); } }}>{t.test}</Button></div>
      </Section>

      {serverError && <p role="alert" className="rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800">{serverError}</p>}
      <div className="sticky bottom-3 flex justify-end"><Button onClick={save} disabled={saving || Object.keys(problems).length > 0}>{saving ? t.loading : t.save}</Button></div>
    </div>
  );
}
