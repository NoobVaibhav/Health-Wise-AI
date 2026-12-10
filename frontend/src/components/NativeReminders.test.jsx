import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const h = vi.hoisted(() => ({
  native: true, user: { id: 1, role: "PATIENT" }, permission: "granted", pending: [], scheduled: [], handlers: {}, appHandlers: {}, navigate: null,
  doses: [], schedules: [], prefs: { language: "en", categories: { medicine: true } },
}));
vi.mock("@capacitor/core", () => ({ Capacitor: { isNativePlatform: () => h.native } }));
vi.mock("@capacitor/app", () => ({ App: { addListener: vi.fn(async (name, fn) => { h.appHandlers[name] = fn; return { remove() {} }; }) } }));
vi.mock("@capacitor/local-notifications", () => ({
  LocalNotifications: {
    checkPermissions: vi.fn(async () => ({ display: h.permission })),
    requestPermissions: vi.fn(async () => { if (h.permission === "prompt") h.permission = h.allow === false ? "denied" : "granted"; return { display: h.permission }; }),
    createChannel: vi.fn(async () => {}),
    getPending: vi.fn(async () => ({ notifications: h.pending })),
    cancel: vi.fn(async () => { h.pending = []; }),
    schedule: vi.fn(async ({ notifications }) => { h.scheduled = notifications; h.pending = notifications.map((n) => ({ id: n.id })); }),
    addListener: vi.fn(async (name, fn) => { h.handlers[name] = fn; return { remove() {} }; }),
  },
}));
vi.mock("react-router-dom", async (orig) => ({ ...(await orig()), useNavigate: () => h.navigate }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: h.user }) }));
vi.mock("../services/notificationApi", () => ({
  getTodaysDoses: vi.fn(async () => h.doses), getMedicineSchedules: vi.fn(async () => h.schedules), getNotificationPreferences: vi.fn(async () => h.prefs),
}));
import { LocalNotifications } from "@capacitor/local-notifications";
import NativeReminders from "./NativeReminders";
import NativeReminderToggle from "./NativeReminderToggle";

const future = (minutes) => new Date(Date.now() + minutes * 60000).toISOString();

beforeEach(() => {
  h.native = true; h.user = { id: 1, role: "PATIENT" }; h.permission = "granted"; h.allow = true; h.pending = []; h.scheduled = []; h.handlers = {}; h.appHandlers = {};
  h.navigate = vi.fn(); h.doses = [{ id: 1, status: "DUE", remind_at: future(90) }]; h.schedules = []; h.prefs = { language: "en", categories: { medicine: true } };
  localStorage.clear(); vi.clearAllMocks();
});

