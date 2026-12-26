import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { UserPlus } from "lucide-react";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";

export default function RegisterPage() {
  const { registerCitizen } = useAuth();
  const { lang, t } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await registerCitizen({
        full_name: fullName.trim(),
        email: email.trim(),
        phone: phone.trim() || null,
        password,
        preferred_language: lang,
      });
      showToast(t("auth_reg_success"), "success");
      navigate("/");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Layout title={t("auth_reg_title")}>
      <div style={{ maxWidth: 500, margin: "24px auto" }}>
        <div className="glass-card">
          <span className="badge badge-progress" style={{ marginBottom: 10 }}>
            {t("auth_reg_badge")}
          </span>
          <h1 className="gradient-heading" style={{ fontSize: "1.7rem", marginBottom: 6 }}>
            {t("auth_reg_title")}
          </h1>
          <p style={{ color: "var(--text-secondary)", fontSize: "0.9rem", marginBottom: 22 }}>
            {t("auth_reg_sub")}
          </p>

          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label className="form-label" htmlFor="regName">{t("prof_full_name")}</label>
              <input
                id="regName"
                className="form-control"
                type="text"
                required
                minLength={2}
                autoComplete="name"
                placeholder="e.g. Rithika R"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="regEmail">{t("prof_email")}</label>
              <input
                id="regEmail"
                className="form-control"
                type="email"
                required
                autoComplete="email"
                placeholder="name@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="regPhone">{t("auth_reg_phone_opt")}</label>
              <input
                id="regPhone"
                className="form-control"
                type="tel"
                autoComplete="tel"
                placeholder="+91 98765 43210"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="regPassword">{t("auth_reg_pw_hint")}</label>
              <input
                id="regPassword"
                className="form-control"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                placeholder={t("auth_reg_pw_ph")}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <button type="submit" className="btn btn-primary auth-submit-btn" disabled={submitting}>
              <UserPlus size={18} />
              <span>{submitting ? t("auth_reg_busy") : t("auth_reg_submit")}</span>
            </button>
          </form>

          <div className="auth-secondary-row">
            {t("auth_reg_existing")}{" "}
            <Link to="/login" style={{ color: "var(--accent-cyan)", fontWeight: 600 }}>
              {t("auth_reg_signin_link")}
            </Link>
          </div>
        </div>
      </div>
    </Layout>
  );
}
