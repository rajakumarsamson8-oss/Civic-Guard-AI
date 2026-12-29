import React, { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import L from "leaflet";
import { HeatLayer } from "leaflet.heat";
import { Crosshair, Flame, Layers } from "lucide-react";
import { SeverityBadge, StatusBadge } from "../components/Badges";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { CATEGORY_OPTIONS, useLanguage } from "../context/LanguageContext";
import { useToast } from "../context/ToastContext";
import { resolveApiUrl } from "../services/api";
import { complaintService } from "../services/complaintService";
import { intelligenceService } from "../services/intelligenceService";

const CATEGORY_COLORS = {
  "Potholes and damaged roads": "#0EA5E9",
  "Garbage accumulation": "#0D9488",
  "Water leakage": "#38BDF8",
  "Drainage problems": "#2563EB",
  "Broken streetlights": "#F59E0B",
  "Damaged public infrastructure": "#EF4444",
  "Other civic issues": "#14B8A6",
};

const HOTSPOT_COLORS = {
  CRITICAL: "#EF4444",
  HIGH: "#F97316",
  MODERATE: "#22D3EE",
};

function escapeHtml(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function isValidCoords(c) {
  const lat = Number(c?.latitude);
  const lng = Number(c?.longitude);
  return (
    c?.latitude !== null &&
    c?.longitude !== null &&
    c?.latitude !== "" &&
    c?.longitude !== "" &&
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  );
}

function severityIntensity(sev) {
  switch (String(sev || "").toUpperCase()) {
    case "CRITICAL":
      return 1.0;
    case "HIGH":
      return 0.75;
    case "MEDIUM":
      return 0.5;
    default:
      return 0.28;
  }
}

export default function MapPage() {
  const { isAdmin } = useAuth();
  const { lang, t } = useLanguage();
  const { showToast } = useToast();
  const [searchParams] = useSearchParams();

  const mapElRef = useRef(null);
  const mapRef = useRef(null);
  const canvasRendererRef = useRef(null);
  const markerLayerRef = useRef(null);
  const hotspotLayerRef = useRef(null);
  const heatLayerRef = useRef(null);
  const markerByRefIdRef = useRef({});
  const initialFitDoneRef = useRef(false);

  const [complaints, setComplaints] = useState([]);
  const [hotspots, setHotspots] = useState([]);
  const [selected, setSelected] = useState(null);
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [query, setQuery] = useState("");
  const [near, setNear] = useState(null);

  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showHotspots, setShowHotspots] = useState(true);
  const [heatUnsupported, setHeatUnsupported] = useState(false);
  const [tileError, setTileError] = useState(false);
  const [missingCoordsCount, setMissingCoordsCount] = useState(0);
  const [visibleLimit, setVisibleLimit] = useState(60);

  // Initialize Leaflet map once with Canvas renderer for large datasets
  useEffect(() => {
    if (!mapElRef.current || mapRef.current) return;

    const map = L.map(mapElRef.current, {
      center: [13.0827, 80.2707],
      zoom: 12,
      preferCanvas: true,
    });

    const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    });
    tiles.on("tileerror", () => setTileError(true));
    tiles.addTo(map);

    canvasRendererRef.current = L.canvas({ padding: 0.5 });
    hotspotLayerRef.current = L.layerGroup().addTo(map);
    markerLayerRef.current = L.layerGroup().addTo(map);

    try {
      heatLayerRef.current = new HeatLayer([], {
        radius: 30,
        blur: 22,
        maxZoom: 17,
        max: 1.0,
        minOpacity: 0.35,
      });
      if (showHeatmap) heatLayerRef.current.addTo(map);
    } catch {
      setHeatUnsupported(true);
    }

    mapRef.current = map;
    setTimeout(() => map.invalidateSize(), 150);

    return () => {
      map.remove();
      mapRef.current = null;
      markerLayerRef.current = null;
      hotspotLayerRef.current = null;
      heatLayerRef.current = null;
      canvasRendererRef.current = null;
    };
  }, []);

  // Load filtered complaints
  useEffect(() => {
    const timer = setTimeout(() => {
      complaintService
        .getMapData({
          category,
          status,
          severity,
          q: query,
          near_lat: near?.lat,
          near_lng: near?.lng,
        })
        .then((res) => {
          const items = Array.isArray(res.complaints) ? res.complaints : [];
          setComplaints(items);
          setVisibleLimit(60);
          setMissingCoordsCount(items.filter((c) => !isValidCoords(c)).length);
        })
        .catch((err) => showToast(err.message || "Failed to load map data.", "error"));
    }, 180);
    return () => clearTimeout(timer);
  }, [category, status, severity, query, near, showToast]);

  // Load Phase 7 Hotspots (RBAC-aware: approximate public grid vs admin precise clusters)
  useEffect(() => {
    let active = true;
    const loader = isAdmin
      ? intelligenceService.getAdminIntelligence()
      : intelligenceService.getPublicOverview(lang);

    loader
      .then((res) => {
        if (!active) return;
        setHotspots(Array.isArray(res?.hotspots) ? res.hotspots : []);
      })
      .catch(() => {
        if (active) setHotspots([]);
      });
    return () => {
      active = false;
    };
  }, [isAdmin, lang]);

  // Plot Canvas markers + HeatLayer + handle ?ref= auto-focus
  useEffect(() => {
    const map = mapRef.current;
    const markerLayer = markerLayerRef.current;
    if (!map || !markerLayer) return;

    markerLayer.clearLayers();
    markerByRefIdRef.current = {};

    const validItems = complaints.filter(isValidCoords);
    const boundsPts = [];
    const heatPts = [];

    validItems.forEach((c) => {
      const lat = Number(c.latitude);
      const lng = Number(c.longitude);
      boundsPts.push([lat, lng]);
      heatPts.push([lat, lng, severityIntensity(c.effective_severity)]);

      const marker = L.circleMarker([lat, lng], {
        renderer: canvasRendererRef.current,
        radius: c.effective_severity === "CRITICAL" ? 10 : 8,
        color: "#F8FAFC",
        weight: 2,
        fillColor: CATEGORY_COLORS[c.category] || "#22D3EE",
        fillOpacity: 0.92,
      });

      marker.bindPopup(
        `<strong>${escapeHtml(c.reference_id)}</strong><br/>` +
          `${escapeHtml(c.title)}<br/>` +
          `${escapeHtml(c.category)} · <b>${escapeHtml(c.effective_severity)}</b>`
      );
      marker.on("click", () => setSelected(c));
      marker.addTo(markerLayer);
      markerByRefIdRef.current[c.reference_id] = marker;
    });

    if (heatLayerRef.current) {
      try {
        heatLayerRef.current.setLatLngs(heatPts);
        const onMap = map.hasLayer(heatLayerRef.current);
        if (showHeatmap && !onMap) heatLayerRef.current.addTo(map);
        else if (!showHeatmap && onMap) map.removeLayer(heatLayerRef.current);
      } catch {
        setHeatUnsupported(true);
      }
    }

    const refTarget = searchParams.get("ref");
    if (refTarget) {
      const match = validItems.find((x) => x.reference_id === refTarget);
      if (match) {
        setSelected(match);
        map.setView([Number(match.latitude), Number(match.longitude)], 16);
        markerByRefIdRef.current[match.reference_id]?.openPopup();
        initialFitDoneRef.current = true;
        return;
      }
    }

    if (!initialFitDoneRef.current && boundsPts.length > 0) {
      map.fitBounds(L.latLngBounds(boundsPts), { padding: [32, 32], maxZoom: 14 });
      initialFitDoneRef.current = true;
    }
  }, [complaints, showHeatmap, searchParams]);

  // Render Phase 7 Hotspot Overlays
  useEffect(() => {
    const map = mapRef.current;
    const hsLayer = hotspotLayerRef.current;
    if (!map || !hsLayer) return;

    hsLayer.clearLayers();
    if (!showHotspots) return;

    hotspots.forEach((hs) => {
      const lat = Number(isAdmin ? hs.center_latitude : hs.approx_latitude);
      const lng = Number(isAdmin ? hs.center_longitude : hs.approx_longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;

      const color = HOTSPOT_COLORS[hs.risk_level] || "#22D3EE";
      const radiusM = isAdmin ? Number(hs.radius_meters || 350) : Math.max(550, Number(hs.radius_meters || 350));

      const ring = L.circle([lat, lng], {
        radius: radiusM,
        color,
        weight: 2,
        dashArray: "6 5",
        fillColor: color,
        fillOpacity: 0.14,
      });

      const refLine =
        isAdmin && hs.reference_ids?.length
          ? `<br/>Refs: ${escapeHtml(hs.reference_ids.join(", "))}`
          : "<br/><em>Approximate public hotspot zone</em>";

      ring.bindPopup(
        `<strong>${escapeHtml(hs.hotspot_id)} · ${escapeHtml(hs.risk_level)}</strong><br/>` +
          `${escapeHtml(hs.dominant_category)}<br/>` +
          `Complaints: ${Number(hs.complaint_count)} (Active: ${Number(hs.unresolved_count)})` +
          refLine
      );
      ring.addTo(hsLayer);
    });
  }, [hotspots, showHotspots, isAdmin]);

  const handleNearMe = () => {
    if (!navigator.geolocation) {
      showToast("Browser GPS not supported.", "warning");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const coords = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setNear(coords);
        mapRef.current?.setView([coords.lat, coords.lng], 14);
        showToast("Sorted by proximity to your GPS location.", "success");
      },
      () => showToast("Location permission denied or unavailable.", "warning")
    );
  };

  const visibleComplaints = useMemo(
    () => complaints.slice(0, visibleLimit),
    [complaints, visibleLimit]
  );

  return (
    <Layout title={t("nav_map")}>
      <div style={{ marginBottom: 20 }}>
        <h1 className="gradient-heading page-title">{t("map_title")}</h1>
        <p className="page-subtitle">{t("map_subtitle")}</p>
      </div>

      {/* Filters & Layer Toggles */}
      <section className="glass-card" style={{ marginBottom: 20, padding: 16 }}>
        <div className="map-filter-grid">
          <select className="form-select" aria-label="Filter by category" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">{t("map_all_categories")}</option>
            {CATEGORY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {lang === "ta" ? opt.labelTa : opt.labelEn}
              </option>
            ))}
          </select>

          <select className="form-select" aria-label="Filter by status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">{t("map_all_statuses")}</option>
            <option value="Submitted">{t("status_submitted")}</option>
            <option value="Pending">{t("status_pending")}</option>
            <option value="Under Review">{t("status_under_review")}</option>
            <option value="Assigned">{t("status_assigned")}</option>
            <option value="In Progress">{t("status_in_progress")}</option>
            <option value="Pending Verification">{t("status_pending_verification")}</option>
            <option value="Resolved">{t("status_resolved")}</option>
            <option value="Reopened">{t("status_reopened")}</option>
          </select>

          <select className="form-select" aria-label="Filter by severity" value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">{t("map_all_severities")}</option>
            <option value="LOW">LOW</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="HIGH">HIGH</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>

          <input
            className="form-control"
            type="text"
            aria-label={t("map_search_placeholder")}
            placeholder={t("map_search_placeholder")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginTop: 12 }}>
          <button
            type="button"
            className={`btn btn-sm ${showHeatmap ? "btn-primary" : "btn-glass"}`}
            onClick={() => setShowHeatmap((v) => !v)}
            disabled={heatUnsupported}
          >
            <Flame size={15} />
            <span>{showHeatmap ? t("map_heatmap_on") : t("map_heatmap_off")}</span>
          </button>

          <button
            type="button"
            className={`btn btn-sm ${showHotspots ? "btn-primary" : "btn-glass"}`}
            onClick={() => setShowHotspots((v) => !v)}
          >
            <Layers size={15} />
            <span>{showHotspots ? t("map_hotspots_on") : t("map_hotspots_off")}</span>
          </button>

          <button type="button" className="btn btn-glass btn-sm" onClick={handleNearMe}>
            <Crosshair size={15} />
            <span>{t("map_near_me")}</span>
          </button>
        </div>
      </section>

      <div className="map-layout">
        {/* Map + Legend */}
        <section className="glass-card" style={{ padding: 14 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10, flexWrap: "wrap", gap: 8 }}>
            <h2 style={{ fontSize: "1.05rem" }}>{t("map_live_title")}</h2>
            <span className="badge badge-progress">
              OpenStreetMap · {hotspots.length} Hotspot(s)
            </span>
          </div>

          <div ref={mapElRef} className="map-canvas-box" role="region" aria-label="Interactive Civic Map" />

          {tileError && (
            <div className="alert-banner warning" style={{ marginTop: 10, fontSize: "0.82rem" }}>
              {t("map_tile_offline")}
            </div>
          )}
          {missingCoordsCount > 0 && (
            <div className="alert-banner warning" style={{ marginTop: 10, fontSize: "0.82rem" }}>
              {t("map_missing_coords")} ({missingCoordsCount})
            </div>
          )}
          {heatUnsupported && (
            <div className="alert-banner warning" style={{ marginTop: 10, fontSize: "0.82rem" }}>
              Heatmap layer unavailable in this browser; markers remain active.
            </div>
          )}

          {/* Legend */}
          <div style={{ marginTop: 12, paddingTop: 12, borderTop: "1px solid var(--glass-border)" }}>
            <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "var(--text-secondary)", marginBottom: 8 }}>
              {t("map_legend_title")}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 10, fontSize: "0.76rem", color: "var(--text-secondary)" }}>
              {Object.entries(CATEGORY_COLORS).map(([cat, color]) => (
                <span key={cat} style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                  <span style={{ width: 10, height: 10, borderRadius: "50%", background: color, display: "inline-block" }} />
                  <span>{cat}</span>
                </span>
              ))}
            </div>
            <div style={{ fontSize: "0.75rem", color: "var(--accent-cyan)", marginTop: 6 }}>
              {isAdmin ? t("map_hotspot_admin_note") : t("map_hotspot_ring_note")}
            </div>
          </div>
        </section>

        {/* Complaint List & Selected Detail */}
        <section className="glass-card" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2 style={{ fontSize: "1.08rem" }}>{t("map_reported_issues")}</h2>
            <span className="badge badge-progress">
              {complaints.length} {t("map_reports_suffix")}
            </span>
          </div>

          {selected && (
            <div className="glass-card" style={{ padding: 12, borderColor: "var(--glass-border-glow)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                <strong style={{ color: "var(--accent-cyan)" }}>{selected.reference_id}</strong>
                <div style={{ display: "flex", gap: 6 }}>
                  <SeverityBadge severity={selected.effective_severity} />
                  <StatusBadge status={selected.status} />
                </div>
              </div>
              <div style={{ fontWeight: 700, marginTop: 6 }}>{selected.title}</div>
              <div style={{ fontSize: "0.8rem", color: "var(--accent-teal)", marginTop: 2 }}>{selected.category}</div>
              <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)", marginTop: 4 }}>{selected.description}</div>
              {isValidCoords(selected) && (
                <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginTop: 4 }}>
                  {Number(selected.latitude).toFixed(5)}, {Number(selected.longitude).toFixed(5)}
                  {selected.address ? ` · ${selected.address}` : ""}
                </div>
              )}
              {selected.before_image_url && (
                <img
                  src={resolveApiUrl(selected.before_image_url)}
                  alt="Complaint"
                  style={{ marginTop: 8, width: "100%", maxHeight: 140, objectFit: "cover", borderRadius: 10 }}
                />
              )}
            </div>
          )}

          <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 380, overflowY: "auto" }}>
            {complaints.length === 0 ? (
              <div className="alert-banner">{t("map_no_matches")}</div>
            ) : (
              <>
                {visibleComplaints.map((c) => (
                  <div
                    key={c.id}
                    className="glass-card glass-card-hover"
                    style={{ padding: 12, borderRadius: 14, cursor: "pointer" }}
                    onClick={() => {
                      setSelected(c);
                      if (isValidCoords(c) && mapRef.current) {
                        mapRef.current.setView([Number(c.latitude), Number(c.longitude)], 16);
                        markerByRefIdRef.current[c.reference_id]?.openPopup();
                      }
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                      <strong style={{ fontSize: "0.86rem", color: "var(--accent-cyan)" }}>{c.reference_id}</strong>
                      <SeverityBadge severity={c.effective_severity} />
                    </div>
                    <div style={{ fontWeight: 600, fontSize: "0.9rem", marginTop: 4 }}>{c.title}</div>
                    <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginTop: 3 }}>
                      {c.category} ·{" "}
                      {isValidCoords(c)
                        ? `${Number(c.latitude).toFixed(4)}, ${Number(c.longitude).toFixed(4)}`
                        : "GPS unavailable"}
                      {typeof c.distance_meters === "number" ? ` · ${Math.round(c.distance_meters)} m` : ""}
                    </div>
                  </div>
                ))}
                {complaints.length > visibleLimit && (
                  <button
                    type="button"
                    className="btn btn-glass btn-sm"
                    onClick={() => setVisibleLimit((v) => v + 60)}
                  >
                    {t("map_show_more")} ({complaints.length - visibleLimit} remaining)
                  </button>
                )}
              </>
            )}
          </div>
        </section>
      </div>
    </Layout>
  );
}