describe("the phone's medicine reminders", () => {
  it("a patient who switched them on gets the day's doses scheduled, and they are refreshed when the app comes back to the front", async () => {
    localStorage.setItem("hw_native_reminders", "yes");
    render(<NativeReminders language="en" />);
    await waitFor(() => expect(h.scheduled).toHaveLength(1));
    expect(h.scheduled[0].title).toBe("Time for your medicine");
    h.doses = [{ id: 1, status: "DUE", remind_at: future(90) }, { id: 2, status: "DUE", remind_at: future(300) }];
    h.appHandlers.appStateChange({ isActive: true });
    await waitFor(() => expect(h.scheduled).toHaveLength(2));
    h.appHandlers.appStateChange({ isActive: false });                                    // going to the background does not need a refresh
    expect(LocalNotifications.schedule).toHaveBeenCalledTimes(2);
  });
  it("uses the language of the person's notification settings", async () => {
    localStorage.setItem("hw_native_reminders", "yes");
    h.prefs = { language: "hi", categories: { medicine: true } };
    render(<NativeReminders language="en" />);
    await waitFor(() => expect(h.scheduled[0]?.title).toMatch(/दवा/));
  });
  it("does nothing until the person switched it on, and nothing for staff or in a browser", async () => {
    render(<NativeReminders />);
    await new Promise((r) => setTimeout(r, 30));
    expect(LocalNotifications.schedule).not.toHaveBeenCalled();
    localStorage.setItem("hw_native_reminders", "yes");
    h.user = { id: 2, role: "DOCTOR" };
    render(<NativeReminders />);
    await new Promise((r) => setTimeout(r, 30));
    expect(LocalNotifications.schedule).not.toHaveBeenCalled();
    h.user = { id: 1, role: "PATIENT" }; h.native = false;
    render(<NativeReminders />);
    await new Promise((r) => setTimeout(r, 30));
    expect(LocalNotifications.schedule).not.toHaveBeenCalled();
  });
  it("with the Medicines category off in the settings the reminders are removed", async () => {
    localStorage.setItem("hw_native_reminders", "yes");
    h.pending = [{ id: 5 }];
    h.prefs = { language: "en", categories: { medicine: false } };
    render(<NativeReminders />);
    await waitFor(() => expect(LocalNotifications.cancel).toHaveBeenCalled());
    expect(LocalNotifications.schedule).not.toHaveBeenCalled();
  });
  it("a tap on a reminder opens the medicines page", async () => {
    localStorage.setItem("hw_native_reminders", "yes");
    render(<NativeReminders />);
    await waitFor(() => expect(h.handlers.localNotificationActionPerformed).toBeTruthy());
    h.handlers.localNotificationActionPerformed({ notification: { extra: { url: "/patient/medicines" } } });
    expect(h.navigate).toHaveBeenCalledWith("/patient/medicines");
  });
  it("when the server cannot be reached the reminders already on the phone are left alone", async () => {
    localStorage.setItem("hw_native_reminders", "yes");
    const api = await import("../services/notificationApi");
    api.getTodaysDoses.mockRejectedValueOnce(new Error("offline"));
    h.pending = [{ id: 9 }];
    render(<NativeReminders />);
    await new Promise((r) => setTimeout(r, 40));
    expect(LocalNotifications.cancel).not.toHaveBeenCalled();
    expect(h.pending).toEqual([{ id: 9 }]);
  });
});

describe("the switch in the notification settings", () => {
  it("is not shown in a browser", () => {
    h.native = false;
    const { container } = render(<NativeReminderToggle />);
    expect(container.textContent).toBe("");
  });
  it("asks for permission only when it is switched on, then says it is on", async () => {
    h.permission = "prompt";
    render(<NativeReminderToggle language="en" />);
    const sw = await screen.findByRole("switch", { name: "Reminders on this phone" });
    expect(sw.checked).toBe(false);
    expect(LocalNotifications.requestPermissions).not.toHaveBeenCalled();
    await userEvent.click(sw);
    expect(await screen.findByText("Reminders on this phone are on.")).toBeTruthy();
    expect(localStorage.getItem("hw_native_reminders")).toBe("yes");
    await userEvent.click(screen.getByRole("switch"));
    await waitFor(() => expect(screen.getByRole("switch").checked).toBe(false));
    expect(localStorage.getItem("hw_native_reminders")).toBe("no");
  });
  it("tells the person how to allow notifications when they were refused, and the switch stays off", async () => {
    h.permission = "prompt"; h.allow = false;
    render(<NativeReminderToggle language="en" />);
    await userEvent.click(await screen.findByRole("switch"));
    expect(await screen.findByText(/Open your phone's Settings/)).toBeTruthy();
    expect(screen.getByRole("switch").checked).toBe(false);
  });
  it("speaks Hindi and Marathi", async () => {
    const { unmount } = render(<NativeReminderToggle language="hi" />);
    expect(await screen.findByText("इस फ़ोन पर रिमाइंडर")).toBeTruthy();
    unmount();
    render(<NativeReminderToggle language="mr" />);
    expect(await screen.findByText("या फोनवर रिमाइंडर")).toBeTruthy();
  });
});
