// The patient's medicine schedule: today's doses with Taken / Snooze / Skip, the reminders waiting to be confirmed, and a simple weekly adherence view.
import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Clock, Pill, SkipForward } from "lucide-react";
import { useNotifications } from "../../context/NotificationsContext";
import { getErrorMessage } from "../../services/api";
import { answerDose, confirmMedicineSchedule, getAdherence, getMedicineSchedules, getTodaysDoses } from "../../services/notificationApi";
import { strings } from "../../utils/notificationStrings";
import { isClockTime, isWholeBetween } from "../../utils/validators";
import { Section } from "../../components/HealthCard";
import { Button, Input } from "../../components/ui";
import { EmptyState, ErrorBox, Loading, PageTitle } from "../../components/Feedback";
import { useToast } from "../../components/Toast";

const timeOf = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function SetupCard({ schedule, t, onDone }) {
  const [times, setTimes] = useState(schedule.times.length ? schedule.times : [""]);
  const [days, setDays] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const needsDays = !schedule.end_date;

  const confirm = async () => {
    const clean = times.map((x) => x.trim()).filter(Boolean);
    if (!clean.length || !clean.every(isClockTime)) return setProblem(t.invalidTime);
    if (new Set(clean).size !== clean.length) return setProblem(t.invalidTime);
    if (needsDays && !isWholeBetween(days, 1, 365)) return setProblem(t.invalidDays.replace("14", "365"));
    setBusy(true); setProblem("");
    try { await confirmMedicineSchedule(schedule.id, { times: clean, ...(needsDays ? { days: Number(days) } : {}) }); toast(t.saved); onDone(); }
    catch (e) { setProblem(getErrorMessage(e)); } finally { setBusy(false); }
  };

  return (
    <li className="rounded-2xl border border-slate-200 p-4">
      <p className="flex items-center gap-2 font-bold text-slate-900"><Pill size={18} aria-hidden="true" />{schedule.medicine} <span className="font-normal text-slate-600">{schedule.dosage}</span></p>
      <p className="text-sm text-slate-600">{schedule.frequency} · {schedule.duration}</p>
      {schedule.needs_manual && <p role="note" className="mt-2 rounded-xl bg-amber-50 p-3 text-sm font-medium text-amber-900">{t.manual}</p>}
      <fieldset className="mt-3">
        <legend className="text-sm font-semibold text-slate-700">{t.times}</legend>
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          {times.map((value, i) => (
            <Input key={i} type="time" aria-label={`${t.times} ${i + 1}`} className="w-36" value={value} onChange={(e) => setTimes(times.map((x, j) => (j === i ? e.target.value : x)))} />
          ))}
          {times.length < 6 && <button type="button" onClick={() => setTimes([...times, ""])} className="min-h-11 rounded-xl px-3 text-sm font-semibold text-brand-700 hover:bg-brand-50">+ {t.addTime}</button>}
        </div>
      </fieldset>
      {needsDays && <div className="mt-3 max-w-[10rem]"><label className="block text-sm font-semibold text-slate-700">{t.days}<Input inputMode="numeric" className="mt-1.5" value={days} onChange={(e) => setDays(e.target.value)} /></label></div>}
      {problem && <p role="alert" className="mt-2 text-sm font-semibold text-red-700">{problem}</p>}
      <div className="mt-3"><Button onClick={confirm} disabled={busy}>{t.confirm}</Button></div>
    </li>
  );
}

