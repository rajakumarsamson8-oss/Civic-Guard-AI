import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import ComplaintTimeline from "../components/ComplaintTimeline";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { resolveApiUrl } from "../services/api";
import { complaintService } from "../services/complaintService";

export default function MyReportsPage() {
  const { isAuthenticated } = useAuth();
  const { t } = useLanguage();

  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [expandedId, setExpandedId] = useState(null);

  useEffect(() => {
    if (!isAuthenticated) {
      setLoading(false);
      return;
    }
    complaintService
      .getMyComplaints()
      .then((data) => setReports(data.complaints || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [isAuthenticated]);

  const filtered = reports.filter((c) => {
    const q = search.toLowerCase();
    const matchQ = !q || `${c.reference_id} ${c.title} ${c.category}`.toLowerCase().includes(q);
    const matchSt = !statusFilter || c.status === statusFilter;
    return matchQ && matchSt;
  });

  return (
    <Layout title={t("nav_my_reports")}>
      <div style={{ marginBottom: 20 }}>
        <h1 className="gradient-heading page-title">{t("nav_my_reports")}</h1>
        <p className="page-subtitle">{t("mr_subtitle")}</p>
      </div>

      {!isAuthenticated ? (
        <div className="glass-card">
          <div className="alert-banner warning">
            <span>
              {t("mr_auth_needed")}{" "}
              <Link to="/login" style={{ color: "var(--accent-cyan)", textDecoration: "underline", margin: "0 4px" }}>
                {t("common_signin")}
              </Link>
            </span>
          </div>
        </div>
      ) : (
        <>
          <div className="glass-card" style={{ marginBottom: 20, padding: 16 }}>
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
              <input
                className="form-control"
                style={{ flex: "2 1 260px" }}
                type="text"
                aria-label={t("mr_search_placeholder")}
                placeholder={t("mr_search_placeholder")}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <select
                className="form-select"
                style={{ flex: "1 1 200px" }}
                aria-label={t("mr_all_statuses")}
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">{t("mr_all_statuses")}</option>
                <option value="Submitted">{t("status_submitted")}</option>
                <option value="Pending">{t("stat_my_pending")}</option>
                <option value="Under Review">{t("status_under_review")}</option>
                <option value="Assigned">{t("status_assigned")}</option>
                <option value="In Progress">{t("status_in_progress")}</option>
                <option value="Pending Verification">{t("status_pending_verification")}</option>
                <option value="Resolved">{t("status_resolved")}</option>
                <option value="Rejected">{t("status_rejected")}</option>
                <option value="Reopened">{t("status_reopened")}</option>
              </select>
            </div>
          </div>

          {loading ? (
            <div className="glass-card">{t("mr_loading")}</div>
          ) : error ? (
            <div className="glass-card"><div className="alert-banner error">{error}</div></div>
          ) : filtered.length === 0 ? (
            <div className="glass-card"><div className="alert-banner">{t("mr_empty")}</div></div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
              {filtered.map((c) => {
                const isOpen = expandedId === c.id;
                return (
                  <article key={c.id} className="glass-card glass-card-hover">
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
                      <div>
                        <div style={{ fontSize: "0.8rem", color: "var(--accent-cyan)", fontWeight: 700 }}>
                          {c.reference_id} · {c.category}
                        </div>
                        <h3 style={{ fontSize: "1.15rem", marginTop: 4 }}>{c.title}</h3>
                      </div>
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <SeverityBadge severity={c.effective_severity} />
                        <StatusBadge status={c.status} />
                      </div>
                    </div>

                    <p style={{ color: "var(--text-secondary)", marginTop: 10, fontSize: "0.92rem" }}>{c.description}</p>

                    <div style={{ display: "flex", flexWrap: "wrap", gap: 16, marginTop: 12, fontSize: "0.82rem", color: "var(--text-muted)" }}>
                      <span>{t("mr_coords")}: {c.latitude?.toFixed(5)}, {c.longitude?.toFixed(5)}</span>
                      {c.address && <span>{t("mr_address")}: {c.address}</span>}
                      <span>{t("mr_department")}: {c.department_name || t("mr_pending_assignment")}</span>
                      <span>{t("mr_reported")}: {c.created_at ? new Date(c.created_at).toLocaleString() : ""}</span>
                    </div>

                    {(c.before_image_url || c.after_image_url) && (
                      <div style={{ marginTop: 14, display: "flex", gap: 14, flexWrap: "wrap" }}>
                        {c.before_image_url && (
                          <img
                            src={resolveApiUrl(c.before_image_url)}
                            alt={t("ver_before")}
                            style={{ width: "min(100%, 220px)", height: 130, objectFit: "cover", borderRadius: 12, border: "1px solid var(--glass-border)" }}
                          />
                        )}
                        {c.after_image_url && (
                          <img
                            src={resolveApiUrl(c.after_image_url)}
                            alt={t("ver_after")}
                            style={{ width: "min(100%, 220px)", height: 130, objectFit: "cover", borderRadius: 12, border: "1px solid var(--accent-teal)" }}
                          />
                        )}
                      </div>
                    )}

                    <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 14 }}>
                      <button
                        type="button"
                        className="btn btn-glass btn-sm"
                        onClick={() => setExpandedId(isOpen ? null : c.id)}
                      >
                        {isOpen ? t("mr_hide_timeline") : t("mr_view_timeline")}
                      </button>
                      {c.status === "Pending Verification" && (
                        <Link to="/verification" className="btn btn-success btn-sm">
                          {t("mr_review_verify")}
                        </Link>
                      )}
                    </div>

                    {isOpen && <ComplaintTimeline complaint={c} />}
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </Layout>
  );
}
