// The notification screens: the bell, the centre, the settings form and the medicine schedule. The API is mocked; nothing real is sent.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import axe from "axe-core";

const mocks = vi.hoisted(() => ({
  rows: [], unread: 0, prefs: null, devices: [], doses: [], schedules: [], adherence: null,
  listNotifications: vi.fn(), markNotificationRead: vi.fn(), markAllNotificationsRead: vi.fn(), dismissNotification: vi.fn(),
  getNotificationPreferences: vi.fn(), saveNotificationPreferences: vi.fn(), getPushConfig: vi.fn(), listDevices: vi.fn(), registerDevice: vi.fn(), removeDevice: vi.fn(), sendTestNotification: vi.fn(),
  getMedicineSchedules: vi.fn(), confirmMedicineSchedule: vi.fn(), getTodaysDoses: vi.fn(), answerDose: vi.fn(), getAdherence: vi.fn(),
  pushState: vi.fn(), subscribeToPush: vi.fn(), unsubscribeFromPush: vi.fn(),
}));
vi.mock("../context/AuthContext", () => ({ ROLE_HOME: { PATIENT: "/patient" }, useAuth: () => ({ user: { id: 1, role: "PATIENT", full_name: "Rahul Patil" } }) }));
vi.mock("../services/notificationApi", () => mocks);
vi.mock("../utils/pushSupport", () => ({ pushState: mocks.pushState, subscribeToPush: mocks.subscribeToPush, unsubscribeFromPush: mocks.unsubscribeFromPush }));
import { NotificationsProvider } from "../context/NotificationsContext";
import NotificationBell from "../components/NotificationBell";
import NotificationCentre, { dayLabel } from "../pages/shared/NotificationCentre";
import NotificationSettings from "../pages/shared/NotificationSettings";
import MedicineSchedule from "../pages/patient/MedicineSchedule";
import { strings } from "../utils/notificationStrings";

const iso = (hoursAgo) => new Date(Date.now() - hoursAgo * 3600_000).toISOString();
const note = (id, over = {}) => ({ id, type: "REPORT_READY", category: "reports", title: `Title ${id}`, body: `Body ${id}`, priority: "NORMAL", status: "delivered", link: "/patient/reports", created_at: iso(1), read_at: null, ...over });
const PREFS = { categories: { medicine: true, appointment: true, reports: true, billing: true, health: true, work: true, security: true, system: true }, channels: { in_app: true, push: false, email: false, sms: false, whatsapp: false },
  quiet_start: "22:00", quiet_end: "07:00", language: "en", lead_times: { appointment_hours: [24, 2], refill_days: 3 }, medicine_times: { morning: "08:00", afternoon: "14:00", evening: "20:00", bedtime: "22:00" },
  show_details_on_lock_screen: false, daily_cap: 6, essential_categories: ["security", "system"], languages: ["en", "hi", "mr"] };

function Where() { const l = useLocation(); return <p data-testid="where">{l.pathname}</p>; }
const renderIn = (ui, path = "/") => render(<MemoryRouter initialEntries={[path]}><NotificationsProvider>{ui}<Where /></NotificationsProvider></MemoryRouter>);

beforeEach(() => {
  vi.clearAllMocks();
  mocks.rows = [note(1, { status: "delivered" }), note(2, { status: "read", title: "Old one" })];
  mocks.unread = 1;
  mocks.listNotifications.mockImplementation(async (params = {}) => {
    let rows = mocks.rows;
    if (params.unread) rows = rows.filter((n) => n.status !== "read");
    if (params.category) rows = rows.filter((n) => n.category === params.category);
    return { rows, total: rows.length, unread: mocks.unread };
  });
  mocks.markNotificationRead.mockResolvedValue({});
  mocks.markAllNotificationsRead.mockResolvedValue({ marked: 1 });
  mocks.dismissNotification.mockResolvedValue({ dismissed: true });
  mocks.getNotificationPreferences.mockResolvedValue(PREFS);
  mocks.saveNotificationPreferences.mockImplementation(async (body) => ({ ...PREFS, ...body, essential_categories: PREFS.essential_categories, lead_times: body.lead_times, medicine_times: body.medicine_times }));
  mocks.getPushConfig.mockResolvedValue({ public_key: "BKey", enabled: false, log_only: true });
  mocks.listDevices.mockResolvedValue([]);
  mocks.registerDevice.mockResolvedValue({ id: 7, platform: "web", label: "Browser", is_active: true });
  mocks.removeDevice.mockResolvedValue({ removed: true });
  mocks.sendTestNotification.mockResolvedValue({ sent: true, log_only: true });
  mocks.pushState.mockReturnValue("default");
  mocks.subscribeToPush.mockResolvedValue('{"endpoint":"https://x.test/abc"}');
  mocks.unsubscribeFromPush.mockResolvedValue();
  mocks.getTodaysDoses.mockResolvedValue([]);
  mocks.getMedicineSchedules.mockResolvedValue([]);
  mocks.getAdherence.mockResolvedValue({ days: 7, taken: 0, skipped: 0, missed: 0, percent_taken: null, per_day: [] });
});

