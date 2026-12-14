/**
 * CIVIC GUARD AI — Ultra Liquid Glass Interactive Runtime
 * Includes:
 * - Smooth requestAnimationFrame Custom Cursor (auto-disabled on touch & reduced motion)
 * - Subtle Ambient Floating Particles (performance optimized)
 * - Collapsible Desktop Sidebar + Mobile Drawer
 * - Delegated Button Ripple Feedback & Animated Statistic Counters
 * - Dark/Slate Theme Switch, Toast Notifications & Floating Bilingual Chatbot
 */
(function () {
  /* ========================================================================
     1. Theme Management (Deep Dark Default)
     ======================================================================== */
  function initTheme() {
    const saved = localStorage.getItem("cg_theme") || window.__CG_INITIAL_THEME__ || "dark";
    applyTheme(saved === "light" ? "light" : "dark", false);
  }

  function applyTheme(theme, persist = true) {
    const chosen = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", chosen);
    localStorage.setItem("cg_theme", chosen);
    const label = document.getElementById("themeLabel");
    if (label) {
      label.setAttribute("data-i18n", chosen === "light" ? "theme_light" : "theme_dark");
      if (window.CG_I18N) {
        label.textContent = chosen === "light" ? "Slate" : window.CG_I18N.t("theme_dark");
      }
    }
    const sunIcon = document.getElementById("themeIconSun");
    const moonIcon = document.getElementById("themeIconMoon");
    if (sunIcon && moonIcon) {
      sunIcon.style.display = chosen === "light" ? "block" : "none";
      moonIcon.style.display = chosen === "dark" ? "block" : "none";
    }
    if (persist && window.__CG_USER__ && window.__CG_USER__.authenticated) {
      fetch("/api/auth/preferences", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preferred_theme: chosen })
      }).catch(() => {});
    }
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(current === "dark" ? "light" : "dark", true);
  }

  /* ========================================================================
     2. Custom Animated Mouse Cursor (rAF + CSS Transforms)
     ======================================================================== */
  function initCustomCursor() {
    const dot = document.getElementById("cgCursorDot");
    const ring = document.getElementById("cgCursorRing");
    if (!dot || !ring) return;

    const isTouch =
      window.matchMedia("(hover: none)").matches ||
      window.matchMedia("(pointer: coarse)").matches ||
      ("ontouchstart" in window && navigator.maxTouchPoints > 0);
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (isTouch || reducedMotion) return;

    let mouseX = -100;
    let mouseY = -100;
    let ringX = -100;
    let ringY = -100;
    let activated = false;
    let rafId = null;

    const INTERACTIVE_SELECTOR = "a, button, select, label[for], .glass-card-hover, [role='button'], .btn, .nav-item";

    function tick() {
      ringX += (mouseX - ringX) * 0.18;
      ringY += (mouseY - ringY) * 0.18;
      dot.style.transform = `translate3d(${mouseX}px, ${mouseY}px, 0)`;
      ring.style.transform = `translate3d(${ringX}px, ${ringY}px, 0)`;
      rafId = requestAnimationFrame(tick);
    }

    document.addEventListener("mousemove", (e) => {
      mouseX = e.clientX;
      mouseY = e.clientY;
      if (!activated) {
        activated = true;
        ringX = mouseX;
        ringY = mouseY;
        document.body.classList.add("has-custom-cursor");
        if (!rafId) rafId = requestAnimationFrame(tick);
      }
    }, { passive: true });

    document.addEventListener("mouseleave", () => {
      dot.style.opacity = "0";
      ring.style.opacity = "0";
    });

    document.addEventListener("mouseenter", () => {
      if (activated) {
        dot.style.opacity = "1";
        ring.style.opacity = "1";
      }
    });

    document.addEventListener("mouseover", (e) => {
      if (e.target && e.target.closest(INTERACTIVE_SELECTOR)) {
        dot.classList.add("is-hovering");
        ring.classList.add("is-hovering");
      }
    }, { passive: true });

    document.addEventListener("mouseout", (e) => {
      if (e.target && e.target.closest(INTERACTIVE_SELECTOR)) {
        dot.classList.remove("is-hovering");
        ring.classList.remove("is-hovering");
      }
    }, { passive: true });

    document.addEventListener("mousedown", () => {
      ring.classList.add("is-clicking");
    }, { passive: true });

    document.addEventListener("mouseup", () => {
      ring.classList.remove("is-clicking");
    }, { passive: true });
  }

  /* ========================================================================
     3. Subtle Ambient Particle Field
     ======================================================================== */
  function initParticles() {
    const canvas = document.getElementById("particlesCanvas");
    if (!canvas) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);
    const count = Math.min(34, Math.max(14, Math.floor(width / 48)));
    const colors = ["rgba(34, 211, 238, 0.36)", "rgba(56, 189, 248, 0.30)", "rgba(139, 92, 246, 0.34)"];

    const particles = Array.from({ length: count }, (_, i) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      r: 1 + Math.random() * 1.8,
      vx: (Math.random() - 0.5) * 0.25,
      vy: (Math.random() - 0.5) * 0.25,
      color: colors[i % colors.length]
    }));

    window.addEventListener("resize", () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    }, { passive: true });

    function draw() {
      ctx.clearRect(0, 0, width, height);
      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0) p.x = width;
        if (p.x > width) p.x = 0;
        if (p.y < 0) p.y = height;
        if (p.y > height) p.y = 0;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = p.color;
        ctx.fill();
      }
      requestAnimationFrame(draw);
    }
    requestAnimationFrame(draw);
  }

  /* ========================================================================
     4. Delegated Button Ripple Animation & Animated Counters
     ======================================================================== */
  function initRipples() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    document.addEventListener("click", (e) => {
      const btn = e.target.closest(".btn");
      if (!btn || btn.disabled) return;
      const rect = btn.getBoundingClientRect();
      const size = Math.max(rect.width, rect.height);
      const ripple = document.createElement("span");
      ripple.className = "btn-ripple";
      ripple.style.width = ripple.style.height = `${size}px`;
      ripple.style.left = `${e.clientX - rect.left - size / 2}px`;
      ripple.style.top = `${e.clientY - rect.top - size / 2}px`;
      btn.appendChild(ripple);
      setTimeout(() => ripple.remove(), 580);
    });
  }

  function animateCounter(el, targetValue, duration = 650) {
    if (!el) return;
    const target = Number(targetValue) || 0;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || target === 0) {
      el.textContent = target;
      return;
    }
    const start = performance.now();
    function step(now) {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = Math.round(target * eased);
      if (progress < 1) requestAnimationFrame(step);
      else el.textContent = target;
    }
    requestAnimationFrame(step);
  }

  /* ========================================================================
     5. Toasts, Badges, API Helpers, Sidebar & Chatbot
     ======================================================================== */
  function showToast(message, type = "info", duration = 4200) {
    const container = document.getElementById("toastContainer");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateX(24px)";
      toast.style.transition = "all 0.25s ease";
      setTimeout(() => toast.remove(), 260);
    }, duration);
  }

  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function severityBadge(sev) {
    const s = (sev || "MEDIUM").toUpperCase();
    const map = {
      LOW: "badge-low",
      MEDIUM: "badge-medium",
      HIGH: "badge-high",
      CRITICAL: "badge-critical"
    };
    return `<span class="badge ${map[s] || "badge-medium"}">${escapeHtml(s)}</span>`;
  }

  function statusBadge(status) {
    const s = (status || "Pending").toLowerCase();
    let cls = "badge-pending";
    if (s.includes("progress")) cls = "badge-progress";
    else if (s.includes("verification")) cls = "badge-verify";
    else if (s.includes("resolved") && !s.includes("not")) cls = "badge-resolved";
    else if (s.includes("reopen")) cls = "badge-reopened";
    return `<span class="badge ${cls}">${escapeHtml(status)}</span>`;
  }

  async function apiJson(url, options = {}) {
    const res = await fetch(url, options);
    let data = {};
    try {
      data = await res.json();
    } catch (_) {
      data = { error: `HTTP ${res.status}` };
    }
    if (!res.ok) {
      const err = new Error(data.error || data.message || `Request failed (${res.status})`);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  function initSidebar() {
    const sidebar = document.getElementById("appSidebar");
    const overlay = document.getElementById("sidebarOverlay");
    const toggleBtn = document.getElementById("mobileMenuBtn");
    const collapseBtn = document.getElementById("sidebarCollapseBtn");

    if (localStorage.getItem("cg_sidebar_collapsed") === "true") {
      document.body.classList.add("sidebar-collapsed");
    }
    if (collapseBtn) {
      collapseBtn.addEventListener("click", () => {
        const collapsed = document.body.classList.toggle("sidebar-collapsed");
        localStorage.setItem("cg_sidebar_collapsed", String(collapsed));
      });
    }

    if (!sidebar || !overlay || !toggleBtn) return;
    function close() {
      sidebar.classList.remove("open");
      overlay.classList.remove("open");
    }
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      overlay.classList.toggle("open");
    });
    overlay.addEventListener("click", close);
  }

  function initFloatingChatbot() {
    const fab = document.getElementById("chatbotFab");
    const drawer = document.getElementById("chatbotDrawer");
    const closeBtn = document.getElementById("chatbotCloseBtn");
    const form = document.getElementById("floatingChatForm");
    const input = document.getElementById("floatingChatInput");
    const messagesEl = document.getElementById("floatingChatMessages");
    if (!fab || !drawer || !form) return;

    fab.addEventListener("click", () => {
      drawer.classList.toggle("open");
      if (drawer.classList.contains("open") && input) input.focus();
    });
    if (closeBtn) {
      closeBtn.addEventListener("click", () => drawer.classList.remove("open"));
    }

    function appendBubble(text, role) {
      const div = document.createElement("div");
      div.className = `chat-bubble ${role}`;
      div.textContent = text;
      messagesEl.appendChild(div);
      messagesEl.scrollTop = messagesEl.scrollHeight;
      return div;
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = (input.value || "").trim();
      if (!text) return;
      input.value = "";
      appendBubble(text, "user");

      const typing = document.createElement("div");
      typing.className = "chat-bubble bot";
      typing.innerHTML = `<div class="typing-dots"><span></span><span></span><span></span></div>`;
      messagesEl.appendChild(typing);
      messagesEl.scrollTop = messagesEl.scrollHeight;

      try {
        const lang = window.CG_I18N ? window.CG_I18N.getLanguage() : "en";
        const data = await apiJson("/api/chatbot/message", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text, language: lang })
        });
        typing.remove();
        appendBubble(data.reply || "No response received.", "bot");
      } catch (err) {
        typing.remove();
        const errMsg = (err.payload && err.payload.error) || err.message || "AI Chatbot unavailable.";
        appendBubble(errMsg, "bot");
      }
    });
  }

  window.CG_UI = {
    applyTheme,
    toggleTheme,
    showToast,
    escapeHtml,
    severityBadge,
    statusBadge,
    apiJson,
    animateCounter
  };

  document.addEventListener("DOMContentLoaded", () => {
    initTheme();
    initCustomCursor();
    initParticles();
    initRipples();
    initSidebar();
    initFloatingChatbot();

    const themeBtn = document.getElementById("themeToggleBtn");
    if (themeBtn) themeBtn.addEventListener("click", toggleTheme);

    const logoutBtn = document.getElementById("logoutBtn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async () => {
        try {
          await apiJson("/api/auth/logout", { method: "POST" });
          window.location.href = "/login";
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    }
  });
})();