export default function MedicineSchedule() {
  const { language, refresh } = useNotifications();
  const t = strings(language);
  const toast = useToast();
  const [state, setState] = useState({ loading: true, error: "", doses: [], waiting: [], adherence: null });

  const load = useCallback(async () => {
    try {
      const [doses, schedules, adherence] = await Promise.all([getTodaysDoses(), getMedicineSchedules(), getAdherence()]);
      setState({ loading: false, error: "", doses, waiting: schedules.filter((s) => s.status !== "ACTIVE"), adherence });
    } catch (e) { setState((s) => ({ ...s, loading: false, error: getErrorMessage(e) })); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const act = async (dose, action) => {
    try { await answerDose(dose.id, action); await load(); refresh(); if (action === "snooze") toast(t.snooze); }
    catch (e) { toast(getErrorMessage(e), "error"); load(); }
  };

  const { loading, error, doses, waiting, adherence } = state;
  if (loading) return <Loading text={t.loading} />;
  if (error) return <ErrorBox message={error} onRetry={load} />;
  const label = { DUE: t.statusDUE, TAKEN: t.statusTAKEN, SKIPPED: t.statusSKIPPED, MISSED: t.statusMISSED };
  const tone = { DUE: "bg-brand-100 text-brand-800", TAKEN: "bg-green-100 text-green-800", SKIPPED: "bg-slate-100 text-slate-700", MISSED: "bg-red-100 text-red-800" };

  return (
    <div className="space-y-5">
      <PageTitle title={t.medicines} icon={Pill} />
      <p role="note" className="rounded-2xl bg-slate-50 p-3 text-sm text-slate-700">{t.medicineNote}</p>

      {waiting.length > 0 && (
        <Section title={t.setup}>
          <p className="mb-3 text-sm text-slate-600">{t.setupHint}</p>
          <ul className="space-y-3">{waiting.map((s) => <SetupCard key={s.id} schedule={s} t={t} onDone={load} />)}</ul>
        </Section>
      )}

      <Section title={t.medToday}>
        {doses.length === 0 ? <EmptyState message={t.medNone} icon={Clock} /> : (
          <ul className="space-y-3">
            {doses.map((d) => (
              <li key={d.id} className="rounded-2xl border border-slate-200 p-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-lg font-bold text-slate-900">{timeOf(d.remind_at)} · {d.medicine}</p>
                    <p className="text-sm text-slate-600">{[d.dosage, d.instructions].filter(Boolean).join(" · ")}</p>
                  </div>
                  <span className={`rounded-full px-3 py-1 text-xs font-bold ${tone[d.status] || tone.DUE}`}>{label[d.status] || d.status}</span>
                </div>
                {d.status === "DUE" && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Button onClick={() => act(d, "taken")}><CheckCircle2 size={16} className="mr-1.5 inline" aria-hidden="true" />{t.taken}</Button>
                    {d.can_snooze && <Button variant="secondary" onClick={() => act(d, "snooze")}><Clock size={16} className="mr-1.5 inline" aria-hidden="true" />{t.snooze}</Button>}
                    <Button variant="secondary" onClick={() => act(d, "skip")}><SkipForward size={16} className="mr-1.5 inline" aria-hidden="true" />{t.skip}</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title={`${t.week}: ${t.adherence}`}>
        {!adherence || adherence.percent_taken == null ? <p className="text-sm text-slate-600">{t.noAdherence}</p> : (
          <div>
            <p className="text-3xl font-extrabold text-slate-900" aria-label={`${adherence.percent_taken}%`}>{adherence.percent_taken}%</p>
            <p className="text-sm text-slate-600">{adherence.taken} {t.taken_} · {adherence.skipped} {t.skipped_} · {adherence.missed} {t.missed_}</p>
            <ul className="mt-3 space-y-1.5" aria-label={t.adherence}>
              {adherence.per_day.map((d) => {
                const sum = d.taken + d.skipped + d.missed || 1;
                return (
                  <li key={d.date} className="flex items-center gap-2 text-xs text-slate-600">
                    <span className="w-20 shrink-0">{new Date(`${d.date}T00:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })}</span>
                    <span className="flex h-3 flex-1 overflow-hidden rounded-full bg-slate-100" aria-hidden="true">
                      <span className="bg-green-500" style={{ width: `${(100 * d.taken) / sum}%` }} /><span className="bg-slate-400" style={{ width: `${(100 * d.skipped) / sum}%` }} /><span className="bg-red-500" style={{ width: `${(100 * d.missed) / sum}%` }} />
                    </span>
                    <span className="w-16 shrink-0 text-right">{d.taken}/{d.taken + d.skipped + d.missed}</span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </Section>
    </div>
  );
}
