import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Cpu, MapPin, RefreshCw, ShieldCheck, TrendingUp } from "lucide-react";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import Layout from "../components/Layout";
import { useLanguage } from "../context/LanguageContext";
import { intelligenceService } from "../services/intelligenceService";

export default function IntelligencePage() {
  const { lang, t } = useLanguage();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadOverview = useCallback(() => {
    setLoading(true);
    setError("");
    intelligenceService
      .getPublicOverview(lang)
      .then((res) => setData(res))
      .catch((err) => setError(err.message || "Unable to load civic intelligence overview."))
      .finally(() => setLoading(false));
  }, [lang]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const progress = data?.city_progress || {};
  const priorities = data?.priority_summary || [];
  const hotspots = data?.hotspots || [];
  const recurring = data?.recurring_intelligence || {};
  const depts = data?.department_performance || [];
  const maintenance = data?.predictive_maintenance || {};
  const advisories = maintenance.advisories || [];
  const safetyAlerts = data?.public_safety_advisories || [];

  return (
    <Layout title={t("nav_intelligence")}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: 14, marginBottom: 18 }}>
        <div>
          <span className="badge badge-progress" style={{ marginBottom: 8 }}>
            {t("intel_badge")}
          </span>
          <h1 className="gradient-heading page-title">{t("intel_title")}</h1>
          <p className="page-subtitle">{t("intel_subtitle")}</p>
        </div>
        <button type="button" className="btn btn-glass btn-sm" onClick={loadOverview} disabled={loading}>
          <RefreshCw size={15} />
          <span>{t("intel_refresh")}</span>
        </button>
      </div>

      <div className="alert-banner" style={{ marginBottom: 20, fontSize: "0.84rem" }}>
        <ShieldCheck size={16} />
        <span>{t("intel_privacy_note")}</span>
      </div>

      {loading ? (
        <div className="glass-card">{t("intel_loading")}</div>
      ) : error ? (
        <div className="glass-card">
          <div className="alert-banner error" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
            <span>{error}</span>
            <button type="button" className="btn btn-glass btn-sm" onClick={loadOverview}>
              {t("intel_error_retry")}
            </button>
          </div>
        </div>
      ) : (
        <>
          {/* City Progress KPIs */}
          <section className="grid-stats grid-stats-4">
            <div className="glass-card stat-card">
              <div className="stat-label">{t("intel_city_total")}</div>
              <div className="stat-value">{progress.total_complaints ?? 0}</div>
            </div>
            <div className="glass-card stat-card">
              <div className="stat-label">{t("intel_city_active")}</div>
              <div className="stat-value" style={{ color: "var(--status-warning)" }}>
                {progress.active_complaints ?? 0}
              </div>
            </div>
            <div className="glass-card stat-card">
              <div className="stat-label">{t("intel_city_resolved")}</div>
              <div className="stat-value" style={{ color: "var(--status-success)" }}>
                {progress.resolved_complaints ?? 0}
              </div>
            </div>
            <div className="glass-card stat-card">
              <div className="stat-label">{t("intel_resolution_rate")}</div>
              <div className="stat-value gradient-heading">{progress.resolution_rate_pct ?? 0}%</div>
            </div>
          </section>

          {/* Public Safety Advisories + Approximate Hotspots */}
          <section className="grid-2" style={{ marginBottom: 24 }}>
            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
                <AlertTriangle size={18} color="#F87171" />
                <span>{t("intel_safety_advisories")}</span>
              </h2>
              {safetyAlerts.length === 0 ? (
                <div className="alert-banner">{t("intel_no_safety_advisories")}</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {safetyAlerts.map((a, idx) => (
                    <div key={idx} className="glass-card" style={{ padding: 12, borderRadius: 12, borderColor: "rgba(239,68,68,0.35)" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <strong>{a.category}</strong>
                        <div style={{ display: "flex", gap: 6 }}>
                          <SeverityBadge severity={a.severity} />
                          <span className="badge badge-critical">Score {a.priority_score}/100</span>
                        </div>
                      </div>
                      <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 4 }}>
                        Approx. Zone: {a.approx_latitude ?? "N/A"}, {a.approx_longitude ?? "N/A"} · {a.priority_tier}
                      </div>
                      {a.explainable_factors?.length > 0 && (
                        <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: 6 }}>
                          {a.explainable_factors.join(" · ")}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
                <MapPin size={18} color="#22D3EE" />
                <span>{t("intel_hotspots_title")}</span>
              </h2>
              {hotspots.length === 0 ? (
                <div className="alert-banner">{t("intel_no_hotspots")}</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {hotspots.map((hs) => (
                    <div key={hs.hotspot_id} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <strong>
                          {hs.hotspot_id} · {hs.dominant_category}
                        </strong>
                        <span className={`badge ${hs.risk_level === "CRITICAL" ? "badge-critical" : "badge-high"}`}>
                          {hs.risk_level}
                        </span>
                      </div>
                      <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: 4 }}>
                        Total: {hs.complaint_count} · Active: {hs.unresolved_count} · Approx. Grid: {hs.approx_latitude}, {hs.approx_longitude}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* Smart Priority Rankings + Recurring Intelligence */}
          <section className="grid-2" style={{ marginBottom: 24 }}>
            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
                <Cpu size={18} color="var(--accent-teal)" />
                <span>{t("intel_priority_rankings")}</span>
              </h2>
              {priorities.length === 0 ? (
                <div className="alert-banner">{t("intel_no_active_priorities")}</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {priorities.map((p, idx) => (
                    <div key={idx} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <strong>{p.category}</strong>
                        <div style={{ display: "flex", gap: 6 }}>
                          <SeverityBadge severity={p.severity} />
                          <StatusBadge status={p.status} />
                          <span className="badge badge-progress">{p.score}/100</span>
                        </div>
                      </div>
                      <div style={{ fontSize: "0.78rem", color: "var(--accent-cyan)", marginTop: 4 }}>
                        {p.priority_tier}
                      </div>
                      <ul style={{ margin: "6px 0 0 18px", fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                        {(p.explainable_factors || []).map((f, i) => (
                          <li key={i}>{f}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 12 }}>{t("intel_recurring_title")}</h2>
              <div className="grid-2" style={{ gap: 10, marginBottom: 14 }}>
                <div className="glass-card" style={{ padding: 10, borderRadius: 12 }}>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>Confirmed Duplicates</div>
                  <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>{recurring.confirmed_duplicates ?? 0}</div>
                </div>
                <div className="glass-card" style={{ padding: 10, borderRadius: 12 }}>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>Suspected / Linked</div>
                  <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>{recurring.suspected_duplicates ?? 0}</div>
                </div>
                <div className="glass-card" style={{ padding: 10, borderRadius: 12 }}>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>Reopened Repairs</div>
                  <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>{recurring.reopened_count ?? 0}</div>
                </div>
                <div className="glass-card" style={{ padding: 10, borderRadius: 12 }}>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>Duplicate Chains</div>
                  <div style={{ fontSize: "1.25rem", fontWeight: 700 }}>{recurring.duplicate_clusters_count ?? 0}</div>
                </div>
              </div>

              {(recurring.recurring_categories || []).length === 0 ? (
                <div className="alert-banner">No category trends yet.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {recurring.recurring_categories.map((rc) => (
                    <div key={rc.category} style={{ display: "flex", justifyContent: "space-between", padding: "8px 12px", borderRadius: 10, background: "var(--input-bg)", fontSize: "0.84rem" }}>
                      <span>{rc.category}</span>
                      <span>Total: {rc.total} · Dups: {rc.duplicates} · Reopened: {rc.reopened}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* Department Benchmarks + Predictive Maintenance */}
          <section className="grid-2">
            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 12 }}>{t("intel_dept_perf_title")}</h2>
              {depts.length === 0 ? (
                <div className="alert-banner">No department data available.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {depts.map((d) => (
                    <div key={d.department_name} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <strong>{d.department_name}</strong>
                        <span className="badge badge-progress">
                          {d.resolution_rate_pct !== null ? `${d.resolution_rate_pct}% resolved` : "No resolved data"}
                        </span>
                      </div>
                      <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: 4 }}>
                        Active: {d.active_workload} · Resolved: {d.resolved_count} · Backlog (&gt;72h): {d.backlog_over_72h}
                      </div>
                      <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 3 }}>
                        Avg Assign: {d.avg_assignment_hours !== null ? `${d.avg_assignment_hours}h` : t("intel_insufficient_ts")} ·
                        Avg Resolve: {d.avg_resolution_hours !== null ? `${d.avg_resolution_hours}h` : t("intel_insufficient_ts")}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 8, display: "flex", alignItems: "center", gap: 8 }}>
                <TrendingUp size={18} color="#14B8A6" />
                <span>{t("intel_predictive_title")}</span>
              </h2>
              <p style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginBottom: 12 }}>
                {maintenance.disclaimer}
              </p>
              {advisories.length === 0 ? (
                <div className="alert-banner">{t("intel_no_predictive")}</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {advisories.map((adv, idx) => (
                    <div key={idx} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <strong>{adv.category}</strong>
                        <span className="badge badge-verify">Trend Advisory</span>
                      </div>
                      <div style={{ fontSize: "0.83rem", color: "var(--text-secondary)", marginTop: 4 }}>
                        {adv.recommendation}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        </>
      )}
    </Layout>
  );
}
