import React from "react";
import { CheckCircle2, Clock } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";

const MILESTONES = [
  { raw: "Submitted", key: "status_submitted" },
  { raw: "Under Review", key: "status_under_review" },
  { raw: "Assigned", key: "status_assigned" },
  { raw: "In Progress", key: "status_in_progress" },
  { raw: "Pending Verification", key: "status_pending_verification" },
  { raw: "Resolved", key: "status_resolved" },
];

const STAGE_ORDER = {
  Pending: 0,
  Submitted: 0,
  "Under Review": 1,
  Assigned: 2,
  "In Progress": 3,
  Reopened: 3,
  "Pending Verification": 4,
  Resolved: 5,
};

function formatStatusLabel(rawStatus, t) {
  switch (rawStatus) {
    case "Submitted":
      return t("status_submitted");
    case "Pending":
      return t("stat_my_pending");
    case "Under Review":
      return t("status_under_review");
    case "Assigned":
      return t("status_assigned");
    case "In Progress":
      return t("status_in_progress");
    case "Pending Verification":
      return t("status_pending_verification");
    case "Resolved":
      return t("status_resolved");
    case "Rejected":
      return t("status_rejected");
    case "Reopened":
      return t("status_reopened");
    default:
      return rawStatus || "";
  }
}

function formatActorLabel(role, t) {
  if (!role) return "";
  return role === "admin" ? t("tl_actor_admin") : t("tl_actor_citizen");
}

export default function ComplaintTimeline({ complaint }) {
  const { t } = useLanguage();
  const history = complaint?.timeline || [];
  const current = complaint?.status || "Submitted";
  const currentIdx = Object.prototype.hasOwnProperty.call(STAGE_ORDER, current)
    ? STAGE_ORDER[current]
    : -1;

  return (
    <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--glass-border)" }}>
      <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "var(--accent-cyan)", marginBottom: 10 }}>
        {t("tl_heading")}
      </div>

      {/* Milestone Progress Strip */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 12 }}>
        {MILESTONES.map((step, idx) => {
          const reached =
            step.raw === current ||
            (current === "Pending" && idx === 0) ||
            (currentIdx >= idx && current !== "Rejected") ||
            history.some((h) => h.new_status === step.raw);
          return (
            <div
              key={step.raw}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 5,
                padding: "4px 10px",
                borderRadius: 999,
                fontSize: "0.74rem",
                fontWeight: 600,
                background: reached ? "rgba(14, 165, 233, 0.14)" : "var(--surface-subtle)",
                border: `1px solid ${reached ? "rgba(14, 165, 233, 0.42)" : "var(--glass-border)"}`,
                color: reached ? "var(--accent-cyan)" : "var(--text-muted)",
              }}
            >
              {reached ? <CheckCircle2 size={12} /> : <Clock size={12} />}
              <span>{t(step.key)}</span>
            </div>
          );
        })}
      </div>

      {/* Detailed Audit Events from Actual Backend History */}
      {history.length === 0 ? (
        <div className="alert-banner" style={{ fontSize: "0.8rem" }}>
          {t("tl_no_events")}
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {history.map((event) => (
            <div
              key={event.id}
              style={{
                padding: "8px 12px",
                borderRadius: 10,
                background: "var(--input-bg)",
                border: "1px solid var(--glass-border)",
                fontSize: "0.8rem",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <strong>
                    {event.old_status
                      ? `${formatStatusLabel(event.old_status, t)} → ${formatStatusLabel(event.new_status, t)}`
                      : formatStatusLabel(event.new_status, t)}
                  </strong>
                  {event.actor_role && (
                    <span className="badge badge-low" style={{ fontSize: "0.68rem", padding: "2px 7px" }}>
                      {formatActorLabel(event.actor_role, t)}
                    </span>
                  )}
                </div>
                <span style={{ color: "var(--text-muted)", fontSize: "0.75rem" }}>
                  {event.created_at ? new Date(event.created_at).toLocaleString() : ""}
                </span>
              </div>
              {event.notes && (
                <div style={{ color: "var(--text-secondary)", marginTop: 4 }}>{event.notes}</div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
