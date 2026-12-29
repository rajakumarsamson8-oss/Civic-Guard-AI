import React, { useCallback, useEffect, useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Cpu,
  Download,
  FileSpreadsheet,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  UserPlus,
  Users,
  X,
  XCircle,
} from "lucide-react";
import AnimatedCounter from "../components/AnimatedCounter";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import ComplaintMiniMap from "../components/ComplaintMiniMap";
import ComplaintTimeline from "../components/ComplaintTimeline";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { CATEGORY_OPTIONS, useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";
import { adminService } from "../services/adminService";
import { resolveApiUrl } from "../services/api";
import { intelligenceService } from "../services/intelligenceService";

export default function AdminDashboardPage() {
  const { user: currentUser } = useAuth();
  const { lang, t } = useLanguage();
  const { showToast } = useToast();

  const [tab, setTab] = useState("complaints"); // complaints | intelligence | analytics | users | audit
  const [dashboard, setDashboard] = useState(null);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);

  // Admin Intelligence state
  const [intelData, setIntelData] = useState(null);
  const [intelLoading, setIntelLoading] = useState(false);
  const [intelError, setIntelError] = useState("");
  const [briefLang, setBriefLang] = useState(lang);
  const [briefBusy, setBriefBusy] = useState(false);
  const [briefResult, setBriefResult] = useState(null);

  // Filters
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [sevFilter, setSevFilter] = useState("");
  const [deptFilter, setDeptFilter] = useState("");

  // Manage Modal state
  const [selected, setSelected] = useState(null);
  const [formDept, setFormDept] = useState("");
  const [formStatus, setFormStatus] = useState("Submitted");
  const [formSevOverride, setFormSevOverride] = useState("");
  const [formOverrideReason, setFormOverrideReason] = useState("");
  const [formDup, setFormDup] = useState("false");
  const [formNotes, setFormNotes] = useState("");
  const [formRejectReason, setFormRejectReason] = useState("");
  const [afterPhotoFile, setAfterPhotoFile] = useState(null);
  const [saving, setSaving] = useState(false);
  const [aiRepairFeedback, setAiRepairFeedback] = useState(null);
  const [approvalNotes, setApprovalNotes] = useState("");

  // Create Admin/User modal
  const [newUserForm, setNewUserForm] = useState({
    full_name: "",
    email: "",
    phone: "",
    password: "",
    role: "admin",
  });
  const [creatingUser, setCreatingUser] = useState(false);

  const loadIntelligence = useCallback(async () => {
    setIntelLoading(true);
    setIntelError("");
    try {
      const res = await intelligenceService.getAdminIntelligence();
      setIntelData(res);
    } catch (err) {
      setIntelError(err.message || "Failed to load admin intelligence.");
    } finally {
      setIntelLoading(false);
    }
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [dashData, usersData] = await Promise.all([
        adminService.getDashboard(),
        adminService.listUsers(),
      ]);
      setDashboard(dashData);
      setUsers(usersData.users || []);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadAll();
    loadIntelligence();
  }, [loadAll, loadIntelligence]);

  const handleGenerateBrief = async () => {
    setBriefBusy(true);
    try {
      const res = await intelligenceService.generateAdminBrief(briefLang);
      setBriefResult(res);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setBriefBusy(false);
    }
  };

  const openManageModal = (c) => {
    setSelected(c);
    setFormDept(c.department_id ? String(c.department_id) : "");
    setFormStatus(c.status === "Resolved" ? "Pending Verification" : c.status);
    setFormSevOverride(c.admin_severity_override || "");
    setFormOverrideReason(c.severity_override_reason || "");
    setFormDup(c.is_duplicate ? "true" : "false");
    setFormNotes(c.admin_notes || "");
    setFormRejectReason(c.rejected_reason || "");
    setAfterPhotoFile(null);
    setAiRepairFeedback(null);
    setApprovalNotes("");
  };

  const handleSaveComplaint = async (e) => {
    e.preventDefault();
    if (!selected) return;
    setSaving(true);
    try {
      const fd = new FormData();
      fd.append("department_id", formDept);
      fd.append("status", formStatus);
      fd.append("severity_override", formSevOverride);
      fd.append("override_reason", formOverrideReason);
      fd.append("is_duplicate", formDup);
      fd.append("admin_notes", formNotes);
      if (formStatus === "Rejected") {
        fd.append("rejected_reason", formRejectReason);
      }
      if (afterPhotoFile) {
        fd.append("after_photo", afterPhotoFile);
      }

      const res = await adminService.updateComplaint(selected.id, fd);
      setSelected(res.complaint);
      if (res.ai_repair_comparison) {
        setAiRepairFeedback(res.ai_repair_comparison);
      }
      showToast("Administrator update saved.", "success");
      await loadAll();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  const handleRepairDecision = async (decision) => {
    if (!selected) return;
    setSaving(true);
    try {
      const res = await adminService.approveRepair(selected.id, decision, approvalNotes);
      setSelected(res.complaint);
      showToast(
        decision === "approved"
          ? "Repair approved and complaint marked Resolved."
          : "Repair flagged incomplete and complaint reopened.",
        decision === "approved" ? "success" : "warning"
      );
      await loadAll();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setCreatingUser(true);
    try {
      await adminService.createUser(newUserForm);
      showToast(`Authorized ${newUserForm.role} account created.`, "success");
      setNewUserForm({ full_name: "", email: "", phone: "", password: "", role: "admin" });
      await loadAll();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setCreatingUser(false);
    }
  };

  const handleToggleUserActive = async (u) => {
    try {
      await adminService.updateUser(u.id, { is_active: !u.is_active });
      showToast(`User ${u.email} ${!u.is_active ? "activated" : "deactivated"}.`, "info");
      await loadAll();
    } catch (err) {
      showToast(err.message, "error");
    }
  };

  const stats = dashboard?.stats || {};
  const departments = dashboard?.departments || [];
  const complaints = dashboard?.complaints || [];
  const deptStats = dashboard?.department_stats || {};
  const categoryCounts = dashboard?.category_counts || {};
  const recentActions = dashboard?.recent_actions || [];

  const filtered = complaints.filter((c) => {
    const q = search.toLowerCase();
    const mQ = !q || `${c.reference_id} ${c.title} ${c.citizen_name || ""} ${c.address || ""}`.toLowerCase().includes(q);
    const mC = !catFilter || c.category === catFilter;
    const mS = !statusFilter || c.status === statusFilter;
    const mSev = !sevFilter || c.effective_severity === sevFilter;
    const mDept = !deptFilter || String(c.department_id || "unassigned") === deptFilter;
    return mQ && mC && mS && mSev && mDept;
  });

  const maxCat = Math.max(1, ...Object.values(categoryCounts));

  return (
    <Layout title={t("nav_admin")}>
      {/* Header + Export Buttons */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14, marginBottom: 20 }}>
        <div style={{ minWidth: 0, flex: "1 1 320px" }}>
          <span className="badge badge-critical" style={{ marginBottom: 8 }}>
            {t("adm_control_centre")}
          </span>
          <h1 className="gradient-heading page-title">{t("nav_admin")}</h1>
          <p className="page-subtitle">{t("adm_subtitle")}</p>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", flexShrink: 0 }}>
          <button
            type="button"
            className="btn btn-glass btn-sm"
            onClick={() => adminService.downloadReport("csv").catch((e) => showToast(e.message, "error"))}
          >
            <FileSpreadsheet size={15} />
            <span>{t("adm_export_csv")}</span>
          </button>
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => adminService.downloadReport("json").catch((e) => showToast(e.message, "error"))}
          >
            <Download size={15} />
            <span>{t("adm_export_json")}</span>
          </button>
        </div>
      </div>

      {/* Admin KPI Cards */}
      <section className="grid-stats grid-stats-5">
        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-label">{t("adm_kpi_total")}</div>
          <div className="stat-value"><AnimatedCounter value={stats.total ?? 0} /></div>
        </div>
        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-label">{t("adm_kpi_pending")}</div>
          <div className="stat-value" style={{ color: "var(--status-warning)" }}><AnimatedCounter value={stats.pending ?? 0} /></div>
        </div>
        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-label">{t("adm_kpi_critical")}</div>
          <div className="stat-value" style={{ color: "var(--sev-critical)" }}><AnimatedCounter value={stats.critical ?? 0} /></div>
        </div>
        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-label">{t("status_pending_verification")}</div>
          <div className="stat-value" style={{ color: "var(--accent-cyan)" }}><AnimatedCounter value={stats.pending_verification ?? 0} /></div>
        </div>
        <div className="glass-card glass-card-hover stat-card">
          <div className="stat-label">{t("adm_kpi_resolved")}</div>
          <div className="stat-value" style={{ color: "var(--status-success)" }}><AnimatedCounter value={stats.resolved ?? 0} /></div>
        </div>
      </section>

      {/* Navigation Tabs */}
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 20 }}>
        <button type="button" className={`btn btn-sm ${tab === "complaints" ? "btn-primary" : "btn-glass"}`} onClick={() => setTab("complaints")}>
          {t("adm_tab_complaints")} ({complaints.length})
        </button>
        <button type="button" className={`btn btn-sm ${tab === "intelligence" ? "btn-primary" : "btn-glass"}`} onClick={() => setTab("intelligence")}>
          <Cpu size={15} />
          <span>{t("adm_tab_intelligence")}</span>
        </button>
        <button type="button" className={`btn btn-sm ${tab === "analytics" ? "btn-primary" : "btn-glass"}`} onClick={() => setTab("analytics")}>
          <BarChart3 size={15} />
          <span>{t("adm_tab_analytics")}</span>
        </button>
        <button type="button" className={`btn btn-sm ${tab === "users" ? "btn-primary" : "btn-glass"}`} onClick={() => setTab("users")}>
          <Users size={15} />
          <span>{t("adm_tab_users")} ({users.length})</span>
        </button>
        <button type="button" className={`btn btn-sm ${tab === "audit" ? "btn-primary" : "btn-glass"}`} onClick={() => setTab("audit")}>
          <ShieldCheck size={15} />
          <span>{t("adm_tab_audit")}</span>
        </button>
      </div>

      {loading ? (
        <div className="glass-card">{t("intel_loading")}</div>
      ) : tab === "complaints" ? (
        <>
          {/* Filters */}
          <section className="glass-card" style={{ marginBottom: 20, padding: 16 }}>
            <div className="admin-filter-grid">
              <input
                className="form-control"
                type="text"
                aria-label={t("adm_search_placeholder")}
                placeholder={t("adm_search_placeholder")}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <select className="form-select" aria-label={t("map_all_categories")} value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
                <option value="">{t("map_all_categories")}</option>
                {CATEGORY_OPTIONS.map((o) => <option key={o.value} value={o.value}>{lang === "ta" ? o.labelTa : o.labelEn}</option>)}
              </select>
              <select className="form-select" aria-label={t("adm_filter_all_status")} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">{t("adm_filter_all_status")}</option>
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
              <select className="form-select" aria-label={t("map_all_severities")} value={sevFilter} onChange={(e) => setSevFilter(e.target.value)}>
                <option value="">{t("map_all_severities")}</option>
                <option value="CRITICAL">{t("sev_critical")}</option>
                <option value="HIGH">{t("sev_high")}</option>
                <option value="MEDIUM">{t("sev_medium")}</option>
                <option value="LOW">{t("sev_low")}</option>
              </select>
              <select className="form-select" aria-label={t("adm_filter_all_depts")} value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)}>
                <option value="">{t("adm_filter_all_depts")}</option>
                <option value="unassigned">{t("adm_unassigned")}</option>
                {departments.map((d) => <option key={d.id} value={String(d.id)}>{d.name}</option>)}
              </select>
            </div>
          </section>

          {/* Complaints Table */}
          <section className="glass-card">
            <div className="table-wrap">
              <table className="glass-table admin-complaints-table">
                <thead>
                  <tr>
                    <th>Ref ID</th>
                    <th>{t("adm_col_complaint")}</th>
                    <th>{t("adm_col_citizen")}</th>
                    <th>{t("adm_col_severity")}</th>
                    <th>{t("adm_col_department")}</th>
                    <th>{t("adm_col_status")}</th>
                    <th>Duplicate</th>
                    <th>{t("adm_col_action")}</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.length === 0 ? (
                    <tr><td colSpan={8}>{t("adm_empty_complaints")}</td></tr>
                  ) : (
                    filtered.map((c) => (
                      <tr key={c.id}>
                        <td style={{ whiteSpace: "nowrap" }}><strong>{c.reference_id}</strong></td>
                        <td style={{ maxWidth: 190 }}>
                          <div style={{ fontWeight: 600 }}>{c.title}</div>
                          <div style={{ fontSize: "0.74rem", color: "var(--text-muted)" }}>
                            {c.category} {c.address ? `· ${c.address}` : ""}
                          </div>
                        </td>
                        <td style={{ maxWidth: 132 }}>
                          <div style={{ whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                            {c.citizen_name || "Citizen"}
                          </div>
                          <div style={{ fontSize: "0.72rem", color: "var(--text-muted)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                            {c.citizen_email}
                          </div>
                        </td>
                        <td>
                          <SeverityBadge severity={c.effective_severity} />
                          {c.admin_severity_override && (
                            <div style={{ fontSize: "0.72rem", color: "var(--accent-cyan)", marginTop: 3 }}>
                              {t("adm_overridden_from")} {c.ai_severity || "N/A"}
                            </div>
                          )}
                        </td>
                        <td style={{ maxWidth: 125 }}>{c.department_name || t("adm_unassigned")}</td>
                        <td><StatusBadge status={c.status} /></td>
                        <td>
                          {c.is_duplicate ? (
                            <span className="badge badge-critical">{t("adm_dup_confirmed")}</span>
                          ) : c.possible_duplicate_of ? (
                            <span className="badge badge-medium">{t("adm_dup_near")} {c.possible_duplicate_of}</span>
                          ) : (
                            t("adm_dup_unique")
                          )}
                        </td>
                        <td>
                          <button type="button" className="btn btn-primary btn-sm" onClick={() => openManageModal(c)}>
                            {t("adm_manage")}
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : tab === "intelligence" ? (
        <section style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          {intelLoading ? (
            <div className="glass-card">{t("intel_loading")}</div>
          ) : intelError ? (
            <div className="glass-card">
              <div className="alert-banner error" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
                <span>{intelError}</span>
                <button type="button" className="btn btn-glass btn-sm" onClick={loadIntelligence}>
                  {t("intel_error_retry")}
                </button>
              </div>
            </div>
          ) : (
            <>
              {/* AI Executive Brief (Non-PII Aggregated Stats Only) */}
              <div className="glass-card" style={{ borderColor: "var(--glass-border-glow)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 12 }}>
                  <div>
                    <span className="badge badge-verify" style={{ marginBottom: 6 }}>{t("intel_advisory_tag")}</span>
                    <h2 style={{ fontSize: "1.12rem", display: "flex", alignItems: "center", gap: 8 }}>
                      <Sparkles size={18} color="#22D3EE" />
                      <span>{t("intel_admin_brief_title")}</span>
                    </h2>
                  </div>
                  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                    <select className="form-select form-control-sm" aria-label="Brief language" style={{ width: "auto", minWidth: 148 }} value={briefLang} onChange={(e) => setBriefLang(e.target.value)}>
                      <option value="en">English</option>
                      <option value="ta">தமிழ் (Tamil)</option>
                    </select>
                    <button type="button" className="btn btn-primary btn-sm" onClick={handleGenerateBrief} disabled={briefBusy}>
                      <Sparkles size={14} />
                      <span>{briefBusy ? t("intel_generating_brief") : t("intel_generate_brief")}</span>
                    </button>
                    <button type="button" className="btn btn-glass btn-sm" onClick={loadIntelligence}>
                      <RefreshCw size={14} />
                    </button>
                  </div>
                </div>
                {briefResult ? (
                  <div className="glass-card" style={{ padding: 14, borderRadius: 12, background: "var(--input-bg)" }}>
                    <div style={{ fontSize: "0.76rem", color: "var(--accent-cyan)", marginBottom: 6 }}>
                      Source: {briefResult.ai_powered ? `Civic AI (${briefResult.model})` : "Deterministic Offline Fallback"} · Language: {briefResult.language?.toUpperCase()} · Advisory Only
                    </div>
                    <pre style={{ whiteSpace: "pre-wrap", fontFamily: "inherit", fontSize: "0.88rem", lineHeight: 1.55, margin: 0 }}>
                      {briefResult.summary}
                    </pre>
                  </div>
                ) : (
                  <div className="alert-banner">
                    {t("adm_ai_brief_prompt")}
                  </div>
                )}
              </div>

              {/* Emergency Alerts + Hotspots */}
              <div className="grid-2">
                <div className="glass-card">
                  <h2 style={{ fontSize: "1.08rem", marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
                    <AlertTriangle size={18} color="#F87171" />
                    <span>{t("adm_emergency_alerts")} ({(intelData?.emergency_alerts || []).length})</span>
                  </h2>
                  {(intelData?.emergency_alerts || []).length === 0 ? (
                    <div className="alert-banner">{t("adm_no_emergency_alerts")}</div>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {intelData.emergency_alerts.map((al) => {
                        const match = complaints.find((x) => x.id === al.complaint_id);
                        return (
                          <div key={al.complaint_id} className="glass-card" style={{ padding: 12, borderRadius: 12, borderColor: "rgba(239,68,68,0.4)" }}>
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                              <strong>{al.reference_id} · {al.title}</strong>
                              <span className="badge badge-critical">{t("adm_col_score")} {al.priority_score}/100</span>
                            </div>
                            <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: 4 }}>
                              {al.category} · {al.address || `${al.latitude?.toFixed(4)}, ${al.longitude?.toFixed(4)}`}
                            </div>
                            {match && (
                              <button type="button" className="btn btn-primary btn-sm" style={{ marginTop: 8 }} onClick={() => openManageModal(match)}>
                                {t("adm_inspect_respond")}
                              </button>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div className="glass-card">
                  <h2 style={{ fontSize: "1.08rem", marginBottom: 12 }}>
                    {t("adm_hotspots")} ({(intelData?.hotspots || []).length})
                  </h2>
                  {(intelData?.hotspots || []).length === 0 ? (
                    <div className="alert-banner">{t("adm_no_hotspots")}</div>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {intelData.hotspots.map((hs) => (
                        <div key={hs.hotspot_id} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                            <strong>{hs.hotspot_id} · {hs.dominant_category}</strong>
                            <span className={`badge ${hs.risk_level === "CRITICAL" ? "badge-critical" : "badge-high"}`}>{hs.risk_level}</span>
                          </div>
                          <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: 4 }}>
                            Reports: {hs.complaint_count} ({hs.unresolved_count} active) · Coords: {hs.center_latitude}, {hs.center_longitude}
                          </div>
                          <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", marginTop: 3 }}>
                            Refs: {(hs.reference_ids || []).join(", ")}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Smart Priority Queue Table */}
              <div className="glass-card">
                <h2 style={{ fontSize: "1.08rem", marginBottom: 12 }}>{t("adm_priority_queue")}</h2>
                <div className="table-wrap">
                  <table className="glass-table admin-complaints-table">
                    <thead>
                      <tr>
                        <th>{t("adm_col_score")}</th>
                        <th>{t("adm_col_complaint")}</th>
                        <th>{t("adm_col_severity")}</th>
                        <th>{t("adm_col_status")}</th>
                        <th>{t("adm_col_factors")}</th>
                        <th>{t("adm_col_action")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(intelData?.smart_priorities || []).length === 0 ? (
                        <tr><td colSpan={6}>{t("adm_no_priority_queue")}</td></tr>
                      ) : (
                        intelData.smart_priorities.map((p) => {
                          const match = complaints.find((x) => x.id === p.complaint_id);
                          return (
                            <tr key={p.complaint_id}>
                              <td>
                                <strong>{p.score}/100</strong>
                                <div style={{ fontSize: "0.72rem", color: "var(--accent-cyan)" }}>{p.priority_tier}</div>
                              </td>
                              <td>
                                <strong>{p.reference_id}</strong>
                                <div style={{ fontSize: "0.82rem" }}>{p.title}</div>
                              </td>
                              <td><SeverityBadge severity={p.severity} /></td>
                              <td><StatusBadge status={p.status} /></td>
                              <td style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                                {(p.explainable_factors || []).join(" · ")}
                              </td>
                              <td>
                                {match && (
                                  <button type="button" className="btn btn-primary btn-sm" onClick={() => openManageModal(match)}>
                                    Manage
                                  </button>
                                )}
                              </td>
                            </tr>
                          );
                        })
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Department SLA/Backlog Analytics & Predictive Maintenance */}
              <div className="grid-2 grid-2-start">
                <div className="glass-card">
                  <h2 style={{ fontSize: "1.08rem", marginBottom: 12 }}>{t("adm_dept_perf")}</h2>
                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    {(intelData?.department_analytics || []).map((d) => (
                      <div key={d.department_name} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 8, flexWrap: "wrap" }}>
                          <strong style={{ flex: "1 1 160px" }}>{d.department_name}</strong>
                          <div style={{ display: "flex", gap: 6, flexShrink: 0, flexWrap: "wrap" }}>
                            {d.bottleneck_flag && <span className="badge badge-critical" style={{ whiteSpace: "nowrap" }}>{t("adm_bottleneck")}</span>}
                            <span className="badge badge-progress" style={{ whiteSpace: "nowrap" }}>
                              {d.resolution_rate_pct !== null ? `${d.resolution_rate_pct}% resolved` : "No resolved data"}
                            </span>
                          </div>
                        </div>
                        <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: 4 }}>
                          Active: {d.active_workload} · Backlog (&gt;72h): {d.backlog_over_72h} · Reopened: {d.reopened_count}
                        </div>
                        <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 3 }}>
                          Avg Assign: {d.avg_assignment_hours !== null ? `${d.avg_assignment_hours}h (n=${d.assignment_sample_size})` : t("intel_insufficient_ts")} ·
                          Avg Resolve: {d.avg_resolution_hours !== null ? `${d.avg_resolution_hours}h (n=${d.resolution_sample_size})` : t("intel_insufficient_ts")}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="glass-card">
                  <h2 style={{ fontSize: "1.08rem", marginBottom: 8 }}>{t("adm_pred_maint")}</h2>
                  <p style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginBottom: 12 }}>
                    {intelData?.predictive_maintenance?.disclaimer}
                  </p>
                  {(intelData?.predictive_maintenance?.advisories || []).length === 0 ? (
                    <div className="alert-banner">{t("adm_no_pred_maint")}</div>
                  ) : (
                    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                      {intelData.predictive_maintenance.advisories.map((adv, idx) => (
                        <div key={idx} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                            <strong>{adv.category}</strong>
                            <span className="badge badge-verify">{adv.signal}</span>
                          </div>
                          <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: 4 }}>
                            {adv.recommendation}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </section>
      ) : tab === "analytics" ? (
        <section className="grid-2">
          <div className="glass-card">
            <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("adm_dept_stats")}</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {Object.entries(deptStats).map(([name, d]) => {
                const rate = d.total > 0 ? Math.round((d.resolved / d.total) * 100) : 0;
                return (
                  <div key={name} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 6, fontSize: "0.86rem", marginBottom: 6 }}>
                      <strong>{name}</strong>
                      <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)", whiteSpace: "nowrap" }}>
                        Total: {d.total} · Pending: {d.pending} · Resolved: {d.resolved} ({rate}%)
                      </span>
                    </div>
                    <div className="progress-track">
                      <div className="progress-fill" style={{ width: `${rate}%`, background: "linear-gradient(90deg,#14B8A6,#10B981)" }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="glass-card">
            <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("adm_cat_breakdown")}</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: 10, marginBottom: 18 }}>
              {Object.entries(categoryCounts).length === 0 ? (
                <div className="alert-banner">{t("dash_no_complaints_yet")}</div>
              ) : (
                Object.entries(categoryCounts).map(([cat, cnt]) => (
                  <div key={cat} className="glass-card" style={{ padding: 10, borderRadius: 12 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.86rem", marginBottom: 6 }}>
                      <span>{cat}</span>
                      <strong>{cnt}</strong>
                    </div>
                    <div className="progress-track">
                      <div className="progress-fill" style={{ width: `${Math.round((cnt / maxCat) * 100)}%` }} />
                    </div>
                  </div>
                ))
              )}
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ display: "flex", justifyContent: "space-between", padding: "8px 12px", borderRadius: 10, background: "var(--input-bg)" }}>
                <span>{t("adm_duplicates")}</span><strong>{stats.possible_duplicates ?? 0}</strong>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", padding: "8px 12px", borderRadius: 10, background: "var(--input-bg)" }}>
                <span>{t("adm_reopened")}</span><strong>{stats.reopened ?? 0}</strong>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", padding: "8px 12px", borderRadius: 10, background: "var(--input-bg)" }}>
                <span>{t("adm_rejected")}</span><strong>{stats.rejected ?? 0}</strong>
              </div>
            </div>
          </div>
        </section>
      ) : tab === "users" ? (
        <section className="admin-users-layout">
          <div className="glass-card">
            <h2 style={{ fontSize: "1.1rem", marginBottom: 12, display: "flex", alignItems: "center", gap: 8 }}>
              <UserPlus size={18} />
              <span>{t("adm_users_create_title")}</span>
            </h2>
            <p style={{ fontSize: "0.84rem", color: "var(--text-secondary)", marginBottom: 14 }}>
              {t("adm_users_create_note")}
            </p>
            <form onSubmit={handleCreateUser}>
              <div className="form-group">
                <label className="form-label" htmlFor="admUserName">{t("prof_full_name")}</label>
                <input id="admUserName" className="form-control" required minLength={2} placeholder="e.g. Municipal Officer" value={newUserForm.full_name} onChange={(e) => setNewUserForm({ ...newUserForm, full_name: e.target.value })} />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="admUserEmail">{t("prof_email")}</label>
                <input id="admUserEmail" className="form-control" type="email" required placeholder="officer@smartcity.gov" value={newUserForm.email} onChange={(e) => setNewUserForm({ ...newUserForm, email: e.target.value })} />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="admUserPhone">{t("prof_phone")}</label>
                <input id="admUserPhone" className="form-control" type="tel" placeholder="+91 98765 43210" value={newUserForm.phone} onChange={(e) => setNewUserForm({ ...newUserForm, phone: e.target.value })} />
              </div>
              <div className="grid-2" style={{ gap: 12 }}>
                <div className="form-group">
                  <label className="form-label" htmlFor="admUserRole">{t("adm_users_role")}</label>
                  <select id="admUserRole" className="form-select" value={newUserForm.role} onChange={(e) => setNewUserForm({ ...newUserForm, role: e.target.value })}>
                    <option value="admin">Administrator</option>
                    <option value="citizen">Citizen</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="admUserPassword">{t("adm_users_password")}</label>
                  <input id="admUserPassword" className="form-control" type="password" required minLength={8} placeholder="••••••••" value={newUserForm.password} onChange={(e) => setNewUserForm({ ...newUserForm, password: e.target.value })} />
                </div>
              </div>
              <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={creatingUser}>
                {creatingUser ? t("adm_users_creating") : t("adm_users_create_btn")}
              </button>
            </form>
          </div>

          <div className="glass-card">
            <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("adm_users_list_title")}</h2>
            <div className="table-wrap">
              <table className="glass-table admin-complaints-table">
                <thead>
                  <tr><th>{t("prof_full_name")}</th><th>{t("prof_email")}</th><th>{t("adm_users_role")}</th><th>{t("adm_col_status")}</th><th>{t("adm_col_action")}</th></tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td><strong>{u.full_name}</strong></td>
                      <td style={{ wordBreak: "break-word" }}>{u.email}</td>
                      <td>
                        <span className={`badge ${u.role === "admin" ? "badge-critical" : "badge-progress"}`}>
                          {u.role}
                        </span>
                      </td>
                      <td>{u.is_active ? t("adm_users_active") : t("adm_users_disabled")}</td>
                      <td>
                        {u.id === currentUser?.id ? (
                          <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>{t("adm_users_current")}</span>
                        ) : (
                          <button type="button" className="btn btn-glass btn-sm" onClick={() => handleToggleUserActive(u)}>
                            {u.is_active ? t("adm_users_deactivate") : t("adm_users_activate")}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      ) : (
        <section className="glass-card">
          <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("adm_audit_title")}</h2>
          {recentActions.length === 0 ? (
            <div className="alert-banner">{t("adm_audit_empty")}</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {recentActions.map((act) => (
                <div key={act.id} className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                    <strong>{act.action_type} · {act.admin_name || `Admin #${act.admin_id}`}</strong>
                    <span style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                      {act.created_at ? new Date(act.created_at).toLocaleString() : ""}
                    </span>
                  </div>
                  <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)", marginTop: 4 }}>{act.details}</div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Manage Complaint Modal */}
      {selected && (
        <div
          className="modal-backdrop open"
          role="dialog"
          aria-modal="true"
          aria-label={selected.reference_id}
          onKeyDown={(e) => e.key === "Escape" && setSelected(null)}
        >
          <div className="glass-card modal-panel">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
              <div>
                <div style={{ fontSize: "0.8rem", color: "var(--accent-cyan)", fontWeight: 700 }}>
                  {selected.reference_id} · {selected.category}
                </div>
                <h2 className="gradient-heading" style={{ fontSize: "1.35rem" }}>{selected.title}</h2>
              </div>
              <button type="button" className="btn btn-glass btn-sm" aria-label={t("adm_close")} onClick={() => setSelected(null)}>
                <X size={16} />
              </button>
            </div>

            {/* Citizen Details & AI Advisory Info */}
            <div className="grid-2" style={{ gap: 14, marginBottom: 14 }}>
              <div className="glass-card" style={{ padding: 14 }}>
                <div style={{ fontSize: "0.82rem", fontWeight: 700, color: "var(--accent-cyan)", marginBottom: 6 }}>
                  {t("adm_modal_citizen_ai")}
                </div>
                <div style={{ fontSize: "0.85rem", display: "flex", flexDirection: "column", gap: 6 }}>
                  <div><strong>{t("adm_col_citizen")}:</strong> {selected.citizen_name} ({selected.citizen_email})</div>
                  <div><strong>{t("label_description")}:</strong> {selected.description}</div>
                  <div><strong>{t("mr_address")}:</strong> {selected.address || `${selected.latitude?.toFixed(5)}, ${selected.longitude?.toFixed(5)}`}</div>
                  <div><strong>{t("adm_modal_ai_sev")}:</strong> {selected.ai_severity || "N/A"} — {selected.ai_severity_reason || ""}</div>
                  <div><strong>{t("adm_modal_ai_vision")}:</strong> {selected.ai_detected_issue || t("adm_not_analyzed")}</div>
                  {selected.ai_analysis?.recommended_action && (
                    <div><strong>{t("adm_modal_ai_action")}:</strong> {selected.ai_analysis.recommended_action}</div>
                  )}
                </div>
              </div>

              <div className="glass-card" style={{ padding: 14 }}>
                <div style={{ fontSize: "0.82rem", fontWeight: 700, color: "var(--accent-cyan)", marginBottom: 6 }}>
                  {t("adm_modal_location")}
                </div>
                <ComplaintMiniMap latitude={selected.latitude} longitude={selected.longitude} title={selected.reference_id} />
              </div>
            </div>

            {/* Before & After Photos */}
            <div className="grid-2" style={{ gap: 14, marginBottom: 14 }}>
              <div className="glass-card" style={{ padding: 12 }}>
                <div style={{ fontSize: "0.8rem", fontWeight: 700, marginBottom: 6 }}>{t("adm_modal_before")}</div>
                {selected.before_image_url ? (
                  <img src={resolveApiUrl(selected.before_image_url)} alt={t("adm_modal_before")} style={{ width: "100%", height: 180, objectFit: "cover", borderRadius: 10 }} />
                ) : (
                  <div className="alert-banner">{t("adm_modal_no_before")}</div>
                )}
              </div>
              <div className="glass-card" style={{ padding: 12, borderColor: "rgba(20,184,166,0.35)" }}>
                <div style={{ fontSize: "0.8rem", fontWeight: 700, color: "var(--accent-teal)", marginBottom: 6 }}>{t("adm_modal_after")}</div>
                {selected.after_image_url ? (
                  <img src={resolveApiUrl(selected.after_image_url)} alt={t("adm_modal_after")} style={{ width: "100%", height: 180, objectFit: "cover", borderRadius: 10 }} />
                ) : (
                  <div className="alert-banner">{t("adm_modal_no_after")}</div>
                )}
              </div>
            </div>

            {/* AI Repair Verification & Human Approval Gate */}
            {(aiRepairFeedback || selected.latest_verification?.ai_repair_summary || selected.after_image_url) && (
              <div className="glass-card" style={{ padding: 14, marginBottom: 14, borderColor: "var(--glass-border-glow)" }}>
                <div style={{ fontSize: "0.82rem", fontWeight: 700, color: "var(--accent-cyan)", marginBottom: 6 }}>
                  {t("adm_modal_repair_gate")}
                </div>
                <div style={{ fontSize: "0.85rem", marginBottom: 10 }}>
                  {aiRepairFeedback?.summary ||
                    selected.latest_verification?.ai_repair_summary ||
                    t("adm_after_pending_note")}
                </div>
                {selected.after_image_url && selected.status !== "Resolved" && (
                  <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
                    <input
                      className="form-control form-control-sm"
                      style={{ flex: "1 1 220px" }}
                      type="text"
                      aria-label={t("adm_repair_note_ph")}
                      placeholder={t("adm_repair_note_ph")}
                      value={approvalNotes}
                      onChange={(e) => setApprovalNotes(e.target.value)}
                    />
                    <button type="button" className="btn btn-success btn-sm" onClick={() => handleRepairDecision("approved")} disabled={saving}>
                      <CheckCircle2 size={15} />
                      <span>{t("adm_approve_resolve")}</span>
                    </button>
                    <button type="button" className="btn btn-danger btn-sm" onClick={() => handleRepairDecision("not_improved")} disabled={saving}>
                      <XCircle size={15} />
                      <span>{t("adm_flag_reopen")}</span>
                    </button>
                  </div>
                )}
              </div>
            )}

            {/* Admin Update Form */}
            <form onSubmit={handleSaveComplaint}>
              <div className="grid-2" style={{ gap: 12 }}>
                <div className="form-group">
                  <label className="form-label" htmlFor="admModalDept">{t("adm_assign_dept")}</label>
                  <select id="admModalDept" className="form-select" aria-label={t("adm_assign_dept")} value={formDept} onChange={(e) => setFormDept(e.target.value)}>
                    <option value="">{t("adm_unassigned")}</option>
                    {departments.map((d) => <option key={d.id} value={String(d.id)}>{d.name}</option>)}
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="admModalStatus">{t("adm_complaint_status")}</label>
                  <select id="admModalStatus" className="form-select" aria-label={t("adm_complaint_status")} value={formStatus} onChange={(e) => setFormStatus(e.target.value)}>
                    <option value="Submitted">{t("status_submitted")}</option>
                    <option value="Pending">{t("stat_my_pending")}</option>
                    <option value="Under Review">{t("status_under_review")}</option>
                    <option value="Assigned">{t("status_assigned")}</option>
                    <option value="In Progress">{t("status_in_progress")}</option>
                    <option value="Pending Verification">{t("adm_pending_ver_req")}</option>
                    <option value="Rejected">{t("status_rejected")}</option>
                    <option value="Reopened">{t("status_reopened")}</option>
                  </select>
                </div>
              </div>

              {formStatus === "Rejected" && (
                <div className="form-group">
                  <label className="form-label" htmlFor="admModalReject" style={{ color: "var(--sev-critical)" }}>
                    <AlertOctagon size={14} style={{ marginRight: 4 }} />
                    {t("adm_rejection_reason")}
                  </label>
                  <input
                    id="admModalReject"
                    className="form-control"
                    type="text"
                    required
                    placeholder={t("adm_rejection_ph")}
                    value={formRejectReason}
                    onChange={(e) => setFormRejectReason(e.target.value)}
                  />
                </div>
              )}

              <div className="grid-2" style={{ gap: 12 }}>
                <div className="form-group">
                  <label className="form-label" htmlFor="admModalSev">{t("adm_sev_override")}</label>
                  <select id="admModalSev" className="form-select" aria-label={t("adm_sev_override")} value={formSevOverride} onChange={(e) => setFormSevOverride(e.target.value)}>
                    <option value="">{t("adm_keep_ai_sev")}</option>
                    <option value="LOW">{t("sev_low")}</option>
                    <option value="MEDIUM">{t("sev_medium")}</option>
                    <option value="HIGH">{t("sev_high")}</option>
                    <option value="CRITICAL">{t("sev_critical")}</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="admModalOverrideReason">{t("adm_override_reason")}</label>
                  <input id="admModalOverrideReason" className="form-control" type="text" placeholder={t("adm_override_ph")} value={formOverrideReason} onChange={(e) => setFormOverrideReason(e.target.value)} />
                </div>
              </div>

              <div className="grid-2" style={{ gap: 12, alignItems: "end" }}>
                <div className="form-group">
                  <label className="form-label" htmlFor="admModalDup">{t("adm_dup_review")}</label>
                  <select id="admModalDup" className="form-select" aria-label={t("adm_dup_review")} value={formDup} onChange={(e) => setFormDup(e.target.value)}>
                    <option value="false">{t("adm_dup_valid")}</option>
                    <option value="true">{t("adm_dup_spam")}</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="admModalAfterPhoto">{t("adm_upload_after")}</label>
                  <input
                    id="admModalAfterPhoto"
                    className="form-control"
                    type="file"
                    aria-label={t("adm_upload_after")}
                    accept="image/png,image/jpeg,image/webp"
                    onChange={(e) => setAfterPhotoFile(e.target.files?.[0] || null)}
                  />
                </div>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="admModalNotes">{t("adm_action_notes")}</label>
                <textarea id="admModalNotes" className="form-textarea" style={{ minHeight: 72 }} value={formNotes} onChange={(e) => setFormNotes(e.target.value)} />
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, flexWrap: "wrap" }}>
                <button type="button" className="btn btn-glass" onClick={() => setSelected(null)}>{t("adm_close")}</button>
                <button type="submit" className="btn btn-primary" disabled={saving}>
                  {saving ? t("prof_saving") : t("adm_save_update")}
                </button>
              </div>
            </form>

            <ComplaintTimeline complaint={selected} />
          </div>
        </div>
      )}
    </Layout>
  );
}
