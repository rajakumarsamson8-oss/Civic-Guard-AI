import React, { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Bell,
  Camera,
  CheckCircle2,
  ChevronLeft,
  Cpu,
  FileText,
  LayoutDashboard,
  Map as MapIcon,
  Menu,
  MessageSquare,
  Moon,
  PlusCircle,
  Shield,
  ShieldAlert,
  Square,
  Sun,
  Trophy,
  User as UserIcon,
  Volume2,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";
import { apiRequest } from "../services/api";
import { notificationService } from "../services/complaintService";
import { isSpeechPlaybackSupported, speakText, stopSpeechPlayback } from "../utils/speechPlayback";
import AmbientEffects from "./AmbientEffects";

export default function Layout({ title, children }) {
  const { user, isAuthenticated, isAdmin, logout } = useAuth();
  const { lang, setLang, t } = useLanguage();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const isChatbotPage = location.pathname.startsWith("/chatbot");

  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("cg_sidebar_collapsed") === "true");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [theme, setTheme] = useState(() => localStorage.getItem("cg_theme") || "dark");
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);

  // Floating quick chatbot drawer
  const [chatOpen, setChatOpen] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [drawerSpeakingIdx, setDrawerSpeakingIdx] = useState(null);
  const ttsSupported = isSpeechPlaybackSupported();
  const [chatMessages, setChatMessages] = useState([
    {
      sender: "bot",
      content: t("chat_drawer_welcome"),
    },
  ]);

  useEffect(() => {
    return () => {
      stopSpeechPlayback();
    };
  }, []);

  const handleDrawerSpeak = (idx, text, msgLang) => {
    if (drawerSpeakingIdx === idx) {
      stopSpeechPlayback();
      setDrawerSpeakingIdx(null);
      return;
    }
    speakText({
      text,
      lang: msgLang || lang,
      onStart: () => setDrawerSpeakingIdx(idx),
      onEnd: () => setDrawerSpeakingIdx((curr) => (curr === idx ? null : curr)),
      onError: () => setDrawerSpeakingIdx((curr) => (curr === idx ? null : curr)),
    });
  };

  useEffect(() => {
    document.body.classList.toggle("sidebar-collapsed", collapsed);
    localStorage.setItem("cg_sidebar_collapsed", String(collapsed));
  }, [collapsed]);

  useEffect(() => {
    if (!isAuthenticated) {
      setNotifications([]);
      setUnreadCount(0);
      return;
    }
    notificationService
      .list()
      .then((data) => {
        setNotifications(data.notifications || []);
        setUnreadCount(data.unread_count || 0);
      })
      .catch(() => {});
  }, [isAuthenticated]);

  const handleToggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("cg_theme", next);
  };

  const handleSwitchLang = (nextLang) => {
    setLang(nextLang);
  };

  const handleLogout = async () => {
    await logout();
    showToast("Signed out safely.", "info");
    navigate("/login");
  };

  const handleMarkAllRead = async () => {
    try {
      await notificationService.markAllRead();
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch (err) {
      showToast(err.message, "error");
    }
  };

  const handleNotificationClick = async (notif) => {
    if (!notif.is_read) {
      try {
        await notificationService.markRead(notif.id);
        setNotifications((prev) =>
          prev.map((n) => (n.id === notif.id ? { ...n, is_read: true } : n))
        );
        setUnreadCount((c) => Math.max(0, c - 1));
      } catch {
        // continue navigation even if mark-read fails
      }
    }
    setNotifOpen(false);
    if (notif.complaint_id) {
      navigate(isAdmin ? "/admin" : "/reports");
    }
  };

  const handleFloatingChatSubmit = async (e) => {
    e.preventDefault();
    const text = chatInput.trim();
    if (!text || chatBusy) return;
    setChatInput("");
    setChatMessages((prev) => [...prev, { sender: "user", content: text }]);
    setChatBusy(true);
    try {
      const res = await apiRequest("/api/chatbot/message", {
        method: "POST",
        body: JSON.stringify({ message: text, language: lang }),
      });
      setChatMessages((prev) => [
        ...prev,
        { sender: "bot", content: res.reply, ai_powered: res.ai_powered },
      ]);
    } catch (err) {
      setChatMessages((prev) => [...prev, { sender: "bot", content: err.message }]);
    } finally {
      setChatBusy(false);
    }
  };

  const navClass = ({ isActive }) => `nav-item ${isActive ? "active" : ""}`;

  return (
    <>
      <AmbientEffects />
      <div
        className={`sidebar-overlay ${mobileOpen ? "open" : ""}`}
        onClick={() => setMobileOpen(false)}
      />

      <div className="app-shell">
        <aside className={`glass-sidebar ${mobileOpen ? "open" : ""}`}>
          <div className="brand-row">
            <Link to="/" className="brand-header" onClick={() => setMobileOpen(false)}>
              <div className="brand-orb">
                <Shield size={20} />
              </div>
              <div className="brand-text">
                <div className="brand-title">{t("app_name")}</div>
                <div className="brand-sub">{t("app_tagline")}</div>
              </div>
            </Link>
            <button
              type="button"
              className="sidebar-collapse-btn"
              onClick={() => setCollapsed((c) => !c)}
              title="Toggle Sidebar"
              aria-label="Toggle Sidebar"
            >
              <ChevronLeft size={16} />
            </button>
          </div>

          <nav className="sidebar-nav" aria-label="Main Navigation">
            <div className="nav-section-label">{t("nav_section_citizen")}</div>

            <NavLink to="/" end className={navClass} onClick={() => setMobileOpen(false)}>
              <LayoutDashboard size={18} />
              <span>{t("nav_home")}</span>
            </NavLink>
            <NavLink to="/report" className={navClass} onClick={() => setMobileOpen(false)}>
              <PlusCircle size={18} />
              <span>{t("nav_report")}</span>
            </NavLink>
            <NavLink to="/reports" className={navClass} onClick={() => setMobileOpen(false)}>
              <FileText size={18} />
              <span>{t("nav_my_reports")}</span>
            </NavLink>
            <NavLink to="/verification" className={navClass} onClick={() => setMobileOpen(false)}>
              <CheckCircle2 size={18} />
              <span>{t("nav_verification")}</span>
            </NavLink>

            <div className="nav-section-label">{t("nav_section_ai")}</div>
            <NavLink to="/ai-detection" className={navClass} onClick={() => setMobileOpen(false)}>
              <Camera size={18} />
              <span>{t("nav_ai_detection")}</span>
            </NavLink>
            <NavLink to="/map" className={navClass} onClick={() => setMobileOpen(false)}>
              <MapIcon size={18} />
              <span>{t("nav_map")}</span>
            </NavLink>
            <NavLink to="/intelligence" className={navClass} onClick={() => setMobileOpen(false)}>
              <Cpu size={18} />
              <span>{t("nav_intelligence")}</span>
            </NavLink>
            <NavLink to="/chatbot" className={navClass} onClick={() => setMobileOpen(false)}>
              <MessageSquare size={18} />
              <span>{t("nav_chatbot")}</span>
            </NavLink>

            <div className="nav-section-label">{t("nav_section_admin")}</div>
            <NavLink to="/leaderboard" className={navClass} onClick={() => setMobileOpen(false)}>
              <Trophy size={18} />
              <span>{t("nav_leaderboard")}</span>
            </NavLink>
            <NavLink to="/profile" className={navClass} onClick={() => setMobileOpen(false)}>
              <UserIcon size={18} />
              <span>{t("nav_profile")}</span>
            </NavLink>

            {isAdmin ? (
              <NavLink to="/admin" className={navClass} onClick={() => setMobileOpen(false)}>
                <ShieldAlert size={18} />
                <span>{t("nav_admin")}</span>
              </NavLink>
            ) : (
              <NavLink to="/admin/login" className={navClass} onClick={() => setMobileOpen(false)}>
                <ShieldAlert size={18} />
                <span>{t("nav_admin_login")}</span>
              </NavLink>
            )}
          </nav>

          <div className="sidebar-footer">
            {isAuthenticated && user ? (
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "4px 6px" }}>
                <div className="sidebar-user-meta" style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 700, fontSize: "0.88rem", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
                    {user.full_name}
                  </div>
                  <div style={{ fontSize: "0.73rem", color: "var(--accent-cyan)", textTransform: "uppercase" }}>
                    {user.role} · {user.civic_points} pts
                  </div>
                </div>
                <button type="button" className="btn btn-glass btn-sm" onClick={handleLogout}>
                  {t("nav_logout")}
                </button>
              </div>
            ) : (
              <div className="sidebar-user-meta" style={{ display: "flex", gap: 8 }}>
                <Link to="/login" className="btn btn-primary btn-sm" style={{ flex: 1 }}>
                  {t("nav_login")}
                </Link>
                <Link to="/register" className="btn btn-glass btn-sm" style={{ flex: 1 }}>
                  {t("nav_register")}
                </Link>
              </div>
            )}
          </div>
        </aside>

        <main className="main-area">
          <header className="top-bar">
            <div className="top-bar-left">
              <button
                type="button"
                className="mobile-menu-btn"
                aria-label={t("common_toggle_menu")}
                onClick={() => setMobileOpen((o) => !o)}
              >
                <Menu size={20} />
              </button>
              <div>
                <div className="top-bar-eyebrow" style={{ fontSize: "0.72rem", color: "var(--accent-cyan)", fontWeight: 700, letterSpacing: "0.08em" }}>
                  {t("cmd_centre_badge")}
                </div>
                <div className="top-bar-title" style={{ fontSize: "0.98rem", fontWeight: 700 }}>{title || t("app_name")}</div>
              </div>
            </div>

            <div className="top-bar-actions" style={{ position: "relative" }}>
              <div className="lang-switch" role="group" aria-label="Language Switcher">
                <button
                  type="button"
                  className={`lang-btn ${lang === "en" ? "active" : ""}`}
                  onClick={() => handleSwitchLang("en")}
                >
                  EN
                </button>
                <button
                  type="button"
                  className={`lang-btn ${lang === "ta" ? "active" : ""}`}
                  onClick={() => handleSwitchLang("ta")}
                >
                  தமிழ்
                </button>
              </div>

              <button
                type="button"
                className="control-pill"
                onClick={handleToggleTheme}
                title={t("common_toggle_theme")}
                aria-label={t("common_toggle_theme")}
                aria-pressed={theme === "light"}
              >
                {theme === "light" ? <Sun size={15} /> : <Moon size={15} />}
                <span>{theme === "light" ? t("theme_light") : t("theme_dark")}</span>
              </button>

              {isAuthenticated && (
                <button
                  type="button"
                  className="control-pill"
                  onClick={() => setNotifOpen((o) => !o)}
                  aria-label={t("common_notifications")}
                >
                  <Bell size={15} />
                  {unreadCount > 0 && (
                    <span className="badge badge-critical" style={{ padding: "2px 6px", fontSize: "0.68rem" }}>
                      {unreadCount}
                    </span>
                  )}
                </button>
              )}

              <Link to="/report" className="btn btn-primary btn-sm">
                <PlusCircle size={15} />
                <span>{t("quick_report")}</span>
              </Link>

              {notifOpen && isAuthenticated && (
                <div
                  className="glass-card"
                  style={{
                    position: "absolute",
                    top: "115%",
                    right: 0,
                    width: 340,
                    maxWidth: "90vw",
                    zIndex: 60,
                    padding: 14,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                    <strong>{t("notifications_title")}</strong>
                    <button type="button" className="btn btn-glass btn-sm" onClick={handleMarkAllRead}>
                      {t("mark_all_read")}
                    </button>
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 280, overflowY: "auto" }}>
                    {notifications.length === 0 ? (
                      <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                        {t("no_notifications")}
                      </div>
                    ) : (
                      notifications.map((n) => (
                        <button
                          key={n.id}
                          type="button"
                          onClick={() => handleNotificationClick(n)}
                          style={{
                            padding: 10,
                            borderRadius: 10,
                            background: n.is_read ? "var(--input-bg)" : "rgba(34, 211, 238, 0.1)",
                            border: "1px solid var(--glass-border)",
                            fontSize: "0.82rem",
                            textAlign: "left",
                            color: "inherit",
                            cursor: "pointer",
                            width: "100%",
                          }}
                        >
                          <div style={{ fontWeight: 700 }}>{n.title}</div>
                          <div style={{ color: "var(--text-secondary)", marginTop: 2 }}>{n.message}</div>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </header>

          {children}
        </main>
      </div>

      {/* Floating Bilingual Civic AI Assistant (hidden when already on /chatbot) */}
      {!isChatbotPage && (
        <>
          <button
            type="button"
            className="chatbot-fab"
            aria-label={t("chat_drawer_title")}
            onClick={() => setChatOpen((o) => !o)}
          >
            <MessageSquare size={21} />
          </button>

          <section className={`chatbot-drawer ${chatOpen ? "open" : ""}`} aria-label={t("chat_drawer_title")}>
        <div className="chat-header">
          <div>
            <div style={{ fontWeight: 700, fontSize: "0.95rem" }}>{t("chat_drawer_title")}</div>
            <div style={{ fontSize: "0.74rem", color: "var(--accent-cyan)" }}>{t("chat_drawer_sub")}</div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <div className="lang-switch" role="group" aria-label={t("chat_lang_label")}>
              <button
                type="button"
                className={`lang-btn ${lang === "en" ? "active" : ""}`}
                style={{ padding: "3px 7px", fontSize: "0.7rem" }}
                onClick={() => handleSwitchLang("en")}
              >
                EN
              </button>
              <button
                type="button"
                className={`lang-btn ${lang === "ta" ? "active" : ""}`}
                style={{ padding: "3px 7px", fontSize: "0.7rem" }}
                onClick={() => handleSwitchLang("ta")}
              >
                தமிழ்
              </button>
            </div>
            <Link to="/chatbot" className="btn btn-glass btn-sm" onClick={() => setChatOpen(false)}>
              {t("chat_expand")}
            </Link>
            <button
              type="button"
              className="btn btn-glass btn-sm"
              aria-label={t("chat_close")}
              onClick={() => setChatOpen(false)}
            >
              <X size={14} />
            </button>
          </div>
        </div>
        <div className="chat-messages">
          {chatMessages.map((m, idx) => {
            const isSpeaking = drawerSpeakingIdx === idx;
            return (
              <div key={idx} className={`chat-bubble ${m.sender}`}>
                {m.sender === "bot" && (
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 3 }}>
                    <span style={{ fontSize: "0.66rem", fontWeight: 700, color: m.ai_powered === false ? "var(--status-warning)" : "var(--accent-cyan)" }}>
                      {m.ai_powered === false ? t("chat_fallback_badge") : t("chat_ai_badge")}
                    </span>
                    {ttsSupported && (
                      <button
                        type="button"
                        className="btn btn-glass btn-sm"
                        style={{ minHeight: 22, padding: "1px 7px", fontSize: "0.68rem", borderRadius: 999 }}
                        onClick={() => handleDrawerSpeak(idx, m.content, lang)}
                        aria-label={isSpeaking ? t("chat_stop_audio") : t("chat_listen")}
                      >
                        {isSpeaking ? <Square size={10} /> : <Volume2 size={11} />}
                        <span>{isSpeaking ? t("chat_stop_audio") : t("chat_listen")}</span>
                      </button>
                    )}
                  </div>
                )}
                <div style={{ whiteSpace: "pre-wrap" }}>{m.content}</div>
              </div>
            );
          })}
          {chatBusy && <div className="chat-bubble bot">{t("chat_sending")}</div>}
        </div>
        <form className="chat-input-bar" onSubmit={handleFloatingChatSubmit}>
          <input
            className="form-control"
            type="text"
            aria-label={t("chat_input_short")}
            placeholder={t("chat_input_short")}
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
          />
          <button type="submit" className="btn btn-primary btn-sm" disabled={chatBusy}>
            {t("chat_send_short")}
          </button>
        </form>
          </section>
        </>
      )}
    </>
  );
}
