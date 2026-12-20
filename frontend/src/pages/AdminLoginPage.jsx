import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Lock, ShieldAlert } from "lucide-react";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";

export default function AdminLoginPage() {
  const { loginAdmin } = useAuth();
  const { t } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await loginAdmin(email.trim(), password);
      showToast(t("auth_adm_success"), "success");
      navigate("/admin");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout title={t("auth_adm_title")}>
      <div style={{ maxWidth: 480, margin: "28px auto" }}>
        <div className="glass-card" style={{ borderColor: "rgba(239, 68, 68, 0.35)" }}>
          <span className="badge badge-critical" style={{ marginBottom: 10 }}>
            {t("auth_adm_badge")}
          </span>
          <h1 className="gradient-heading" style={{ fontSize: "1.7rem", marginBottom: 6, display: "flex", alignItems: "center", gap: 10 }}>
            <ShieldAlert size={24} color="#F87171" />
            <span>{t("auth_adm_title")}</span>
          </h1>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", marginBottom: 18 }}>
            {t("auth_adm_sub")}
          </p>

          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label className="form-label" htmlFor="adminEmail">{t("auth_adm_email")}</label>
              <input
                id="adminEmail"
                className="form-control"
                type="email"
                required
                placeholder="admin@smartcity.gov"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="adminPassword">{t("auth_adm_password")}</label>
              <input
                id="adminPassword"
                className="form-control"
                type="password"
                required
                autoComplete="current-password"
                placeholder=""
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <button type="submit" className="btn btn-primary" style={{ width: "100%", marginTop: 6 }} disabled={submitting}>
              <Lock size={16} />
              <span>{submitting ? t("auth_adm_busy") : t("auth_adm_submit")}</span>
            </button>
          </form>

          <div className="alert-banner" style={{ marginTop: 18, fontSize: "0.8rem" }}>
            {t("auth_adm_note")}
          </div>

          <div style={{ marginTop: 14, textAlign: "center", fontSize: "0.85rem" }}>
            <Link to="/login" style={{ color: "var(--accent-cyan)", fontWeight: 600 }}>
              ← {t("auth_adm_citizen_link")}
            </Link>
          </div>
        </div>
      </div>
    </Layout>
  );
}
