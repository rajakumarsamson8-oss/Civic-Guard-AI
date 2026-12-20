import { apiRequest, getAuthToken, resolveApiUrl } from "./api";

export const adminService = {
  getDashboard: () => apiRequest("/api/admin/dashboard"),
  updateComplaint: (id, formData) =>
    apiRequest(`/api/admin/complaints/${id}`, {
      method: "POST",
      body: formData,
    }),
  approveRepair: (id, decision, notes = "") =>
    apiRequest(`/api/admin/complaints/${id}/approve-repair`, {
      method: "POST",
      body: JSON.stringify({ decision, notes }),
    }),
  listUsers: () => apiRequest("/api/auth/admin/users"),
  createUser: (payload) =>
    apiRequest("/api/auth/admin/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateUser: (id, payload) =>
    apiRequest(`/api/auth/admin/users/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  downloadReport: async (format = "csv") => {
    const token = getAuthToken();
    const headers = new Headers();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const res = await fetch(resolveApiUrl(`/api/admin/reports/export?format=${format}`), {
      headers,
      credentials: "include",
    });
    if (!res.ok) {
      throw new Error(`Failed to export ${format.toUpperCase()} report (HTTP ${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = format === "json" ? "civic_guard_report.json" : "civic_guard_report.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
