import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { LogIn, ShieldCheck } from "lucide-react";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";

export default function CitizenLoginPage() {
  const { loginCitizen } = useAuth();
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
      await loginCitizen(email.trim(), password);
      showToast(t("auth_cit_success"), "success");
      navigate("/");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout title={t("auth_cit_title")}>
      <div style={{ maxWidth: 460, margin: "28px auto" }}>
        <div className="glass-card">
          <span className="badge badge-progress" style={{ marginBottom: 10 }}>
            {t("auth_cit_badge")}
          </span>
          <h1 className="gradient-heading" style={{ fontSize: "1.7rem", marginBottom: 6 }}>
            {t("auth_cit_title")}
          </h1>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", marginBottom: 22 }}>
            {t("auth_cit_sub")}
          </p>

          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label className="form-label" htmlFor="citizenEmail">{t("prof_email")}</label>
              <input
                id="citizenEmail"
                className="form-control"
                type="email"
                required
                placeholder="citizen@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="citizenPassword">{t("auth_cit_password")}</label>
              <input
                id="citizenPassword"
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
              <LogIn size={16} />
              <span>{submitting ? t("auth_cit_busy") : t("auth_cit_submit")}</span>
            </button>
          </form>

          <div style={{ marginTop: 18, textAlign: "center", fontSize: "0.88rem", color: "var(--text-secondary)" }}>
            {t("auth_cit_new")}{" "}
            <Link to="/register" style={{ color: "var(--accent-cyan)", fontWeight: 600 }}>
              {t("auth_cit_create")}
            </Link>
          </div>
          <div style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--glass-border)", textAlign: "center", fontSize: "0.84rem" }}>
            <Link to="/admin/login" style={{ color: "var(--accent-primary)", display: "inline-flex", alignItems: "center", gap: 6, fontWeight: 600 }}>
              <ShieldCheck size={15} />
              <span>{t("auth_cit_admin_link")}</span>
            </Link>
          </div>
        </div>
      </div>
    </Layout>
  );
}
