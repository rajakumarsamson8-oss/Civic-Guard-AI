import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Camera, RefreshCw, Sparkles } from "lucide-react";
import { SeverityBadge } from "../components/Badges";
import Layout from "../components/Layout";
import { CATEGORY_OPTIONS, useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";
import { complaintService } from "../services/complaintService";

export default function AiDetectionPage() {
  const { lang, t } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [status, setStatus] = useState(null);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  // Editable advisory fields before passing to Report form
  const [editTitle, setEditTitle] = useState("");
  const [editCategory, setEditCategory] = useState(CATEGORY_OPTIONS[0].value);
  const [editDesc, setEditDesc] = useState("");

  const loadStatus = () => {
    complaintService.getAiStatus().then(setStatus).catch(() => {});
  };

  useEffect(() => {
    loadStatus();
  }, []);

  const handleFile = (f) => {
    if (!f) return;
    setFile(f);
    const reader = new FileReader();
    reader.onload = (e) => setPreview(e.target.result || "");
    reader.readAsDataURL(f);
  };

  const handleAnalyze = async () => {
    if (!file) {
      showToast(t("aid_upload_first"), "warning");
      return;
    }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("photo", file);
      fd.append("description", notes.trim());
      fd.append("language", lang);
      const data = await complaintService.inspectIssue(fd);
      setResult(data);
      const imgRes = data.image_analysis || {};
      if (imgRes.analyzed) {
        setEditTitle(imgRes.detected_issue || "");
        setEditCategory(imgRes.suggested_category || CATEGORY_OPTIONS[0].value);
        setEditDesc(imgRes.description || "");
      }
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setBusy(false);
    }
  };

  const handleUseInReport = () => {
    if (!result?.image_analysis) return;
    sessionStorage.setItem(
      "cg_ai_prefill",
      JSON.stringify({
        detected_issue: editTitle.trim() || result.image_analysis.detected_issue,
        suggested_category: editCategory || result.image_analysis.suggested_category,
        description: editDesc.trim() || result.image_analysis.description,
        raw: result,
      })
    );
    navigate("/report");
  };

  const img = result?.image_analysis;
  const sev = result?.severity_analysis;

  return (
    <Layout title={t("nav_ai_detection")}>
      <div style={{ marginBottom: 20 }}>
        <h1 className="gradient-heading page-title">{t("aid_title")}</h1>
        <p className="page-subtitle">{t("aid_sub")}</p>
      </div>

      {status && (
        <div
          className={`alert-banner ai-status-banner ${status.model_available || status.reachable ? "" : "warning"}`}
        >
          <span style={{ minWidth: 0, flex: "1 1 auto" }}>
            <strong>{status.model_available || status.reachable ? t("aid_service_ready") : t("aid_offline")}:</strong>{" "}
            {status.model_available || status.reachable ? t("aid_service_ok_note") : t("aid_service_offline")}
          </span>
          <button type="button" className="btn btn-glass btn-sm" style={{ flexShrink: 0 }} onClick={loadStatus}>
            <RefreshCw size={14} />
            <span>{t("intel_refresh")}</span>
          </button>
        </div>
      )}

      <div className="grid-2">
        <div className="glass-card">
          <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("aid_upload_heading")}</h2>
          <label
            className="upload-dropzone"
            tabIndex={0}
            aria-label={t("rep_dropzone_title")}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                e.currentTarget.querySelector("input[type='file']")?.click();
              }
            }}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (e.dataTransfer.files?.[0]) handleFile(e.dataTransfer.files[0]);
            }}
          >
            <input type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => handleFile(e.target.files?.[0])} />
            <Camera size={24} style={{ marginBottom: 6, color: "var(--accent-cyan)" }} />
            <div style={{ fontWeight: 600 }}>{t("rep_dropzone_title")}</div>
          </label>
          {preview && (
            <img src={preview} alt={t("aid_upload_heading")} style={{ width: "100%", maxHeight: 250, objectFit: "cover", borderRadius: 14, marginTop: 14 }} />
          )}
          <div className="form-group" style={{ marginTop: 16 }}>
            <label className="form-label" htmlFor="aidNotes">{t("aid_notes_label")}</label>
            <textarea id="aidNotes" className="form-textarea" style={{ minHeight: 80 }} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder={t("aid_notes_ph")} />
          </div>
          <button type="button" className="btn btn-primary" style={{ width: "100%" }} onClick={handleAnalyze} disabled={busy}>
            <Sparkles size={16} />
            <span>{busy ? t("rep_analyzing") : t("aid_analyze_btn")}</span>
          </button>
        </div>

        <div className="glass-card">
          <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("aid_output_heading")}</h2>
          {busy && <div className="ai-scanning-bar" style={{ marginBottom: 14 }} aria-hidden="true" />}
          {!result ? (
            <div className="alert-banner">{t("aid_empty")}</div>
          ) : !img?.analyzed ? (
            <div className="alert-banner warning">
              <div>
                <strong>{t("aid_unavailable")}:</strong> {img?.message}
                {sev && (
                  <div style={{ marginTop: 10 }}>
                    {t("aid_rule_sev")}: <SeverityBadge severity={sev.severity} /> — {sev.reason}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="glass-card" style={{ padding: 12, borderRadius: 12, background: "var(--input-bg)" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 8 }}>
                  <strong style={{ color: "var(--accent-cyan)", fontSize: "0.88rem" }}>{t("aid_detected_summary")}</strong>
                  <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                    {sev && <SeverityBadge severity={sev.severity} />}
                    {typeof img.confidence === "number" && (
                      <span className="badge badge-progress">{t("rep_confidence")}: {Math.round(img.confidence * 100)}%</span>
                    )}
                  </div>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 5, fontSize: "0.85rem" }}>
                  <div><strong>{t("rep_detected")}:</strong> {img.detected_issue}</div>
                  <div>
                    <strong>{t("aid_sugg_cat")}:</strong>{" "}
                    {(() => {
                      const opt = CATEGORY_OPTIONS.find((o) => o.value === img.suggested_category);
                      return opt ? (lang === "ta" ? opt.labelTa : opt.labelEn) : img.suggested_category;
                    })()}
                  </div>
                  {img.description && (
                    <div><strong>{t("aid_explanation_label")}:</strong> {img.description}</div>
                  )}
                  <div><strong>{t("rep_rec_dept")}:</strong> {img.recommended_department}</div>
                  {img.recommended_action && (
                    <div style={{ color: "var(--accent-teal)" }}><strong>{t("rep_rec_action")}:</strong> {img.recommended_action}</div>
                  )}
                </div>
              </div>

              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                <strong>{t("aid_detected_edit")}</strong>
              </div>

              <div className="form-group" style={{ marginBottom: 4 }}>
                <label className="form-label">{t("aid_issue_title")}</label>
                <input className="form-control" type="text" value={editTitle} onChange={(e) => setEditTitle(e.target.value)} />
              </div>

              <div className="form-group" style={{ marginBottom: 4 }}>
                <label className="form-label">{t("aid_sugg_cat")}</label>
                <select className="form-select" value={editCategory} onChange={(e) => setEditCategory(e.target.value)}>
                  {CATEGORY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {lang === "ta" ? opt.labelTa : opt.labelEn}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group" style={{ marginBottom: 4 }}>
                <label className="form-label">{t("aid_ai_desc")}</label>
                <textarea className="form-textarea" style={{ minHeight: 78 }} value={editDesc} onChange={(e) => setEditDesc(e.target.value)} />
              </div>

              <div><strong>{t("rep_rec_dept")}:</strong> {img.recommended_department}</div>
              <div style={{ color: "var(--accent-teal)" }}><strong>{t("rep_rec_action")}:</strong> {img.recommended_action}</div>

              {sev && (
                <div className="glass-card" style={{ padding: 12, borderRadius: 12 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <SeverityBadge severity={sev.severity} />
                    <span style={{ fontSize: "0.82rem", color: "var(--accent-cyan)" }}>{sev.suggested_priority}</span>
                  </div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: 4 }}>{sev.reason}</div>
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 4 }}>
                    {sev.recommended_response} {t("aid_advisory_gate")}
                  </div>
                </div>
              )}

              <button type="button" className="btn btn-success" onClick={handleUseInReport}>
                {t("aid_use_in_report")}
              </button>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}
