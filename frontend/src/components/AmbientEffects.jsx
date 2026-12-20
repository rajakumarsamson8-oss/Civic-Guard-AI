import React, { useEffect, useRef } from "react";

const PARTICLE_PALETTES = {
  dark: ["rgba(34, 211, 238, 0.30)", "rgba(56, 189, 248, 0.26)", "rgba(20, 184, 166, 0.26)"],
  light: ["rgba(2, 132, 199, 0.22)", "rgba(14, 165, 233, 0.18)", "rgba(13, 148, 136, 0.18)"],
};

export default function AmbientEffects() {
  const canvasRef = useRef(null);
  const dotRef = useRef(null);
  const ringRef = useRef(null);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const canvas = canvasRef.current;
    if (!canvas || reduced) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const getPalette = () =>
      document.documentElement.getAttribute("data-theme") === "light"
        ? PARTICLE_PALETTES.light
        : PARTICLE_PALETTES.dark;

    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);
    const count = Math.min(28, Math.max(12, Math.floor(width / 54)));
    let colors = getPalette();

    const particles = Array.from({ length: count }, (_, i) => ({
      x: Math.random() * width,
      y: Math.random() * height,
      r: 1 + Math.random() * 1.7,
      vx: (Math.random() - 0.5) * 0.24,
      vy: (Math.random() - 0.5) * 0.24,
      idx: i,
    }));

    const observer = new MutationObserver(() => {
      colors = getPalette();
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });

    const onResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", onResize, { passive: true });

    let rafId = null;
    const draw = () => {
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
        ctx.fillStyle = colors[p.idx % colors.length];
        ctx.fill();
      }
      rafId = requestAnimationFrame(draw);
    };
    rafId = requestAnimationFrame(draw);

    return () => {
      observer.disconnect();
      window.removeEventListener("resize", onResize);
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, []);

  useEffect(() => {
    const dot = dotRef.current;
    const ring = ringRef.current;
    if (!dot || !ring) return;

    const isTouch =
      window.matchMedia("(hover: none)").matches ||
      window.matchMedia("(pointer: coarse)").matches ||
      ("ontouchstart" in window && navigator.maxTouchPoints > 0);
    if (isTouch) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let mouseX = -100;
    let mouseY = -100;
    let ringX = -100;
    let ringY = -100;
    let activated = false;
    let rafId = null;

    const interactiveSelector =
      "a, button, [role='button'], select, .btn, .nav-item, .control-pill, .glass-card-hover";

    const tick = () => {
      const dx = mouseX - ringX;
      const dy = mouseY - ringY;
      ringX += dx * 0.2;
      ringY += dy * 0.2;
      dot.style.transform = `translate3d(${mouseX}px, ${mouseY}px, 0)`;
      ring.style.transform = `translate3d(${ringX}px, ${ringY}px, 0)`;

      if (Math.abs(dx) > 0.15 || Math.abs(dy) > 0.15) {
        rafId = requestAnimationFrame(tick);
      } else {
        ringX = mouseX;
        ringY = mouseY;
        ring.style.transform = `translate3d(${ringX}px, ${ringY}px, 0)`;
        rafId = null;
      }
    };

    const onMove = (e) => {
      mouseX = e.clientX;
      mouseY = e.clientY;
      dot.classList.remove("is-hidden");
      ring.classList.remove("is-hidden");

      if (!activated) {
        activated = true;
        ringX = mouseX;
        ringY = mouseY;
        document.body.classList.add("has-custom-cursor");
      }

      if (reduced) {
        ringX = mouseX;
        ringY = mouseY;
        dot.style.transform = `translate3d(${mouseX}px, ${mouseY}px, 0)`;
        ring.style.transform = `translate3d(${ringX}px, ${ringY}px, 0)`;
      } else {
        dot.style.transform = `translate3d(${mouseX}px, ${mouseY}px, 0)`;
        if (!rafId) rafId = requestAnimationFrame(tick);
      }

      const card = e.target?.closest?.(".glass-card-hover");
      if (card) {
        const rect = card.getBoundingClientRect();
        card.style.setProperty("--mouse-x", `${Math.round(mouseX - rect.left)}px`);
        card.style.setProperty("--mouse-y", `${Math.round(mouseY - rect.top)}px`);
      }
    };

    const onOver = (e) => {
      const target = e.target?.closest?.(interactiveSelector);
      const isInteractive = Boolean(target);
      dot.classList.toggle("is-hovering", isInteractive);
      ring.classList.toggle("is-hovering", isInteractive);
    };

    const onDown = () => {
      ring.classList.add("is-clicking");
    };

    const onUp = () => {
      ring.classList.remove("is-clicking");
    };

    const onLeave = () => {
      dot.classList.add("is-hidden");
      ring.classList.add("is-hidden");
    };

    const onEnter = () => {
      if (activated) {
        dot.classList.remove("is-hidden");
        ring.classList.remove("is-hidden");
      }
    };

    document.addEventListener("mousemove", onMove, { passive: true });
    document.addEventListener("mouseover", onOver, { passive: true });
    document.addEventListener("mousedown", onDown, { passive: true });
    document.addEventListener("mouseup", onUp, { passive: true });
    document.addEventListener("mouseleave", onLeave, { passive: true });
    document.addEventListener("mouseenter", onEnter, { passive: true });

    return () => {
      document.removeEventListener("mousemove", onMove);
      document.removeEventListener("mouseover", onOver);
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("mouseup", onUp);
      document.removeEventListener("mouseleave", onLeave);
      document.removeEventListener("mouseenter", onEnter);
      document.body.classList.remove("has-custom-cursor");
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, []);

  return (
    <>
      <div className="aurora-canvas" aria-hidden="true">
        <div className="aurora-blob aurora-blob-1" />
        <div className="aurora-blob aurora-blob-2" />
        <div className="aurora-blob aurora-blob-3" />
        <div className="aurora-blob aurora-blob-4" />
      </div>
      <canvas ref={canvasRef} id="particlesCanvas" aria-hidden="true" />
      <div className="aurora-grid" aria-hidden="true" />
      <div ref={dotRef} id="cgCursorDot" className="cg-cursor-dot" aria-hidden="true" />
      <div ref={ringRef} id="cgCursorRing" className="cg-cursor-ring" aria-hidden="true" />
    </>
  );
}
