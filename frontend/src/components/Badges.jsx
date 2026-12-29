import React from "react";
import { useLanguage } from "../context/LanguageContext";

export function SeverityBadge({ severity }) {
  const { t } = useLanguage();
  const s = String(severity || "MEDIUM").toUpperCase();
  const map = {
    LOW: "badge-low",
    MEDIUM: "badge-medium",
    HIGH: "badge-high",
    CRITICAL: "badge-critical",
  };
  const labelMap = {
    LOW: t("sev_low"),
    MEDIUM: t("sev_medium"),
    HIGH: t("sev_high"),
    CRITICAL: t("sev_critical"),
  };
  return <span className={`badge ${map[s] || "badge-medium"}`}>{labelMap[s] || s}</span>;
}

export function getStatusInfo(status, t) {
  const raw = status || "Submitted";
  const s = String(raw).trim().toLowerCase();
  if (s.includes("submitted")) {
    return { cls: "badge-pending", label: t("status_submitted") };
  }
  if (s.includes("review")) {
    return { cls: "badge-progress", label: t("status_under_review") };
  }
  if (s.includes("assigned")) {
    return { cls: "badge-progress", label: t("status_assigned") };
  }
  if (s.includes("progress")) {
    return { cls: "badge-progress", label: t("status_in_progress") };
  }
  if (s.includes("verification")) {
    return { cls: "badge-verify", label: t("status_pending_verification") };
  }
  if (s.includes("pending")) {
    return { cls: "badge-pending", label: t("status_pending") };
  }
  if (s.includes("resolved") && !s.includes("not")) {
    return { cls: "badge-resolved", label: t("status_resolved") };
  }
  if (s.includes("verified")) {
    return { cls: "badge-resolved", label: t("status_verified") };
  }
  if (s.includes("reopen")) {
    return { cls: "badge-reopened", label: t("status_reopened") };
  }
  if (s.includes("reject")) {
    return { cls: "badge-reopened", label: t("status_rejected") };
  }
  return { cls: "badge-pending", label: raw };
}

export function StatusBadge({ status }) {
  const { t } = useLanguage();
  const { cls, label } = getStatusInfo(status, t);
  return <span className={`badge ${cls}`}>{label}</span>;
}
