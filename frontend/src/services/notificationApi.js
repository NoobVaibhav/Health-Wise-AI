import api from "./api";

const num = (v) => (v == null ? 0 : Number(v));

export const listNotifications = (params = {}) =>
  api.get("/notifications", { params }).then((r) => ({ rows: r.data, total: num(r.headers?.["x-total-count"]) || r.data.length, unread: num(r.headers?.["x-unread-count"]) }));
export const markNotificationRead = (id) => api.post(`/notifications/${id}/read`).then((r) => r.data);
export const markAllNotificationsRead = () => api.post("/notifications/read-all").then((r) => r.data);
export const dismissNotification = (id) => api.post(`/notifications/${id}/dismiss`).then((r) => r.data);

export const getNotificationPreferences = () => api.get("/notifications/preferences").then((r) => r.data);
export const saveNotificationPreferences = (body) => api.put("/notifications/preferences", body).then((r) => r.data);
export const getPushConfig = () => api.get("/notifications/push/config").then((r) => r.data);
export const listDevices = () => api.get("/notifications/devices").then((r) => r.data);
export const registerDevice = (body) => api.post("/notifications/devices", body).then((r) => r.data);
export const removeDevice = (id) => api.delete(`/notifications/devices/${id}`).then((r) => r.data);
export const sendTestNotification = () => api.post("/notifications/test").then((r) => r.data);

export const getMedicineSchedules = () => api.get("/medicine/schedules").then((r) => r.data);
export const confirmMedicineSchedule = (id, body) => api.post(`/medicine/schedules/${id}/confirm`, body).then((r) => r.data);
export const getTodaysDoses = () => api.get("/medicine/today").then((r) => r.data);
export const answerDose = (id, action) => api.post(`/medicine/doses/${id}/${action}`).then((r) => r.data);
export const getAdherence = () => api.get("/medicine/adherence").then((r) => r.data);
