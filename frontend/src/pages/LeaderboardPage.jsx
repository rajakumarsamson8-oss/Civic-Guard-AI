import React, { useCallback, useEffect, useState } from "react";
import { Award, CheckCircle2, FileText, RefreshCw, ShieldCheck, Trophy } from "lucide-react";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

export default function LeaderboardPage() {
  const { isAuthenticated } = useAuth();
  const { t } = useLanguage();

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadLeaderboard = useCallback(() => {
    setLoading(true);
    setError("");
    apiRequest("/api/leaderboard/data")
      .then((res) => setData(res))
      .catch((err) => setError(err.message || "Unable to load leaderboard data."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadLeaderboard();
  }, [loadLeaderboard]);

  const myPts = data?.my_points ?? 0;
  const myRank = data?.my_rank;
  const contrib = data?.my_contributions;
  const milestone = data?.next_milestone;
  const targetPts = milestone?.target_points || 150;
  const pct = Math.min(100, Math.round((myPts / targetPts) * 100));

  return (
    <Layout title={t("nav_leaderboard")}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", flexWrap: "wrap", gap: 14, marginBottom: 20 }}>
        <div>
          <h1 className="gradient-heading page-title">{t("lb_title")}</h1>
          <p className="page-subtitle">{t("lb_subtitle")}</p>
        </div>
        <button type="button" className="btn btn-glass btn-sm" onClick={loadLeaderboard} disabled={loading}>
          <RefreshCw size={14} />
          <span>{t("intel_refresh")}</span>
        </button>
      </div>

      {loading ? (
        <div className="glass-card">{t("lb_loading")}</div>
      ) : error ? (
        <div className="glass-card">
          <div className="alert-banner error" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
            <span>{error}</span>
            <button type="button" className="btn btn-glass btn-sm" onClick={loadLeaderboard}>
              {t("intel_error_retry")}
            </button>
          </div>
        </div>
      ) : (
        <>
          <section className="grid-stats grid-stats-4" style={{ marginBottom: 24 }}>
            <div className="glass-card stat-card">
              <div className="stat-top">
                <span className="stat-label">{t("lb_my_points")}</span>
                <div className="stat-icon"><Award size={18} /></div>
              </div>
              <div className="stat-value gradient-heading">{myPts}</div>
              <div className="progress-track" style={{ marginTop: 6 }}>
                <div className="progress-fill" style={{ width: `${pct}%` }} />
              </div>
              <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)", marginTop: 4 }}>
                {milestone ? `${t("lb_next_badge")}: ${milestone.badge} (${myPts} / ${milestone.target_points})` : t("lb_max_badge")}
              </div>
            </div>

            <div className="glass-card stat-card">
              <div className="stat-top">
                <span className="stat-label">{t("lb_my_rank")}</span>
                <div className="stat-icon" style={{ color: "var(--accent-cyan)" }}><Trophy size={18} /></div>
              </div>
              <div className="stat-value">{myRank ? `#${myRank}` : t("lb_unranked")}</div>
              <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                {contrib ? `${contrib.valid_reports} ${t("lb_valid_reports")}` : ""}
              </div>
            </div>

            <div className="glass-card stat-card">
              <div className="stat-top">
                <span className="stat-label">{t("lb_resolved_reports")}</span>
                <div className="stat-icon" style={{ color: "var(--status-success)" }}><CheckCircle2 size={18} /></div>
              </div>
              <div className="stat-value">{contrib ? contrib.resolved_complaints : 0}</div>
              <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                {contrib ? `${contrib.verifications_submitted} ${t("lb_verifications")}` : ""}
              </div>
            </div>

            <div className="glass-card stat-card">
              <div className="stat-top">
                <span className="stat-label">{t("lb_rules_title")}</span>
                <div className="stat-icon" style={{ color: "var(--accent-teal)" }}><ShieldCheck size={18} /></div>
              </div>
              <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 3 }}>
                <span>{t("lb_rule_1")}</span>
                <span>{t("lb_rule_2")}</span>
                <span>{t("lb_rule_3")}</span>
              </div>
              <div style={{ fontSize: "0.72rem", color: "var(--text-muted)", marginTop: 4 }}>{t("lb_antifraud_note")}</div>
            </div>
          </section>

          <div className="glass-card" style={{ marginBottom: 24, padding: 14 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
              <strong style={{ fontSize: "0.95rem", display: "flex", alignItems: "center", gap: 6 }}>
                <FileText size={16} color="#22D3EE" />
                <span>{t("lb_my_badges")}</span>
              </strong>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                {(data?.my_badges || ["New Citizen"]).map((b) => (
                  <span key={b} className="badge badge-verify">{b}</span>
                ))}
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("lb_top_contributors")}</h2>
              <div className="table-wrap">
                <table className="glass-table">
                  <thead>
                    <tr>
                      <th>{t("lb_col_rank")}</th>
                      <th>{t("lb_col_citizen")}</th>
                      <th>{t("lb_col_reports")}</th>
                      <th>{t("lb_col_badges")}</th>
                      <th>{t("lb_col_monthly")}</th>
                      <th>{t("lb_col_total")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(data?.leaderboard || []).length === 0 ? (
                      <tr><td colSpan={6}>{t("lb_empty_board")}</td></tr>
                    ) : (
                      data.leaderboard.map((row) => (
                        <tr key={`${row.rank}-${row.full_name}`}>
                          <td><strong>#{row.rank}</strong></td>
                          <td>{row.full_name}</td>
                          <td>{row.valid_reports ?? 0}</td>
                          <td>
                            {(row.badges || []).slice(0, 2).map((b) => (
                              <span key={b} className="badge badge-progress" style={{ marginRight: 4 }}>{b}</span>
                            ))}
                          </td>
                          <td><strong>{row.monthly_points}</strong></td>
                          <td>{row.total_points}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="glass-card">
              <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("lb_history_title")}</h2>
              {!isAuthenticated ? (
                <div className="alert-banner">{t("lb_signin_history")}</div>
              ) : (data?.transactions || []).length === 0 ? (
                <div className="alert-banner">{t("lb_empty_history")}</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {data.transactions.map((tx) => (
                    <div key={tx.id} className="glass-card" style={{ padding: 12, borderRadius: 12, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                      <div>
                        <div style={{ fontWeight: 600, fontSize: "0.88rem" }}>{tx.reason}</div>
                        <div style={{ fontSize: "0.76rem", color: "var(--text-muted)" }}>
                          {tx.created_at ? new Date(tx.created_at).toLocaleString() : ""}
                        </div>
                      </div>
                      <span className="badge badge-resolved">+{tx.points} pts</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </Layout>
  );
}
