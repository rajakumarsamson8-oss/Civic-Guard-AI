import { apiRequest } from "./api";

export const complaintService = {
  getSummary: () => apiRequest("/api/complaints/summary"),
  getMyComplaints: () => apiRequest("/api/complaints/mine"),
  getComplaintDetail: (id) => apiRequest(`/api/complaints/${id}`),
  getTimeline: (id) => apiRequest(`/api/complaints/${id}/timeline`),
  getMapData: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    });
    const q = qs.toString();
    return apiRequest(`/api/complaints/map-data${q ? `?${q}` : ""}`);
  },
  checkDuplicates: (payload) =>
    apiRequest("/api/complaints/check-duplicates", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createComplaint: (formData) =>
    apiRequest("/api/complaints", {
      method: "POST",
      body: formData,
    }),
  getVerificationQueue: () => apiRequest("/api/complaints/verification-queue"),
  verifyComplaint: (id, payload) =>
    apiRequest(`/api/complaints/${id}/verify`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  inspectIssue: (formData) =>
    apiRequest("/api/analysis/inspect", {
      method: "POST",
      body: formData,
    }),
  getAiStatus: () => apiRequest("/api/analysis/status"),
  reverseGeocode: (lat, lng, lang = "en") =>
    apiRequest(`/api/location/reverse-geocode?lat=${lat}&lng=${lng}&lang=${lang}`),
};

export const notificationService = {
  list: () => apiRequest("/api/notifications"),
  markRead: (id) => apiRequest(`/api/notifications/${id}/read`, { method: "POST" }),
  markAllRead: () => apiRequest("/api/notifications/read-all", { method: "POST" }),
};
