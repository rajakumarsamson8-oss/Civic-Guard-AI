import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Award, CheckCircle2, Clock, FileText, MapPin, PlusCircle, ShieldCheck } from "lucide-react";
import AnimatedCounter from "../components/AnimatedCounter";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { complaintService, notificationService } from "../services/complaintService";

export default function CitizenDashboardPage() {
  const { isAuthenticated, user, isAdmin } = useAuth();
  const { t } = useLanguage();

  const [summary, setSummary] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      complaintService.getSummary(),
      isAuthenticated ? notificationService.list().catch(() => ({ notifications: [] })) : Promise.resolve({ notifications: [] }),
    ])
      .then(([sumData, notifData]) => {
        setSummary(sumData);
        setNotifications((notifData.notifications || []).slice(0, 4));
      })
      .finally(() => setLoading(false));
  }, [isAuthenticated]);

  const city = summary?.stats || { total: 0, pending: 0, in_progress: 0, resolved: 0 };
  const mine = summary?.my_stats;
  const recent = summary?.recent || [];

  const totalToShow = mine ? mine.total : city.total;
  const pendingToShow = mine ? mine.pending : city.pending + city.in_progress;
  const resolvedToShow = mine ? mine.resolved : city.resolved;
  const pointsToShow = isAuthenticated ? user?.civic_points ?? 0 : 0;

  const resolvedPct = city.total > 0 ? Math.round((city.resolved / city.total) * 100) : 0;
  const circumference = 2 * Math.PI * 48;

  return (
    <Layout title={t("nav_home")}>
      {/* Hero Banner */}
      <section className="glass-card glass-card-hover" style={{ marginBottom: 24 }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 20 }}>
          <div style={{ maxWidth: 680 }}>
            <span className="badge badge-progress" style={{ marginBottom: 10 }}>
              {isAuthenticated ? `${t("common_signed_in")} · ${user?.full_name?.toUpperCase()}` : t("common_platform_badge")}
            </span>
            <h1 className="gradient-heading page-title">{t("welcome_title")}</h1>
            <p className="page-subtitle">{t("welcome_subtitle")}</p>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 20 }}>
              <Link to="/report" className="btn btn-primary">
                <PlusCircle size={16} />
                <span>{t("quick_report")}</span>
              </Link>
              <Link to="/reports" className="btn btn-glass">
                {t("nav_my_reports")}
              </Link>
              <Link to="/map" className="btn btn-glass">
                {t("nav_map")}
              </Link>
              <Link to="/intelligence" className="btn btn-glass">
                {t("nav_intelligence")}
              </Link>
              {isAdmin && (
                <Link to="/admin" className="btn btn-glass" style={{ borderColor: "rgba(239,68,68,0.45)" }}>
                  <ShieldCheck size={16} />
                  <span>{t("nav_admin")}</span>
                </Link>
              )}
            </div>
          </div>

          <div style={{ textAlign: "right" }}>
            <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", textTransform: "uppercase", letterSpacing: "0.08em" }}>
              {t("dash_telemetry")}
            </div>
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 8,
                marginTop: 8,
                padding: "8px 15px",
                borderRadius: 999,
                background: "rgba(16,185,129,0.12)",
                border: "1px solid rgba(16,185,129,0.35)",
              }}
            >
              <span style={{ width: 9, height: 9, borderRadius: "50%", background: "var(--status-success)", boxShadow: "0 0 10px var(--status-success)" }} />
              <span style={{ fontSize: "0.84rem", fontWeight: 600, color: "var(--status-success-fg)" }}>
                {loading ? t("dash_syncing") : t("dash_live_online")}
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Citizen KPI Cards */}
      <section className="grid-stats grid-stats-4">
        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-top">
            <span className="stat-label">{mine ? t("stat_my_total") : t("stat_city_total")}</span>
            <div className="stat-icon"><FileText size={18} /></div>
          </div>
          <div className="stat-value"><AnimatedCounter value={totalToShow} /></div>
        </div>

        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-top">
            <span className="stat-label">{mine ? t("stat_my_pending") : t("stat_city_pending")}</span>
            <div className="stat-icon" style={{ color: "var(--status-warning)", borderColor: "rgba(245,158,11,0.32)" }}>
              <Clock size={18} />
            </div>
          </div>
          <div className="stat-value"><AnimatedCounter value={pendingToShow} /></div>
        </div>

        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-top">
            <span className="stat-label">{mine ? t("stat_my_resolved") : t("stat_city_resolved")}</span>
            <div className="stat-icon" style={{ color: "var(--status-success)", borderColor: "rgba(20,184,166,0.32)" }}>
              <CheckCircle2 size={18} />
            </div>
          </div>
          <div className="stat-value"><AnimatedCounter value={resolvedToShow} /></div>
        </div>

        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-top">
            <span className="stat-label">{t("stat_civic_points")}</span>
            <div className="stat-icon" style={{ color: "var(--accent-teal)", borderColor: "rgba(20,184,166,0.34)" }}>
              <Award size={18} />
            </div>
          </div>
          <div className="stat-value gradient-heading"><AnimatedCounter value={pointsToShow} /></div>
        </div>
      </section>

      {/* City Analytics & Live Map Coordinates */}
      <section className="grid-2" style={{ marginBottom: 24 }}>
        <div className="glass-card glass-card-hover">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 18 }}>
            <h2 style={{ fontSize: "1.15rem" }}>{t("dash_resolution_analytics")}</h2>
            <span className="badge badge-progress">{t("common_live_metrics")}</span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 24, flexWrap: "wrap" }}>
            <div style={{ position: "relative", width: 140, height: 140, flexShrink: 0 }}>
              <svg viewBox="0 0 120 120" width="140" height="140" style={{ transform: "rotate(-90deg)" }}>
                <circle cx="60" cy="60" r="48" fill="none" stroke="rgba(148,163,184,0.14)" strokeWidth="12" />
                <circle
                  cx="60"
                  cy="60"
                  r="48"
                  fill="none"
                  stroke="url(#cgArcGrad)"
                  strokeWidth="12"
                  strokeLinecap="round"
                  strokeDasharray={circumference}
                  strokeDashoffset={circumference - (circumference * resolvedPct) / 100}
                />
                <defs>
                  <linearGradient id="cgArcGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor="#0EA5E9" />
                    <stop offset="55%" stopColor="#22D3EE" />
                    <stop offset="100%" stopColor="#0D9488" />
                  </linearGradient>
                </defs>
              </svg>
              <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center" }}>
                <div style={{ fontSize: "1.45rem", fontWeight: 800 }}><AnimatedCounter value={resolvedPct} suffix="%" /></div>
                <div style={{ fontSize: "0.7rem", color: "var(--text-secondary)", textTransform: "uppercase" }}>{t("dash_resolved_label")}</div>
              </div>
            </div>

            <div style={{ flex: 1, minWidth: 200, display: "flex", flexDirection: "column", gap: 12 }}>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", marginBottom: 4 }}>
                  <span style={{ color: "var(--text-secondary)" }}>{t("dash_submitted_pending")}</span>
                  <strong>{city.pending}</strong>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${city.total ? Math.round((city.pending / city.total) * 100) : 0}%`, background: "linear-gradient(90deg,#F59E0B,#FBBF24)" }} />
                </div>
              </div>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", marginBottom: 4 }}>
                  <span style={{ color: "var(--text-secondary)" }}>{t("dash_in_progress_verify")}</span>
                  <strong>{city.in_progress}</strong>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${city.total ? Math.round((city.in_progress / city.total) * 100) : 0}%` }} />
                </div>
              </div>
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.82rem", marginBottom: 4 }}>
                  <span style={{ color: "var(--text-secondary)" }}>{t("dash_verified_resolved")}</span>
                  <strong>{city.resolved}</strong>
                </div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${resolvedPct}%`, background: "linear-gradient(90deg,#14B8A6,#10B981)" }} />
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="glass-card glass-card-hover">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
            <h2 style={{ fontSize: "1.15rem" }}>{t("nearby_mini_map")}</h2>
            <Link to="/map" className="btn btn-glass btn-sm">{t("common_open_map")}</Link>
          </div>
          {recent.length === 0 ? (
            <div className="alert-banner">{t("dash_no_coords_logged")}</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 220, overflowY: "auto" }}>
              {recent.map((c) => (
                <div
                  key={c.id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: "10px 12px",
                    borderRadius: 12,
                    background: "var(--input-bg)",
                    border: "1px solid var(--glass-border)",
                    gap: 10,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>{c.title}</div>
                    <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 4 }}>
                      <MapPin size={12} />
                      <span>{c.latitude?.toFixed(4)}, {c.longitude?.toFixed(4)}</span>
                    </div>
                  </div>
                  <SeverityBadge severity={c.effective_severity} />
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Recent Activity & Recent Notifications */}
      <section className="grid-2">
        <div className="glass-card">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
            <h2 style={{ fontSize: "1.15rem" }}>{t("recent_activity")}</h2>
            <Link to="/reports" className="btn btn-glass btn-sm">{t("common_my_reports")}</Link>
          </div>
          {recent.length === 0 ? (
            <div className="alert-banner">{t("dash_no_complaints_yet")}</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {recent.map((c) => (
                <div key={c.id} className="glass-card" style={{ padding: 14, borderRadius: 14 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span style={{ fontWeight: 700, fontSize: "0.92rem" }}>
                      {c.reference_id} · {c.title}
                    </span>
                    <div style={{ display: "flex", gap: 6 }}>
                      <SeverityBadge severity={c.effective_severity} />
                      <StatusBadge status={c.status} />
                    </div>
                  </div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: 6 }}>
                    {c.category} · {c.address || `${c.latitude?.toFixed(4)}, ${c.longitude?.toFixed(4)}`}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="glass-card">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
            <h2 style={{ fontSize: "1.15rem" }}>{t("notifications_title")}</h2>
            {!isAuthenticated && (
              <Link to="/login" className="btn btn-primary btn-sm">{t("common_signin")}</Link>
            )}
          </div>
          {!isAuthenticated ? (
            <div className="alert-banner">{t("dash_signin_prompt")}</div>
          ) : notifications.length === 0 ? (
            <div className="alert-banner">{t("no_notifications")}</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {notifications.map((n) => (
                <Link
                  key={n.id}
                  to={isAdmin ? "/admin" : "/reports"}
                  onClick={() => {
                    if (!n.is_read) {
                      notificationService.markRead(n.id).catch(() => {});
                      setNotifications((prev) => prev.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)));
                    }
                  }}
                  className="glass-card glass-card-hover"
                  style={{
                    padding: 12,
                    borderRadius: 12,
                    background: n.is_read ? undefined : "rgba(34, 211, 238, 0.08)",
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: "0.88rem" }}>{n.title}</div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: 3 }}>{n.message}</div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </section>
    </Layout>
  );
}
