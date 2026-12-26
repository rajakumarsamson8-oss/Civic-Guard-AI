import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { StatusBadge } from "../components/Badges";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";
import { resolveApiUrl } from "../services/api";
import { complaintService } from "../services/complaintService";

export default function VerificationPage() {
  const { isAuthenticated } = useAuth();
  const { t } = useLanguage();
  const { showToast } = useToast();

  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [notesById, setNotesById] = useState({});

  const loadQueue = () => {
    setLoading(true);
    complaintService
      .getVerificationQueue()
      .then((data) => setItems(data.complaints || []))
      .catch((err) => showToast(err.message, "error"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadQueue();
  }, []);

  const handleVerify = async (id, decision) => {
    try {
      const res = await complaintService.verifyComplaint(id, {
        decision,
        notes: notesById[id] || "",
      });
      showToast(res.message || "Verification recorded!", "success");
      loadQueue();
    } catch (err) {
      showToast(err.message, "error");
    }
  };

  return (
    <Layout title={t("nav_verification")}>
      <div style={{ marginBottom: 20 }}>
        <h1 className="gradient-heading page-title">{t("nav_verification")}</h1>
        <p className="page-subtitle">{t("ver_subtitle")}</p>
      </div>

      {!isAuthenticated && (
        <div className="alert-banner warning" style={{ marginBottom: 20 }}>
          <span>
            {t("ver_auth_needed")}{" "}
            <Link to="/login" style={{ color: "var(--accent-cyan)", textDecoration: "underline" }}>
              {t("common_signin")}
            </Link>
          </span>
        </div>
      )}

      {loading ? (
        <div className="glass-card">{t("ver_loading")}</div>
      ) : items.length === 0 ? (
        <div className="glass-card">
          <div className="alert-banner">{t("ver_empty")}</div>
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
          {items.map((c) => (
            <div key={c.id} className="glass-card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 14 }}>
                <div>
                  <div style={{ fontSize: "0.8rem", color: "var(--accent-cyan)", fontWeight: 700 }}>
                    {c.reference_id} · {c.category}
                  </div>
                  <h3 style={{ fontSize: "1.15rem" }}>{c.title}</h3>
                </div>
                <StatusBadge status={c.status} />
              </div>

              <div className="grid-2" style={{ gap: 16, marginBottom: 14 }}>
                <div className="glass-card" style={{ padding: 14, borderRadius: 16 }}>
                  <div style={{ fontSize: "0.82rem", fontWeight: 700, color: "var(--text-secondary)", marginBottom: 8 }}>
                    {t("ver_before")}
                  </div>
                  {c.before_image_url ? (
                    <img
                      src={resolveApiUrl(c.before_image_url)}
                      alt={t("ver_before")}
                      style={{ width: "100%", height: 240, objectFit: "cover", borderRadius: 12 }}
                    />
                  ) : (
                    <div className="alert-banner">{t("adm_modal_no_before")}</div>
                  )}
                </div>
                <div className="glass-card" style={{ padding: 14, borderRadius: 16, borderColor: "rgba(20,184,166,0.35)" }}>
                  <div style={{ fontSize: "0.82rem", fontWeight: 700, color: "var(--accent-teal)", marginBottom: 8 }}>
                    {t("ver_after")}
                  </div>
                  {c.after_image_url ? (
                    <img
                      src={resolveApiUrl(c.after_image_url)}
                      alt={t("ver_after")}
                      style={{ width: "100%", height: 240, objectFit: "cover", borderRadius: 12 }}
                    />
                  ) : (
                    <div className="alert-banner warning">{t("ver_no_after_photo")}</div>
                  )}
                </div>
              </div>

              {c.latest_verification?.ai_repair_summary && (
                <div className="alert-banner" style={{ marginBottom: 14, fontSize: "0.84rem" }}>
                  <span>
                    <strong>{t("ver_ai_check")} ({c.latest_verification.ai_repair_status}):</strong>{" "}
                    {c.latest_verification.ai_repair_summary}
                  </span>
                </div>
              )}

              {c.can_verify ? (
                <>
                  <div className="form-group">
                    <label className="form-label" htmlFor={`verNote-${c.id}`}>{t("ver_feedback_label")}</label>
                    <input
                      id={`verNote-${c.id}`}
                      className="form-control"
                      type="text"
                      placeholder={t("ver_feedback_placeholder")}
                      value={notesById[c.id] || ""}
                      onChange={(e) => setNotesById((prev) => ({ ...prev, [c.id]: e.target.value }))}
                    />
                  </div>
                  <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                    <button type="button" className="btn btn-success" onClick={() => handleVerify(c.id, "resolved")}>
                      {t("ver_btn_resolved")}
                    </button>
                    <button type="button" className="btn btn-danger" onClick={() => handleVerify(c.id, "not_resolved")}>
                      {t("ver_btn_not_resolved")}
                    </button>
                  </div>
                </>
              ) : (
                <div className="alert-banner">{t("ver_points_note")}</div>
              )}
            </div>
          ))}
        </div>
      )}
    </Layout>
  );
}
