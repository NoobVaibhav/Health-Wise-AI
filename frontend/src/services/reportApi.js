import api from "./api";
import { getPage } from "./paged";
import { datedFileName, fetchFile } from "../utils/fileActions";

/** Upload a real file for a patient. onProgress receives 0-100 for the upload part only. */
export const uploadReport = (file, patientId, doctorId, onProgress) => {
  const form = new FormData();
  form.append("file", file);
  form.append("patient_id", patientId);
  if (doctorId) form.append("doctor_id", doctorId);
  return api
    .post("/reports/upload", form, {
      onUploadProgress: (e) => e.total && onProgress?.(Math.round((e.loaded / e.total) * 100)),
    })
    .then((r) => r.data);
};

export const listReports = (patientId) =>
  api.get("/reports", { params: patientId ? { patient_id: patientId } : {} }).then((r) => r.data);
export const listReportsPage = ({ needsReview = false, q = "" } = {}, offset = 0) =>
  getPage("/reports", { ...(needsReview ? { needs_review: true } : {}), ...(q.trim() ? { q: q.trim() } : {}) }, offset);
export const getReport = (id) => api.get(`/reports/${id}`).then((r) => r.data);
export const refreshInsights = (id) => api.post(`/reports/${id}/insights/refresh`).then((r) => r.data);
export const deleteReport = (id) => api.delete(`/reports/${id}`).then((r) => r.data);
export const reportFileUrl = (id) => `/api/reports/${id}/file`;

/** The original file is private: it is fetched with the sign-in header as a blob (see utils/fileActions.js) and shown in the in-app viewer. */
export const fetchReportFile = (id, opts = {}) => fetchFile(`/reports/${id}/file`, { fallbackName: "HealthWise_Report.pdf", ...opts });

/** The summary as a real PDF made by the server ("short" = one page, "full" = every result). */
export const fetchReportSummary = (id, mode = "full", opts = {}) =>
  fetchFile(`/reports/${id}/summary.pdf`, { params: { mode }, fallbackName: datedFileName(mode === "short" ? "Summary" : "Analysis", "pdf"), ...opts });
