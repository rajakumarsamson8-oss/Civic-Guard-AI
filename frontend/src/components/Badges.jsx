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

export function StatusBadge({ status }) {
  const { t } = useLanguage();
  const raw = status || "Submitted";
  const s = String(raw).toLowerCase();
  let cls = "badge-pending";
  let label = raw;
  if (s.includes("submitted")) {
    label = t("status_submitted");
  } else if (s.includes("review")) {
    cls = "badge-progress";
    label = t("status_under_review");
  } else if (s.includes("assigned")) {
    cls = "badge-progress";
    label = t("status_assigned");
  } else if (s.includes("progress")) {
    cls = "badge-progress";
    label = t("status_in_progress");
  } else if (s.includes("verification")) {
    cls = "badge-verify";
    label = t("status_pending_verification");
  } else if (s.includes("resolved") && !s.includes("not")) {
    cls = "badge-resolved";
    label = t("status_resolved");
  } else if (s.includes("reopen")) {
    cls = "badge-reopened";
    label = t("status_reopened");
  } else if (s.includes("reject")) {
    cls = "badge-reopened";
    label = t("status_rejected");
  }
  return <span className={`badge ${cls}`}>{label}</span>;
}