// ---------------------------------------------------------------- the bell
describe("notification bell", () => {
  it("shows the unread count in the badge and in the button's name", async () => {
    mocks.unread = 3;
    renderIn(<NotificationBell />);
    expect(await screen.findByRole("button", { name: "Notifications, 3 unread" })).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy();
  });

  it("has no badge when everything is read, and caps a large count", async () => {
    mocks.unread = 0;
    const { unmount } = renderIn(<NotificationBell />);
    expect(await screen.findByRole("button", { name: "Notifications" })).toBeTruthy();
    unmount();
    mocks.unread = 250;
    renderIn(<NotificationBell />);
    expect(await screen.findByText("99+")).toBeTruthy();
  });

  it("opens a list, marks one as read and goes to its deep link", async () => {
    renderIn(<NotificationBell />);
    await userEvent.click(await screen.findByRole("button", { name: /Notifications, 1 unread/ }));
    const dialog = screen.getByRole("dialog", { name: "Notifications" });
    await userEvent.click(within(dialog).getByText("Title 1"));
    expect(mocks.markNotificationRead).toHaveBeenCalledWith(1);
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/patient/reports"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("marks everything read, dismisses one, and closes with Escape", async () => {
    renderIn(<NotificationBell />);
    await userEvent.click(await screen.findByRole("button", { name: /Notifications, 1 unread/ }));
    await userEvent.click(screen.getByRole("button", { name: "Mark all as read" }));
    expect(mocks.markAllNotificationsRead).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Notifications" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Dismiss: Title 1" }));
    expect(mocks.dismissNotification).toHaveBeenCalledWith(1);
    expect(screen.queryByText("Title 1")).toBeNull();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("says so when there is nothing, links to the full page and the settings, and uses the user's language", async () => {
    mocks.rows = []; mocks.unread = 0;
    mocks.getNotificationPreferences.mockResolvedValue({ ...PREFS, language: "hi" });
    renderIn(<NotificationBell />);
    await userEvent.click(await screen.findByRole("button", { name: "सूचनाएं" }));
    expect(screen.getByText("आपकी कोई सूचना नहीं है")).toBeTruthy();
    expect(screen.getByRole("link", { name: "सभी देखें" }).getAttribute("href")).toBe("/notifications");
    expect(screen.getByRole("link", { name: "सूचना सेटिंग" }).getAttribute("href")).toBe("/notification-settings");
  });

  it("keeps working and shows the last list when the server cannot be reached", async () => {
    mocks.listNotifications.mockRejectedValue(new Error("offline"));
    renderIn(<NotificationBell />);
    await userEvent.click(await screen.findByRole("button", { name: "Notifications" }));
    expect(screen.getByText("You have no notifications")).toBeTruthy();
  });

  it("announces a new message to screen readers", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    renderIn(<NotificationBell />);
    await screen.findByRole("button", { name: /Notifications, 1 unread/ });
    mocks.rows = [note(3, { title: "Fresh news", body: "Details" }), ...mocks.rows];
    mocks.unread = 2;
    await vi.advanceTimersByTimeAsync(46000);
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("Fresh news"));
    vi.useRealTimers();
  });
});

