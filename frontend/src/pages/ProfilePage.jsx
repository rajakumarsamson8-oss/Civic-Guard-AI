import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";

export default function ProfilePage() {
  const { user, isAuthenticated, updatePreferences } = useAuth();
  const { setLang, t } = useLanguage();
  const { showToast } = useToast();

  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState("en");
  const [preferredTheme, setPreferredTheme] = useState("dark");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (user) {
      setFullName(user.full_name || "");
      setPhone(user.phone || "");
      setPreferredLanguage(user.preferred_language || "en");
      setPreferredTheme(localStorage.getItem("cg_theme") || user.preferred_theme || "dark");
    }
  }, [user]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await updatePreferences({
        full_name: fullName.trim(),
        phone: phone.trim(),
        preferred_language: preferredLanguage,
        preferred_theme: preferredTheme,
      });
      setLang(preferredLanguage);
      document.documentElement.setAttribute("data-theme", preferredTheme);
      localStorage.setItem("cg_theme", preferredTheme);
      showToast(t("prof_saved"), "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Layout title={t("nav_profile")}>
      <div style={{ marginBottom: 20 }}>
        <h1 className="gradient-heading page-title">{t("nav_profile")}</h1>
        <p className="page-subtitle">{t("prof_subtitle")}</p>
      </div>

      {!isAuthenticated ? (
        <div className="glass-card">
          <div className="alert-banner warning">
            <span>
              {t("prof_auth_needed")}{" "}
              <Link to="/login" style={{ color: "var(--accent-cyan)", textDecoration: "underline", margin: "0 4px" }}>
                {t("common_signin")}
              </Link>
            </span>
          </div>
        </div>
      ) : (
        <div className="grid-2">
          <div className="glass-card">
            <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("prof_account_details")}</h2>
            <form onSubmit={handleSubmit}>
              <div className="form-group">
                <label className="form-label" htmlFor="profFullName">{t("prof_full_name")}</label>
                <input id="profFullName" className="form-control" type="text" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="profEmail">{t("prof_email")}</label>
                <input id="profEmail" className="form-control" type="email" value={user?.email || ""} disabled />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="profPhone">{t("prof_phone")}</label>
                <input id="profPhone" className="form-control" type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} />
              </div>
              <div className="grid-2" style={{ gap: 12 }}>
                <div className="form-group">
                  <label className="form-label" htmlFor="profLang">{t("prof_pref_lang")}</label>
                  <select id="profLang" className="form-select" value={preferredLanguage} onChange={(e) => setPreferredLanguage(e.target.value)}>
                    <option value="en">English</option>
                    <option value="ta">தமிழ் (Tamil)</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="profTheme">{t("prof_pref_theme")}</label>
                  <select id="profTheme" className="form-select" value={preferredTheme} onChange={(e) => setPreferredTheme(e.target.value)}>
                    <option value="dark">{t("prof_theme_dark")}</option>
                    <option value="light">{t("prof_theme_light")}</option>
                  </select>
                </div>
              </div>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? t("prof_saving") : t("prof_save")}
              </button>
            </form>
          </div>

          <div className="glass-card">
            <h2 style={{ fontSize: "1.1rem", marginBottom: 14 }}>{t("prof_standing")}</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="glass-card" style={{ padding: 14 }}>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{t("prof_role")}</div>
                <div style={{ fontSize: "1.1rem", fontWeight: 700, textTransform: "uppercase", color: "var(--accent-cyan)" }}>
                  {user?.role}
                </div>
              </div>
              <div className="glass-card" style={{ padding: 14 }}>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{t("prof_total_points")}</div>
                <div style={{ fontSize: "1.6rem", fontWeight: 700 }}>{user?.civic_points ?? 0} pts</div>
              </div>
              <div className="glass-card" style={{ padding: 14 }}>
                <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{t("prof_member_since")}</div>
                <div>{user?.created_at ? new Date(user.created_at).toLocaleDateString() : "N/A"}</div>
              </div>
              <div className="alert-banner" style={{ fontSize: "0.8rem" }}>{t("prof_points_note")}</div>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
}
