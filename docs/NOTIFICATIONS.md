# Notifications and medicine reminders

The notification centre (the bell), medicine reminders, appointment reminders and result alerts. It works in the web app and the installed PWA now, and is ready for the Capacitor
Android and iOS apps later. It **reads** existing data and events; it never changes business rules or permissions, and it never shows a user more than they may already see.

## Architecture

```
 an event (booking, prescription, report ...)          the delivery loop (a task inside the server, off by default)
        │  after the action was saved                          │ every 30 s
        ▼                                                      ▼
 notification_hooks.py ──► notify() ──► notifications ──► process_due() ──► adapters ──► push / e-mail / SMS / WhatsApp
   (never raises, never                 + one row per      claims a row,      (log-only until a provider is set up)
    slows the request)                   outside channel    sends, retries
```

| Piece | File | What it does |
|---|---|---|
| Tables | `database/notification_models.py` | `notifications`, `notification_deliveries`, `notification_preferences`, `device_tokens`, `medicine_schedules`, `dose_events` (also in `schema.sql`; created on start-up) |
| `notify()` | `services/notification_service.py` | The one way to create a notification: preferences, language, quiet hours, deduplication, never in the past |
| Events | `services/notification_hooks.py` | One small function per event, called after the main action is saved |
| Delivery loop | `services/notification_scheduler.py` | Claims due rows, sends, retries with backoff, daily jobs, clean-up |
| Channels | `services/notification_channels.py` | Adapters: push (web, later FCM/APNs), e-mail, SMS, WhatsApp |
| Medicine | `services/medicine_schedule_service.py` | Reads frequency and duration, makes dose times, Taken / Snooze / Skip, adherence |
| Wording | `services/notification_text.py` | Every message in English, Hindi and Marathi, in-app text and the generic outside text |
| API | `routers/notifications.py` | `/api/notifications/...` (every role, own data only) and `/api/medicine/...` (patient only) |
| App | `NotificationBell`, `NotificationCentre`, `NotificationSettings`, `MedicineSchedule`, `public/sw.js` | Bell, list, settings, schedule, push service worker |

**Times.** Stored in UTC; the hospital's day (IST, `Asia/Kolkata`) decides quiet hours and "tomorrow at 10:30". A reminder is never scheduled in the past: a time more than 5 minutes
behind is dropped, never sent late. The clock is `app.utils.clock`, which tests freeze.

**Safe to run twice, or on several workers.** Every message has a unique `dedupe_key`, so the same reminder is never created twice. A row is *claimed* with one conditional
`UPDATE ... WHERE claimed_until IS NULL OR claimed_until < now` (only one worker gets `rowcount = 1`); a claim expires by itself after 5 minutes if a worker dies.
Failures retry after 2, 4, 8 minutes (and so on, to at most 6 hours) and stop after `NOTIFICATIONS_MAX_ATTEMPTS` (4). A failing channel never affects the in-app copy or the action that caused it.

**Quiet hours** (default 22:00–07:00 IST) hold the *outside* delivery (push, e-mail, SMS) of non-urgent messages until the morning; the message is in the app at once.
Urgent messages and the medicine dose reminder (its time was chosen by the patient) are never held. A daily cap (default 6) limits non-essential outside messages.

## Notification types and triggers

| For | Type | Trigger | Outside channels (opt-in) |
|---|---|---|---|
| Patient | Medicine reminder (Taken / Snooze 10 min / Skip) | A dose time of a confirmed schedule; stops at the end of the course or when the prescription is cancelled | push |
| Patient | Refill, course ending | N days before the end of a schedule (default 3), and the day before | – |
| Patient | Appointment booked, confirmed, moved, cancelled | The appointment actions (not for the person who did it) | push, e-mail |
| Patient | Appointment reminder | 24 h and 2 h before (configurable); replaced when moved, removed when cancelled | push, e-mail, SMS |
| Patient | Report received; reviewed; ready | Upload; the doctor's review (the same rule as the report screen) | push, e-mail (ready) |
| Patient | Test result ready | The ordering doctor has *seen* the approved result (the existing release rule) | push |
| Patient | New / changed prescription, ready or partly given | Prescription and pharmacy events | push |
| Patient | Bill, payment | Invoice made final; payment received | in-app only |
| Patient | Health note | Daily job, from the patient's own data or the reviewed tips list; **off** until `HEALTH_NUDGES_ENABLED` | in-app only |
| Doctor | Referral; patient report ready; critical result (urgent); junior's prescription awaiting countersign; today's schedule | Events; 07:30 job | push |
| Reception | Appointment booked or cancelled by a patient | Appointment events | – |
| Pharmacy | New prescription to dispense; stock and expiry summary | Prescription event; 07:30 job (once a day) | – |
| Lab | New test order; result awaiting approval | Lab events | – |
| Admin | Five failed logins for one account in 15 minutes | Login (once an hour; cannot be switched off) | – |

