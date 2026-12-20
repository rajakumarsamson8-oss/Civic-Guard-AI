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

export default function ComplaintTimeline({ complaint }) {
  const { t } = useLanguage();
  const history = complaint?.timeline || [];
  const current = complaint?.status || "Submitted";

  return (
    <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--glass-border)" }}>
      <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "var(--accent-cyan)", marginBottom: 10 }}>
        {t("tl_heading")}
      </div>

      {/* Milestone Progress Strip */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 12 }}>
        {MILESTONES.map((step) => {
          const reached =
            step.raw === current ||
            history.some((h) => h.new_status === step.raw) ||
            (current === "Resolved" && step.raw !== "Rejected");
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

      {/* Detailed Audit Events */}
      {history.length > 0 && (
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
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                <strong>
                  {event.old_status ? `${event.old_status} → ${event.new_status}` : event.new_status}
                </strong>
                <span style={{ color: "var(--text-muted)", fontSize: "0.75rem" }}>
                  {event.created_at ? new Date(event.created_at).toLocaleString() : ""}
                </span>
              </div>
              {event.notes && (
                <div style={{ color: "var(--text-secondary)", marginTop: 3 }}>{event.notes}</div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
