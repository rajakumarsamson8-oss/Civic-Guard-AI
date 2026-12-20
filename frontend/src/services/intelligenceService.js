import { apiRequest } from "./api";

export const intelligenceService = {
  getPublicOverview: (lang = "en") =>
    apiRequest(`/api/intelligence/overview?lang=${encodeURIComponent(lang === "ta" ? "ta" : "en")}`),
  getAdminIntelligence: () => apiRequest("/api/intelligence/admin"),
  generateAdminBrief: (language = "en") =>
    apiRequest("/api/intelligence/admin-brief", {
      method: "POST",
      body: JSON.stringify({ language: language === "ta" ? "ta" : "en" }),
    }),
};
