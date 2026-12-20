import React, { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LanguageProvider, useLanguage } from "./context/LanguageContext";
import { ToastProvider } from "./context/ToastContext";

const AdminDashboardPage = lazy(() => import("./pages/AdminDashboardPage"));
const AdminLoginPage = lazy(() => import("./pages/AdminLoginPage"));
const AiDetectionPage = lazy(() => import("./pages/AiDetectionPage"));
const ChatbotPage = lazy(() => import("./pages/ChatbotPage"));
const CitizenDashboardPage = lazy(() => import("./pages/CitizenDashboardPage"));
const CitizenLoginPage = lazy(() => import("./pages/CitizenLoginPage"));
const IntelligencePage = lazy(() => import("./pages/IntelligencePage"));
const LeaderboardPage = lazy(() => import("./pages/LeaderboardPage"));
const MapPage = lazy(() => import("./pages/MapPage"));
const MyReportsPage = lazy(() => import("./pages/MyReportsPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const RegisterPage = lazy(() => import("./pages/RegisterPage"));
const ReportComplaintPage = lazy(() => import("./pages/ReportComplaintPage"));
const VerificationPage = lazy(() => import("./pages/VerificationPage"));

function PageLoader() {
  const { t } = useLanguage();
  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", padding: 32 }}>
      <div className="glass-card" style={{ padding: "18px 28px", fontSize: "0.92rem", color: "var(--accent-cyan)" }}>
        {t("dash_syncing")}
      </div>
    </div>
  );
}

function AdminRoute({ children }) {
  const { loading, isAuthenticated, isAdmin } = useAuth();
  const { t } = useLanguage();
  if (loading) return <div style={{ padding: 40, textAlign: "center" }}>{t("dash_syncing")}</div>;
  if (!isAuthenticated || !isAdmin) return <Navigate to="/admin/login" replace />;
  return children;
}

export default function App() {
  return (
    <LanguageProvider>
      <ToastProvider>
        <AuthProvider>
          <Suspense fallback={<PageLoader />}>
            <Routes>
              <Route path="/" element={<CitizenDashboardPage />} />
              <Route path="/login" element={<CitizenLoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/admin/login" element={<AdminLoginPage />} />
              <Route path="/report" element={<ReportComplaintPage />} />
              <Route path="/reports" element={<MyReportsPage />} />
              <Route path="/verification" element={<VerificationPage />} />
              <Route path="/ai-detection" element={<AiDetectionPage />} />
              <Route path="/map" element={<MapPage />} />
              <Route path="/intelligence" element={<IntelligencePage />} />
              <Route path="/chatbot" element={<ChatbotPage />} />
              <Route path="/leaderboard" element={<LeaderboardPage />} />
              <Route path="/profile" element={<ProfilePage />} />
              <Route
                path="/admin"
                element={
                  <AdminRoute>
                    <AdminDashboardPage />
                  </AdminRoute>
                }
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </AuthProvider>
      </ToastProvider>
    </LanguageProvider>
  );
}