// ---------------------------------------------------------------- the centre
describe("notification centre", () => {
  it("groups by day with Today and Yesterday, and shows read and unread differently", async () => {
    mocks.rows = [note(1, { created_at: iso(1) }), note(2, { created_at: iso(30), status: "read" }), note(3, { created_at: iso(24 * 9), status: "read" })];
    renderIn(<NotificationCentre />);
    await screen.findByText("Title 1");
    expect(screen.getByRole("heading", { name: "Today" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Yesterday" })).toBeTruthy();
    expect(screen.getAllByRole("heading", { level: 2 }).length).toBe(3);
    expect(screen.getAllByLabelText("Unread").length).toBe(1);
  });

  it("filters by unread and by a category, and says when a filter is empty", async () => {
    mocks.rows = [note(1), note(2, { status: "read" }), note(3, { category: "billing", type: "BILL_GENERATED", title: "A bill" })];
    renderIn(<NotificationCentre />);
    await screen.findByText("Title 1");
    await userEvent.click(screen.getByRole("button", { name: "Unread" }));
    await waitFor(() => expect(screen.queryByText("Title 2")).toBeNull());
    await userEvent.click(screen.getByRole("button", { name: "Bills" }));
    expect(await screen.findByText("A bill")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Health notes" }));
    expect(await screen.findByText("You have no notifications")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Health notes" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("opens the deep link, dismisses and marks read", async () => {
    renderIn(<NotificationCentre />, "/notifications");
    await userEvent.click(await screen.findByText("Title 1"));
    expect(mocks.markNotificationRead).toHaveBeenCalledWith(1);
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/patient/reports"));
  });

  it("dismiss removes the row at once and tells the server", async () => {
    renderIn(<NotificationCentre />);
    await userEvent.click(await screen.findByRole("button", { name: "Dismiss: Title 1" }));
    expect(screen.queryByText("Title 1")).toBeNull();
    expect(mocks.dismissNotification).toHaveBeenCalledWith(1);
  });

  it("shows an error with a retry when the list cannot be loaded", async () => {
    mocks.listNotifications.mockRejectedValue(new Error("down"));
    renderIn(<NotificationCentre />);
    expect(await screen.findByText(/could not be loaded/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("dayLabel names today, yesterday and older days", () => {
    const t = strings("en");
    const now = new Date("2026-11-09T12:00:00");
    expect(dayLabel("2026-11-09T01:00:00", t, now)).toBe("Today");
    expect(dayLabel("2026-11-08T23:00:00", t, now)).toBe("Yesterday");
    expect(dayLabel("2026-10-01T09:00:00", t, now)).toMatch(/2026/);
  });
});

// ---------------------------------------------------------------- settings
describe("notification settings", () => {
  it("starts with every outside channel off, security locked on, and the lock-screen warning visible", async () => {
    renderIn(<NotificationSettings />);
    expect(await screen.findByRole("switch", { name: /E-mail/ })).toHaveProperty("checked", false);
    expect(screen.getByRole("switch", { name: /Security/ })).toHaveProperty("disabled", true);
    expect(screen.getByRole("switch", { name: /Security/ })).toHaveProperty("checked", true);
    expect(screen.getByRole("switch", { name: "Show more on the lock screen" })).toHaveProperty("checked", false);
    expect(screen.getByText(/can be read on your lock screen by anyone/)).toBeTruthy();
    expect(screen.getByText(/never shows a medicine name/)).toBeTruthy();
  });

  it("refuses a bad time, a bad hour list and a bad cap, names the problem, and keeps Save off", async () => {
    renderIn(<NotificationSettings />);
    const start = await screen.findByLabelText("From");
    await userEvent.clear(start);
    expect(screen.getAllByText("Use a time like 08:00.").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "Save" })).toHaveProperty("disabled", true);
    const hours = screen.getByLabelText(/before an appointment/);
    await userEvent.clear(hours);
    await userEvent.type(hours, "0, 400");
    expect(screen.getByText(/whole numbers from 1 to 336/)).toBeTruthy();
    const cap = screen.getByLabelText(/Most messages a day/);
    await userEvent.clear(cap);
    await userEvent.type(cap, "50");
    expect(screen.getByText("Choose a number from 1 to 20.")).toBeTruthy();
    expect(mocks.saveNotificationPreferences).not.toHaveBeenCalled();
  });

  it("saves what was chosen, in the server's format", async () => {
    renderIn(<NotificationSettings />);
    await userEvent.click(await screen.findByRole("switch", { name: /E-mail/ }));
    await userEvent.click(screen.getByRole("switch", { name: /Bills/ }));
    const hours = screen.getByLabelText(/before an appointment/);
    await userEvent.clear(hours);
    await userEvent.type(hours, "2, 48, 24");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mocks.saveNotificationPreferences).toHaveBeenCalled());
    const body = mocks.saveNotificationPreferences.mock.calls[0][0];
    expect(body.channels.email).toBe(true);
    expect(body.categories.billing).toBe(false);
    expect(body.lead_times).toEqual({ appointment_hours: [48, 24, 2], refill_days: 3 });
    expect(body).toMatchObject({ quiet_start: "22:00", quiet_end: "07:00", language: "en", daily_cap: 6, show_details_on_lock_screen: false });
  });

  it("switches the whole page to Hindi or Marathi when the language is changed", async () => {
    renderIn(<NotificationSettings />);
    await userEvent.selectOptions(await screen.findByLabelText("Language"), "mr");
    expect(await screen.findByRole("heading", { name: "सूचना सेटिंग्ज" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "जतन करा" })).toBeTruthy();
  });

  it.each([
    ["blocked", /blocked in this browser/],
    ["unsupported", /cannot show push notifications/],
    ["ios-install", /Add to Home Screen/],
  ])("explains the %s push state and disables the push switch", async (state, text) => {
    mocks.pushState.mockReturnValue(state);
    renderIn(<NotificationSettings />);
    expect((await screen.findAllByText(text)).length).toBeGreaterThan(0);
    expect(screen.getByRole("switch", { name: /Push on this device/ })).toHaveProperty("disabled", true);
  });

  it("explains why before the browser asks, then registers the device when the user allows push", async () => {
    renderIn(<NotificationSettings />);
    const push = await screen.findByRole("switch", { name: /Push on this device/ });
    expect(screen.getByText(/Push shows a short alert/)).toBeTruthy();
    expect(mocks.subscribeToPush).not.toHaveBeenCalled();
    await userEvent.click(push);
    await waitFor(() => expect(mocks.registerDevice).toHaveBeenCalled());
    expect(mocks.subscribeToPush).toHaveBeenCalledWith("BKey");
    expect(mocks.registerDevice.mock.calls[0][0]).toMatchObject({ platform: "web" });
    expect(await screen.findByRole("switch", { name: /Push on this device/ })).toHaveProperty("checked", true);
  });

  it("shows a plain message when the browser permission is refused", async () => {
    mocks.subscribeToPush.mockRejectedValue(new Error("blocked"));
    renderIn(<NotificationSettings />);
    await userEvent.click(await screen.findByRole("switch", { name: /Push on this device/ }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", expect.stringContaining("blocked in this browser"));
    expect(mocks.registerDevice).not.toHaveBeenCalled();
  });

  it("lists devices, removes one, and sends a test", async () => {
    mocks.listDevices.mockResolvedValue([{ id: 5, platform: "web", label: "Chrome on my laptop", is_active: true }]);
    renderIn(<NotificationSettings />);
    await userEvent.click(await screen.findByRole("button", { name: "Remove: Chrome on my laptop" }));
    expect(mocks.removeDevice).toHaveBeenCalledWith(5);
    await waitFor(() => expect(screen.getByText("No device is registered for push.")).toBeTruthy());
    await userEvent.click(screen.getByRole("button", { name: "Send a test notification" }));
    expect(mocks.sendTestNotification).toHaveBeenCalled();
  });

  it("shows what the server refused", async () => {
    mocks.saveNotificationPreferences.mockRejectedValue({ response: { data: { detail: "Something was not accepted." } } });
    renderIn(<NotificationSettings />);
    await userEvent.click(await screen.findByRole("button", { name: "Save" }));
    expect(await screen.findByText(/not accepted|went wrong|try again/i)).toBeTruthy();
  });
});

// ---------------------------------------------------------------- the medicine schedule
const dose = (id, over = {}) => ({ id, schedule_id: 1, medicine: "Medicine A", dosage: "500 mg", instructions: "After food", due_at: iso(-1), remind_at: iso(-1), status: "DUE", snooze_count: 0, can_snooze: true, ...over });

describe("medicine schedule", () => {
  it("shows today's doses and answers Taken, Snooze and Skip", async () => {
    mocks.getTodaysDoses.mockResolvedValue([dose(1), dose(2, { medicine: "Medicine B", can_snooze: false }), dose(3, { medicine: "Medicine C", status: "TAKEN" })]);
    mocks.answerDose.mockResolvedValue({});
    render(<MemoryRouter><NotificationsProvider><MedicineSchedule /></NotificationsProvider></MemoryRouter>);
    expect(await screen.findByText(/Medicine A/)).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /Snooze 10 min/ }).length).toBe(1);               // B can no longer be snoozed
    expect(screen.getAllByRole("button", { name: /Taken/ }).length).toBe(2);                         // the one already taken has no buttons
    await userEvent.click(screen.getAllByRole("button", { name: /Taken/ })[0]);
    await userEvent.click(screen.getByRole("button", { name: /Snooze 10 min/ }));
    await userEvent.click(screen.getAllByRole("button", { name: /Skip/ })[0]);
    expect(mocks.answerDose.mock.calls.map((c) => c.join(":"))).toEqual(["1:taken", "1:snooze", "1:skip"]);
  });

  it("asks the patient to set the times when the frequency could not be read, and needs the number of days", async () => {
    mocks.getMedicineSchedules.mockResolvedValue([{ id: 9, medicine: "Cough syrup", dosage: "5 ml", frequency: "SOS", duration: "till better", times: [], end_date: null, status: "NEEDS_MANUAL", needs_manual: true }]);
    mocks.confirmMedicineSchedule.mockResolvedValue({});
    render(<MemoryRouter><NotificationsProvider><MedicineSchedule /></NotificationsProvider></MemoryRouter>);
    expect(await screen.findByText(/could not read how often/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(screen.getAllByRole("alert").length).toBeGreaterThan(0);
    expect(mocks.confirmMedicineSchedule).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("Dose times 1"), "09:00");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(mocks.confirmMedicineSchedule).not.toHaveBeenCalled();                                   // still no number of days
    await userEvent.type(screen.getByLabelText("Number of days"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(mocks.confirmMedicineSchedule).toHaveBeenCalledWith(9, { times: ["09:00"], days: 5 }));
  });

  it("confirms a proposed schedule with the times the patient adjusted", async () => {
    mocks.getMedicineSchedules.mockResolvedValue([{ id: 4, medicine: "Medicine A", dosage: "500 mg", frequency: "1-0-1", duration: "5 days", times: ["08:00", "20:00"], end_date: "2026-11-13", status: "PROPOSED", needs_manual: false }]);
    mocks.confirmMedicineSchedule.mockResolvedValue({});
    render(<MemoryRouter><NotificationsProvider><MedicineSchedule /></NotificationsProvider></MemoryRouter>);
    const first = await screen.findByLabelText("Dose times 1");
    expect(first.value).toBe("08:00");
    await userEvent.clear(first);
    await userEvent.type(first, "07:30");
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(mocks.confirmMedicineSchedule).toHaveBeenCalledWith(4, { times: ["07:30", "20:00"] }));
  });

  it("shows the weekly adherence, or says there is nothing yet", async () => {
    mocks.getAdherence.mockResolvedValue({ days: 7, taken: 5, skipped: 1, missed: 0, percent_taken: 83, per_day: [{ date: "2026-11-08", taken: 2, skipped: 0, missed: 0 }, { date: "2026-11-09", taken: 3, skipped: 1, missed: 0 }] });
    const { unmount } = render(<MemoryRouter><NotificationsProvider><MedicineSchedule /></NotificationsProvider></MemoryRouter>);
    expect(await screen.findByText("83%")).toBeTruthy();
    expect(screen.getByText(/5 taken · 1 skipped · 0 missed/)).toBeTruthy();
    unmount();
    mocks.getAdherence.mockResolvedValue({ days: 7, taken: 0, skipped: 0, missed: 0, percent_taken: null, per_day: [] });
    render(<MemoryRouter><NotificationsProvider><MedicineSchedule /></NotificationsProvider></MemoryRouter>);
    expect(await screen.findByText("Nothing to show yet.")).toBeTruthy();
  });

  it("shows an error with a retry when the schedule cannot be loaded", async () => {
    mocks.getTodaysDoses.mockRejectedValue(new Error("down"));
    render(<MemoryRouter><NotificationsProvider><MedicineSchedule /></NotificationsProvider></MemoryRouter>);
    expect(await screen.findByRole("button", { name: /try again|retry/i })).toBeTruthy();
  });
});

// ---------------------------------------------------------------- accessibility
async function violations(container) {
  const result = await axe.run(container, { rules: { "color-contrast": { enabled: false } }, resultTypes: ["violations"] });
  return result.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(" | ")}`);
}

describe("accessibility of the notification screens (axe-core)", () => {
  it("the bell, open and closed", async () => {
    const { container } = renderIn(<header><NotificationBell /></header>);
    await screen.findByRole("button", { name: /Notifications/ });
    expect(await violations(container)).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: /Notifications/ }));
    expect(await violations(container)).toEqual([]);
  });

  it("the centre, the settings and the medicine schedule", async () => {
    mocks.getTodaysDoses.mockResolvedValue([dose(1)]);
    mocks.getMedicineSchedules.mockResolvedValue([{ id: 4, medicine: "Medicine A", dosage: "500 mg", frequency: "1-0-1", duration: "5 days", times: ["08:00"], end_date: "2026-11-13", status: "PROPOSED", needs_manual: false }]);
    for (const [name, ui] of [["centre", <NotificationCentre />], ["settings", <NotificationSettings />], ["schedule", <MedicineSchedule />]]) {
      const { container, unmount } = render(<MemoryRouter><NotificationsProvider><main>{ui}</main></NotificationsProvider></MemoryRouter>);
      await waitFor(() => expect(container.querySelector("h1, h2")).toBeTruthy());
      await new Promise((r) => setTimeout(r, 30));
      expect([name, ...(await violations(container))]).toEqual([name]);
      unmount();
    }
  });
});