A critical lab result is never push-only: it is also shown on the lab screens as before; the notification is an extra.

## Privacy rules (enforced in code and tested)

* **Outside text is generic.** Push, e-mail, SMS and WhatsApp say things like "Time for your medicine", "Appointment tomorrow 11:00 AM" or "You have a new update in HealthWise AI". They never carry a medicine, a doctor's or patient's name, a value or a diagnosis. Details are in the app after login. The user may turn on more detail for the lock screen (off by default, with a warning).
* **Consent.** Every outside channel is off until the user opts in; each category can be switched off except `security` and `system`; a message already queued is skipped if the user withdrew consent; e-mails carry a one-tap, signed unsubscribe link. Consent changes go to the audit log (what changed, never message text; device tokens are never logged).
* **Own data only.** A user reads, changes, dismisses and registers only their own notifications, preferences and devices (another user's id is a 404). Medicine endpoints are for the patient only. Staff messages are created only for data inside the staff member's existing scope.
* **Inputs** are validated with strict types (a clear 422, never a 500): times, languages, categories, channels, lead times, token formats. Test-send, device and unsubscribe calls are rate-limited. A deep link can only be a path inside the app.
* No message goes to a deactivated user. **Retention:** read, dismissed and delivered notifications and finished dose records are deleted after `NOTIFICATIONS_RETENTION_DAYS` (90; to be confirmed).

## Channels and how to switch each on

Everything is **log-only** by default (`NOTIFICATIONS_LOG_ONLY=true`): nothing real leaves the machine in development or tests.

| Channel | Status | To switch on |
|---|---|---|
| In-app centre | Built | Always on. Polling every 45 s (and when the tab returns); toast and `aria-live` for new items |
| Web push (PWA) | Built, needs keys | `pip install pywebpush`; make VAPID keys (`vapid --gen`); set `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`; set `NOTIFICATIONS_LOG_ONLY=false` and `NOTIFICATIONS_WORKER=true`. The service worker `public/sw.js` is registered only when a user turns push on. **iOS: push works only for the PWA added to the Home Screen (iOS 16.4+); the settings page says so.** |
| E-mail | Built, needs SMTP | Fill `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`; set `PUBLIC_BASE_URL` (the unsubscribe link) and `NOTIFICATIONS_LOG_ONLY=false` |
| SMS | Adapter only | Write an adapter (`notification_channels.Adapter.send`) for the provider, register it with `set_adapter("sms", ...)`. **India (DLT):** register the sender ID and every message template with the operator; send only approved templates; the generic texts in `notification_text._OUTSIDE` are the starting point |
| WhatsApp | Adapter only | The same, through a WhatsApp Business provider; only pre-approved template messages may start a conversation. No type uses WhatsApp until the template list is approved |
| Native push | Not built | See below |

Do not describe SMS or WhatsApp as working until a real provider is configured and tested.

## Native push later (Capacitor)

The `device_tokens` table already stores `platform` (`android`/`ios`) and the token; `POST /api/notifications/devices` accepts them. Remaining steps:
1. `npm i @capacitor/push-notifications`; for Android add `google-services.json` (Firebase project) and for iOS enable the Push capability and an APNs key in Firebase.
2. In the app, on login: request permission, `PushNotifications.register()`, send the token to `POST /api/notifications/devices` (`platform: "android"|"ios"`); on logout `DELETE /api/notifications/devices/{id}`.
3. On the server add a `FcmAdapter` (HTTP v1 API with a service account) and register it for the `push` channel for non-web tokens (`WebPushAdapter` skips them today).
4. Handle `pushNotificationActionPerformed` and open the path in the payload (`url`); keep the generic text.
5. Test on real devices (see the checklist in the final report of the build).

## Phone reminders (Android app, built)

The Android app can remind a patient at their medicine times **by itself**, with no server push, no Firebase and no internet at the time of the reminder (`@capacitor/local-notifications`).
* **Where:** `src/utils/nativeNotifications.js` (what to schedule, as pure functions; the plugin calls), `src/components/NativeReminders.jsx` (keeps the phone in line with the schedule), `src/components/NativeReminderToggle.jsx` (the switch "Reminders on this phone" in the notification settings, patients in the Android app only).
* **How:** the app asks the server for today's doses (`/medicine/today`), the schedules and the preferences, then replaces everything scheduled on the phone. Today comes from the doses (taken, skipped and snoozed ones are respected); the next two days are worked out from the confirmed (`ACTIVE`) schedules on the hospital's clock (UTC+5:30), within the course dates. It refreshes when the app opens, when it returns to the front and every 5 minutes while open. A tap opens `/patient/medicines`.
* **Privacy:** always the generic text ("Time for your medicine"); never a medicine name or dose; the channel is private on the lock screen. Nothing is sent to any server.
* **Off by default:** the permission (`POST_NOTIFICATIONS`, Android 13+) is asked only when the patient switches it on. The "Medicines" category switched off in the settings removes the reminders. The reminders survive a restart (the plugin restores them).
* **Limits:** a day on which the app is never opened has no reminders beyond those already scheduled (about 3 days ahead). Android may deliver a reminder a minute or two late (inexact, while-idle alarms; the plugin declares the exact-alarm permission but it is not requested). A dose taken in another place is noticed at the next refresh, so a reminder already scheduled can still ring once. Reminders for appointments, results and bills are NOT local: those still need the server push (Firebase) described above. The Hindi and Marathi wording needs a native speaker's review.
* **Real-device check:** switch it on, confirm a schedule with a time two minutes ahead, close the app, lock the phone and wait; repeat after restarting the phone and with battery saver on; check the lock screen shows only the generic text.

## Configuration

`NOTIFICATIONS_WORKER` (run the loop in this server), `NOTIFICATIONS_POLL_SECONDS` (30), `NOTIFICATIONS_MAX_ATTEMPTS` (4), `NOTIFICATIONS_RETENTION_DAYS` (90), `NOTIFICATIONS_DAILY_CAP` (6),
`NOTIFICATIONS_LOG_ONLY` (true), `PUBLIC_BASE_URL`, `HEALTH_NUDGES_ENABLED` (false), `VAPID_*`. Per user (settings page): categories, channels, quiet hours, language, appointment lead times,
refill days, usual medicine times (08:00 / 14:00 / 20:00 / 22:00), lock-screen detail, daily cap.

## Medicine reminders

A prescription creates one schedule per medicine. The frequency is read with certainty (`1-0-1`, `1-0-0-1`, "twice daily", "BD", "TDS", "at bedtime", "once daily at night") or not at all:
`SOS`, "as needed", "alternate days", "every 8 hours", "morning and night" and anything ambiguous make the schedule **NEEDS_MANUAL** and the patient sets the times (and the number of days)
themselves. A schedule starts **PROPOSED**; reminders begin only when the patient confirms the times. Doses are created 3 days ahead, never in the past; the course ends by itself;
cancelling the prescription stops the reminders and cancels the doses still ahead. A dose still open 3 hours after its time is recorded as **missed**. The weekly view counts taken, skipped and missed. The reminders only help memory; they never change a prescription.

## Known limits

* The Hindi and Marathi wording and the health tips (`app/data/health_tips.json`) are not clinician- or native-speaker-reviewed.
* Delivery runs in the server process (no separate worker service); with several server processes enable the loop in one of them or rely on the row claim.
* Doctors on leave, holidays and ward tasks are not used (no such data); a nurse/ward notification is not built because no task module exists.
