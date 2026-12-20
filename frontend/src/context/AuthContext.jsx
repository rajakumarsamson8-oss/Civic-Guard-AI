import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, setAuthToken } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    try {
      const data = await apiRequest("/api/auth/me");
      if (data.authenticated && data.user) {
        setUser(data.user);
        if (data.user.preferred_theme && !localStorage.getItem("cg_theme")) {
          const t = data.user.preferred_theme === "light" ? "light" : "dark";
          document.documentElement.setAttribute("data-theme", t);
          localStorage.setItem("cg_theme", t);
        }
      } else {
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const savedTheme = localStorage.getItem("cg_theme") || "dark";
    document.documentElement.setAttribute("data-theme", savedTheme === "light" ? "light" : "dark");
    refreshUser();

    const handleUnauthorized = () => setUser(null);
    window.addEventListener("cg:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("cg:unauthorized", handleUnauthorized);
  }, [refreshUser]);

  const loginCitizen = async (email, password) => {
    const data = await apiRequest("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, portal: "citizen" }),
    });
    if (data.token) setAuthToken(data.token);
    setUser(data.user);
    return data.user;
  };

  const registerCitizen = async (payload) => {
    const data = await apiRequest("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (data.token) setAuthToken(data.token);
    setUser(data.user);
    return data.user;
  };

  const loginAdmin = async (email, password) => {
    const data = await apiRequest("/api/auth/admin/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    if (data.token) setAuthToken(data.token);
    setUser(data.user);
    return data.user;
  };

  const logout = async () => {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore network error on logout
    }
    setAuthToken("");
    setUser(null);
  };

  const updatePreferences = async (prefs) => {
    const data = await apiRequest("/api/auth/preferences", {
      method: "POST",
      body: JSON.stringify(prefs),
    });
    setUser(data.user);
    return data.user;
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: Boolean(user),
        isAdmin: user?.role === "admin",
        loginCitizen,
        registerCitizen,
        loginAdmin,
        logout,
        refreshUser,
        updatePreferences,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
