import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Camera, CheckCircle2, Crosshair, Search, Sparkles } from "lucide-react";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import Layout from "../components/Layout";
import LocationPickerMap from "../components/LocationPickerMap";
import VoiceAssistantInput from "../components/VoiceAssistantInput";
import { useAuth } from "../context/AuthContext";
import { CATEGORY_OPTIONS, useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";
import { complaintService } from "../services/complaintService";

export default function ReportComplaintPage() {
  const { isAuthenticated } = useAuth();
  const { lang, t } = useLanguage();
  const { showToast } = useToast();

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState(CATEGORY_OPTIONS[0].value);
  const [description, setDescription] = useState("");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [address, setAddress] = useState("");
  const [geocodeMsg, setGeocodeMsg] = useState("");

  const [photoFile, setPhotoFile] = useState(null);
  const [photoPreview, setPhotoPreview] = useState("");

  const [aiBusy, setAiBusy] = useState(false);
  const [aiResult, setAiResult] = useState(null);

  const [dupResult, setDupResult] = useState(null);
  const [forceSubmit, setForceSubmit] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [submittedComplaint, setSubmittedComplaint] = useState(null);
  const [pointsAwarded, setPointsAwarded] = useState(0);

  useEffect(() => {
    try {
      const prefill = sessionStorage.getItem("cg_ai_prefill");
      if (prefill) {
        const parsed = JSON.parse(prefill);
        sessionStorage.removeItem("cg_ai_prefill");
        if (parsed.suggested_category) setCategory(parsed.suggested_category);
        if (parsed.description) setDescription(parsed.description);
        if (parsed.detected_issue) setTitle(parsed.detected_issue);
        if (parsed.raw) setAiResult(parsed.raw);
        showToast("Loaded AI analysis suggestions. Review and attach photo + GPS.", "info");
      }
    } catch {
      // ignore invalid session prefill
    }
  }, [showToast]);

  const handlePhotoChange = (file) => {
    if (!file) return;
    setPhotoFile(file);
    const reader = new FileReader();
    reader.onload = (ev) => setPhotoPreview(ev.target.result || "");
    reader.readAsDataURL(file);
  };

  const handleReverseGeocode = async (lat, lng) => {
    setGeocodeMsg("Resolving address via OpenStreetMap...");
    try {
      const data = await complaintService.reverseGeocode(lat, lng, lang);
      if (data.address) {
        setAddress(data.address);
        setGeocodeMsg("Address resolved via OpenStreetMap.");
      } else {
        setGeocodeMsg(data.message || "Enter landmark/address manually.");
      }
    } catch {
      setGeocodeMsg("Reverse geocoding unavailable; enter address manually.");
    }
  };

  const handleDetectGps = () => {
    if (!navigator.geolocation) {
      showToast(t("rep_toast_gps_unsupported"), "warning");
      return;
    }
    showToast(t("rep_toast_gps_req"), "info");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = Number(pos.coords.latitude.toFixed(6));
        const lng = Number(pos.coords.longitude.toFixed(6));
        setLatitude(String(lat));
        setLongitude(String(lng));
        handleReverseGeocode(lat, lng);
        showToast(t("rep_toast_gps_ok"), "success");
      },
      () => {
        showToast(t("rep_toast_gps_err"), "warning");
      },
      { enableHighAccuracy: true, timeout: 12000 }
    );
  };

  const handleMapSelect = (lat, lng) => {
    setLatitude(String(lat));
    setLongitude(String(lng));
    handleReverseGeocode(lat, lng);
  };

  const handleAnalyzeAi = async () => {
    if (!photoFile && !description.trim()) {
      showToast(t("rep_toast_ai_first"), "warning");
      return;
    }
    setAiBusy(true);
    try {
      const fd = new FormData();
      if (photoFile) fd.append("photo", photoFile);
      fd.append("description", description.trim());
      fd.append("category", category);
      fd.append("language", lang);
      if (latitude && longitude) {
        fd.append("latitude", latitude);
        fd.append("longitude", longitude);
      }

      const data = await complaintService.inspectIssue(fd);
      setAiResult(data);
      if (data.duplicate_check?.duplicates?.length > 0) {
        setDupResult(data.duplicate_check);
        setForceSubmit(true);
      }

      const imgRes = data.image_analysis || {};
      if (imgRes.analyzed) {
        if (imgRes.suggested_category) setCategory(imgRes.suggested_category);
        if (imgRes.detected_issue && !title.trim()) setTitle(imgRes.detected_issue);
        if (imgRes.description && !description.trim()) setDescription(imgRes.description);
        showToast(t("rep_toast_ai_ok"), "success");
      } else {
        showToast(t("rep_toast_ai_offline"), "warning");
      }
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setAiBusy(false);
    }
  };

  const handleCheckDuplicates = async () => {
    const lat = parseFloat(latitude);
    const lng = parseFloat(longitude);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) {
      showToast(t("rep_toast_dup_coords"), "warning");
      return;
    }
    try {
      const res = await complaintService.checkDuplicates({
        category,
        description,
        latitude: lat,
        longitude: lng,
      });
      setDupResult(res);
      if (res.duplicates && res.duplicates.length > 0) {
        setForceSubmit(true);
        showToast(t("rep_toast_dup_found"), "warning");
      } else {
        showToast(t("rep_toast_no_dup"), "success");
      }
    } catch (err) {
      showToast(err.message, "error");
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!isAuthenticated) {
      showToast(t("rep_signin_body"), "warning");
      return;
    }
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("title", title.trim());
      fd.append("category", category);
      fd.append("description", description.trim());
      fd.append("latitude", latitude);
      fd.append("longitude", longitude);
      fd.append("address", address.trim());
      fd.append("force_submit", forceSubmit ? "true" : "false");
      if (photoFile) fd.append("photo", photoFile);
      if (aiResult) fd.append("ai_analysis_json", JSON.stringify(aiResult));

      const data = await complaintService.createComplaint(fd);
      setSubmittedComplaint(data.complaint);
      setPointsAwarded(data.points_awarded || 0);
      showToast(t("rep_toast_submit_ok"), "success");
    } catch (err) {
      if (err.status === 409 && err.payload?.possible_duplicates) {
        setDupResult({
          duplicates: err.payload.possible_duplicates,
          warning_message: err.payload.warning_message,
        });
        setForceSubmit(true);
        showToast("Possible duplicate nearby. Click Submit again to proceed if this is a separate issue.", "warning");
      } else {
        showToast(err.message, "error");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const imgAnalysis = aiResult?.image_analysis;
  const sevAnalysis = aiResult?.severity_analysis;

  return (
    <Layout title={t("nav_report")}>
      <div style={{ marginBottom: 20 }}>
        <h1 className="gradient-heading page-title">{t("report_title")}</h1>
        <p className="page-subtitle">{t("report_subtitle")}</p>
      </div>

      {!isAuthenticated && (
        <div className="alert-banner warning" style={{ marginBottom: 20 }}>
          <span>
            <strong>{t("rep_signin_req")}</strong> {t("rep_signin_body")}{" "}
            <Link to="/login" style={{ color: "var(--accent-cyan)", textDecoration: "underline", margin: "0 4px" }}>
              {t("common_signin")}
            </Link>{" "}
            ·{" "}
            <Link to="/register" style={{ color: "var(--accent-cyan)", textDecoration: "underline", margin: "0 4px" }}>
              {t("nav_register")}
            </Link>
          </span>
        </div>
      )}

      <form className="grid-2" onSubmit={handleSubmit}>
        {/* Left Column */}
        <div className="glass-card">
          <h2 style={{ fontSize: "1.1rem", marginBottom: 16 }}>{t("rep_step1")}</h2>

          <div className="form-group">
            <label className="form-label">{t("label_photo")}</label>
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
                if (e.dataTransfer.files?.[0]) handlePhotoChange(e.dataTransfer.files[0]);
              }}
            >
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                hidden
                onChange={(e) => handlePhotoChange(e.target.files?.[0])}
              />
              <Camera size={24} style={{ marginBottom: 6, color: "var(--accent-cyan)" }} />
              <div style={{ fontWeight: 600, marginBottom: 4 }}>
                {t("rep_dropzone_title")}
              </div>
              <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                {t("rep_dropzone_note")}
              </div>
            </label>
            {photoPreview && (
              <img
                src={photoPreview}
                alt={t("ver_before")}
                style={{
                  marginTop: 12,
                  maxHeight: 220,
                  width: "100%",
                  objectFit: "cover",
                  borderRadius: 14,
                  border: "1px solid var(--glass-border)",
                }}
              />
            )}
          </div>

          <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", marginBottom: 14 }}>
            <button type="button" className="btn btn-primary btn-sm" onClick={handleAnalyzeAi} disabled={aiBusy}>
              <Sparkles size={15} />
              <span>{aiBusy ? t("rep_analyzing") : t("btn_analyze_ai")}</span>
            </button>
          </div>

          {aiResult && (
            <div className="glass-card" style={{ padding: 14, marginBottom: 16, borderColor: "var(--glass-border-glow)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <strong style={{ color: "var(--accent-cyan)", fontSize: "0.9rem" }}>
                  {t("rep_ai_output")}
                </strong>
                {typeof imgAnalysis?.confidence === "number" && (
                  <span className="badge badge-progress">{t("rep_confidence")}: {Math.round(imgAnalysis.confidence * 100)}%</span>
                )}
              </div>
              {imgAnalysis?.analyzed ? (
                <div style={{ fontSize: "0.86rem" }}>
                  <div><strong>{t("rep_detected")}:</strong> {imgAnalysis.detected_issue}</div>
                  {imgAnalysis.suggested_category && (
                    <div style={{ marginTop: 3 }}>
                      <strong>{t("aid_sugg_cat")}:</strong>{" "}
                      {(() => {
                        const opt = CATEGORY_OPTIONS.find((o) => o.value === imgAnalysis.suggested_category);
                        return opt ? (lang === "ta" ? opt.labelTa : opt.labelEn) : imgAnalysis.suggested_category;
                      })()}
                    </div>
                  )}
                  <div style={{ color: "var(--text-secondary)", marginTop: 4 }}>{imgAnalysis.description}</div>
                  {imgAnalysis.recommended_department && (
                    <div style={{ color: "var(--accent-cyan)", marginTop: 4 }}>
                      <strong>{t("rep_rec_dept")}:</strong> {imgAnalysis.recommended_department}
                    </div>
                  )}
                  <div style={{ color: "var(--accent-teal)", marginTop: 4 }}>
                    <strong>{t("rep_rec_action")}:</strong> {imgAnalysis.recommended_action}
                  </div>
                </div>
              ) : (
                <div className="alert-banner warning" style={{ fontSize: "0.84rem", marginBottom: 8 }}>
                  {imgAnalysis?.message || t("rep_ai_offline")}
                </div>
              )}

              {sevAnalysis && (
                <div style={{ marginTop: 10, paddingTop: 8, borderTop: "1px solid var(--glass-border)" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span style={{ fontSize: "0.84rem" }}>{t("rep_adv_sev")}:</span>
                    <SeverityBadge severity={sevAnalysis.severity} />
                    <span style={{ fontSize: "0.8rem", color: "var(--text-secondary)" }}>
                      {sevAnalysis.suggested_priority}
                    </span>
                  </div>
                  <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginTop: 4 }}>
                    {sevAnalysis.reason}
                  </div>
                </div>
              )}
              <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", marginTop: 6 }}>{t("ai_disclaimer")}</div>
            </div>
          )}

          <div className="form-group">
            <label className="form-label" htmlFor="complaintTitle">{t("label_title")}</label>
            <input
              id="complaintTitle"
              className="form-control"
              type="text"
              required
              minLength={4}
              maxLength={180}
              placeholder={t("rep_title_ph")}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="complaintCategory">{t("label_category")}</label>
            <select
              id="complaintCategory"
              className="form-select"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              {CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {lang === "ta" ? opt.labelTa : opt.labelEn}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="complaintDescription">{t("label_description")}</label>
            <VoiceAssistantInput
              onAppendText={(spoken) =>
                setDescription((prev) => (prev.trim() ? `${prev.trim()} ${spoken}` : spoken))
              }
            />
            <textarea
              id="complaintDescription"
              className="form-textarea"
              required
              minLength={10}
              placeholder={t("rep_desc_ph")}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
        </div>

        {/* Right Column */}
        <div className="glass-card">
          <h2 style={{ fontSize: "1.1rem", marginBottom: 16 }}>{t("rep_step2")}</h2>

          <div className="alert-banner" style={{ marginBottom: 14 }}>
            <span>{t("gps_permission_note")}</span>
          </div>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 14 }}>
            <button type="button" className="btn btn-glass btn-sm" onClick={handleDetectGps}>
              <Crosshair size={15} />
              <span>{t("btn_detect_gps")}</span>
            </button>
          </div>

          <div className="grid-2" style={{ gap: 12 }}>
            <div className="form-group">
              <label className="form-label" htmlFor="latInput">{t("rep_lat")}</label>
              <input
                id="latInput"
                className="form-control"
                type="number"
                step="any"
                required
                placeholder="e.g. 13.0827"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="lngInput">{t("rep_lng")}</label>
              <input
                id="lngInput"
                className="form-control"
                type="number"
                step="any"
                required
                placeholder="e.g. 80.2707"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
              />
            </div>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="addressInput">{t("rep_addr_label")}</label>
            <input
              id="addressInput"
              className="form-control"
              type="text"
              placeholder={t("rep_addr_ph")}
              value={address}
              onChange={(e) => setAddress(e.target.value)}
            />
            {geocodeMsg && <div style={{ fontSize: "0.78rem", color: "var(--text-muted)", marginTop: 4 }}>{geocodeMsg}</div>}
          </div>

          <div style={{ marginBottom: 16 }}>
            <LocationPickerMap
              latitude={latitude}
              longitude={longitude}
              onSelectLocation={handleMapSelect}
            />
          </div>

          <div style={{ marginBottom: 14 }}>
            <button type="button" className="btn btn-glass btn-sm" onClick={handleCheckDuplicates}>
              <Search size={15} />
              <span>{t("btn_check_duplicates")}</span>
            </button>
          </div>

          {dupResult?.duplicates?.length > 0 && (
            <div className="alert-banner warning" style={{ flexDirection: "column", marginBottom: 16 }}>
              <div style={{ fontWeight: 700, display: "flex", alignItems: "center", gap: 6 }}>
                <AlertTriangle size={16} />
                <span>{dupResult.warning_message}</span>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 8, width: "100%", marginTop: 8 }}>
                {dupResult.duplicates.map((d) => (
                  <div
                    key={d.id}
                    style={{
                      padding: 10,
                      borderRadius: 10,
                      background: "var(--surface-subtle)",
                      border: "1px solid var(--glass-border)",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 8,
                      flexWrap: "wrap",
                    }}
                  >
                    <div>
                      <strong>{d.reference_id}</strong> · {d.title}
                      <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                        {d.distance_meters} m away · Similarity {Math.round(d.similarity * 100)}%
                      </div>
                    </div>
                    <StatusBadge status={d.status} />
                  </div>
                ))}
              </div>
              <div style={{ fontSize: "0.8rem", marginTop: 8 }}>
                {t("rep_dup_proceed")}
              </div>
            </div>
          )}

          <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={submitting}>
            <span>{submitting ? t("rep_submitting") : t("btn_submit_complaint")}</span>
          </button>
        </div>
      </form>

      {/* Success Modal */}
      {submittedComplaint && (
        <div
          className="modal-backdrop open"
          role="dialog"
          aria-modal="true"
          aria-labelledby="complaintSuccessHeading"
          onKeyDown={(e) => e.key === "Escape" && setSubmittedComplaint(null)}
        >
          <div className="glass-card modal-panel" style={{ maxWidth: 460, textAlign: "center" }}>
            <div
              className="brand-orb"
              style={{
                width: 64,
                height: 64,
                margin: "0 auto 14px",
                borderRadius: "50%",
                background: "linear-gradient(135deg,#14B8A6,#10B981)",
              }}
            >
              <CheckCircle2 size={30} />
            </div>
            <h2 id="complaintSuccessHeading" className="gradient-heading" style={{ fontSize: "1.45rem", marginBottom: 8 }}>
              {t("rep_success_title")}
            </h2>
            <p style={{ color: "var(--text-secondary)", marginBottom: 18, fontSize: "0.92rem" }}>
              {t("rep_success_ref")} <strong>{submittedComplaint.reference_id}</strong> {t("rep_success_logged")}{" "}
              <strong>{submittedComplaint.effective_severity}</strong>. {t("rep_success_earned")} +{pointsAwarded}
            </p>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <Link to="/reports" className="btn btn-primary" style={{ flex: 1 }}>
                {t("rep_success_track")}
              </Link>
              <button
                type="button"
                className="btn btn-glass"
                onClick={() => {
                  setSubmittedComplaint(null);
                  setTitle("");
                  setDescription("");
                  setPhotoFile(null);
                  setPhotoPreview("");
                  setDupResult(null);
                  setForceSubmit(false);
                }}
              >
                {t("rep_success_new")}
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
