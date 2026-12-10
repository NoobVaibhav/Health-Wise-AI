// "Reminders on this phone": the switch for the medicine reminders that the Android app shows by itself. Only shown inside the Android app, and only to patients.
import { useEffect, useState } from "react";
import { disableReminders, enableReminders, isNativeApp, permissionState, remindersEnabled, showTestReminder } from "../utils/nativeNotifications";

const WORDS = {
  en: { title: "Reminders on this phone", why: "The phone itself reminds you at your medicine times, even when the app is closed or there is no internet. The reminder only says “Time for your medicine”: it never shows a medicine name. It follows the times you confirmed on the Medicines page.",
    on: "Reminders on this phone are on.", blocked: "Notifications are blocked for this app. Open your phone's Settings, then Apps, HealthWise AI, Notifications, allow them, then come back.", off: "Turn on reminders on this phone" },
  hi: { title: "इस फ़ोन पर रिमाइंडर", why: "फ़ोन खुद आपकी दवा के समय पर याद दिलाता है, ऐप बंद हो या इंटरनेट न हो तब भी। रिमाइंडर में सिर्फ़ “आपकी दवा का समय हो गया है” लिखा होता है, दवा का नाम कभी नहीं। यह उन समयों पर चलता है जो आपने दवाइयाँ पेज पर पक्के किए हैं।",
    on: "इस फ़ोन पर रिमाइंडर चालू हैं।", blocked: "इस ऐप के लिए सूचनाएं बंद हैं। फ़ोन की सेटिंग में जाइए, फिर ऐप्स, HealthWise AI, सूचनाएं, उन्हें चालू कीजिए और वापस आइए।", off: "इस फ़ोन पर रिमाइंडर चालू करें" },
  mr: { title: "या फोनवर रिमाइंडर", why: "फोन स्वतः तुमच्या औषधाच्या वेळी आठवण करून देतो, अ‍ॅप बंद असले किंवा इंटरनेट नसले तरी. रिमाइंडरमध्ये फक्त “तुमच्या औषधाची वेळ झाली आहे” असे असते, औषधाचे नाव कधीच नाही. तुम्ही औषधे पानावर निश्चित केलेल्या वेळांप्रमाणे ते चालते.",
    on: "या फोनवर रिमाइंडर चालू आहेत.", blocked: "या अ‍ॅपसाठी सूचना बंद आहेत. फोनच्या सेटिंगमध्ये जा, मग अ‍ॅप्स, HealthWise AI, सूचना, त्या चालू करा आणि परत या.", off: "या फोनवर रिमाइंडर चालू करा" },
};

const TEST = {
  en: { button: "Show a test reminder in 5 seconds", sent: "A test reminder will appear in about 5 seconds. Leave the app or lock the screen to see it in the notification bar.", failed: "The reminder could not be shown. Open your phone's Settings, then Apps, HealthWise AI, and allow notifications and unrestricted battery use." },
  hi: { button: "5 सेकंड में परीक्षण रिमाइंडर दिखाएं", sent: "लगभग 5 सेकंड में एक परीक्षण रिमाइंडर आएगा। नोटिफिकेशन बार में देखने के लिए ऐप से बाहर जाएं या स्क्रीन लॉक करें।", failed: "रिमाइंडर नहीं दिखाया जा सका। फ़ोन की सेटिंग में Apps, HealthWise AI खोलकर सूचनाएं और बैटरी का बिना रोक उपयोग अनुमति दें।" },
  mr: { button: "5 सेकंदात चाचणी रिमाइंडर दाखवा", sent: "सुमारे 5 सेकंदात एक चाचणी रिमाइंडर येईल. नोटिफिकेशन बारमध्ये पाहण्यासाठी अ‍ॅपमधून बाहेर जा किंवा स्क्रीन लॉक करा.", failed: "रिमाइंडर दाखवता आले नाही. फोनच्या सेटिंग्जमध्ये Apps, HealthWise AI उघडून सूचना आणि बॅटरीचा अमर्याद वापर परवानगी द्या." },
};

export default function NativeReminderToggle({ language = "en" }) {
  const w = WORDS[language] || WORDS.en;
  const [on, setOn] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [test, setTest] = useState("");

  useEffect(() => {
    if (!isNativeApp()) return;
    permissionState().then((p) => { setOn(remindersEnabled() && p === "granted"); setBlocked(p === "denied"); });
  }, []);
  if (!isNativeApp()) return null;

  const change = async (checked) => {
    if (!checked) { await disableReminders(); setOn(false); return; }
    const state = await enableReminders(language);
    setOn(state === "granted");
    setBlocked(state === "denied");
  };

  const runTest = async () => {
    const state = await showTestReminder(language);
    setBlocked(state === "denied");
    setTest(state === "scheduled" ? "sent" : state === "denied" ? "" : "failed");
  };
  const T = TEST[language] || TEST.en;

  return (
    <section aria-label={w.title} className="rounded-2xl border border-slate-200 p-4">
      <div className="flex min-h-11 items-start justify-between gap-3">
        <label htmlFor="native-reminders" className="text-sm font-semibold text-slate-800">{w.title}</label>
        <input id="native-reminders" type="checkbox" role="switch" checked={on} onChange={(e) => change(e.target.checked)} className="mt-0.5 h-6 w-11 shrink-0 cursor-pointer accent-brand-600" />
      </div>
      <p className="text-sm text-slate-600">{w.why}</p>
      {on && <p className="mt-2 text-sm font-semibold text-green-800">{w.on}</p>}
      <button type="button" onClick={runTest} className="mt-3 min-h-11 rounded-xl border border-brand-600 px-4 text-sm font-bold text-brand-700 hover:bg-brand-50">{T.button}</button>
      {test === "sent" && <p role="status" className="mt-2 text-sm font-semibold text-green-800">{T.sent}</p>}
      {test === "failed" && <p role="alert" className="mt-2 text-sm font-semibold text-red-700">{T.failed}</p>}
      {blocked && <p role="note" className="mt-2 rounded-xl bg-amber-50 p-3 text-sm font-medium text-amber-900">{w.blocked}</p>}
    </section>
  );
}
