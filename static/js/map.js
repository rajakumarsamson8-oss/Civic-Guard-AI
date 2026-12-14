/**
 * CIVIC GUARD AI — OpenStreetMap + Leaflet
 * Uses only real complaint coordinates from the database.
 */
(function () {
  "use strict";

  let map = null;
  let markerLayer = null;
  let heatLayer = null;
  let heatmapVisible = true;
  let userCenter = null;
  let searchTimer = null;
  let firstLoad = true;
  let currentItems = [];

  const CATEGORY_COLORS = {
    "Potholes and damaged roads": "#22D3EE",
    "Garbage accumulation": "#A855F7",
    "Water leakage": "#38BDF8",
    "Drainage problems": "#8B5CF6",
    "Broken streetlights": "#F59E0B",
    "Damaged public infrastructure": "#EF4444",
    "Other civic issues": "#14B8A6"
  };

  function escape(value) {
    return window.CG_UI.escapeHtml(String(value ?? ""));
  }

  function validCoordinates(c) {
    const lat = Number(c.latitude);
    const lng = Number(c.longitude);

    return Number.isFinite(lat) &&
      Number.isFinite(lng) &&
      lat >= -90 && lat <= 90 &&
      lng >= -180 && lng <= 180 &&
      c.latitude !== null && c.longitude !== null &&
      c.latitude !== "" && c.longitude !== "";
  }

  function severityWeight(severity) {
    switch (String(severity || "").toUpperCase()) {
      case "CRITICAL": return 4;
      case "HIGH": return 3;
      case "MEDIUM": return 2;
      default: return 1;
    }
  }

  function buildQuery() {
    const params = new URLSearchParams();

    const category =
      document.getElementById("mapFilterCategory")?.value || "";
    const status =
      document.getElementById("mapFilterStatus")?.value || "";
    const severity =
      document.getElementById("mapFilterSeverity")?.value || "";
    const query =
      document.getElementById("mapSearchInput")?.value.trim() || "";

    if (category) params.set("category", category);
    if (status) params.set("status", status);
    if (severity) params.set("severity", severity);
    if (query) params.set("q", query);

    if (userCenter) {
      params.set("near_lat", userCenter.lat);
      params.set("near_lng", userCenter.lng);
    }

    return params.toString();
  }

  function initializeMap() {
    const canvas = document.getElementById("civicMapCanvas");

    if (!canvas || !window.L) {
      console.error("Leaflet or map container is missing.");
      if (canvas) {
        canvas.textContent = "Map library could not load. Check your internet connection.";
      }
      return false;
    }

    if (map) return true;

    map = L.map(canvas, {
      zoomControl: true,
      scrollWheelZoom: true
    }).setView([10.0425, 76.9462], 12);

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }).addTo(map);

    markerLayer = L.layerGroup().addTo(map);

    if (L.heatLayer) {
      heatLayer = L.heatLayer([], {
        radius: 35,
        blur: 25,
        maxZoom: 17,
        max: 4
      });

      if (heatmapVisible) {
        heatLayer.addTo(map);
      }
    } else {
      console.warn("Leaflet heat plugin did not load.");
    }

    setTimeout(() => map.invalidateSize(), 200);
    return true;
  }

  function showDetail(c) {
    const detail = document.getElementById("selectedIssueDetail");
    if (!detail) return;

    const latitude = Number(c.latitude);
    const longitude = Number(c.longitude);

    const imageUrl = typeof c.before_image_url === "string" &&
      /^(https?:\/\/|\/)/i.test(c.before_image_url)
      ? escape(c.before_image_url)
      : "";

    detail.style.display = "block";

    detail.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <strong style="color:var(--accent-cyan);">${escape(c.reference_id)}</strong>
        <div style="display:flex;gap:6px;">
          ${window.CG_UI.severityBadge(c.effective_severity)}
          ${window.CG_UI.statusBadge(c.status)}
        </div>
      </div>

      <div style="font-weight:700;margin-top:6px;">${escape(c.title)}</div>

      <div style="font-size:0.82rem;color:var(--text-secondary);margin-top:4px;">
        ${escape(c.category)}
      </div>

      <div style="font-size:0.84rem;margin-top:6px;">
        ${escape(c.description)}
      </div>

      ${validCoordinates(c) ? `
        <div style="font-size:0.78rem;color:var(--text-muted);margin-top:6px;">
          Coordinates: ${latitude.toFixed(5)}, ${longitude.toFixed(5)}
          ${c.address ? " · " + escape(c.address) : ""}
        </div>
      ` : ""}

      ${imageUrl ? `
        <img src="${imageUrl}" alt="Before complaint photo"
          style="margin-top:8px;width:100%;max-height:140px;object-fit:cover;border-radius:10px;border:1px solid var(--glass-border);">
      ` : ""}
    `;
  }

  function renderMarkers(items) {
    if (!map) return;

    markerLayer.clearLayers();

    const validItems = items.filter(validCoordinates);
    const heatPoints = [];

    validItems.forEach(c => {
      const lat = Number(c.latitude);
      const lng = Number(c.longitude);
      const color = CATEGORY_COLORS[c.category] || "#22D3EE";

      const marker = L.circleMarker([lat, lng], {
        radius: 9,
        color: "#F1F5F9",
        weight: 2,
        fillColor: color,
        fillOpacity: 0.95
      });

      const popup = `
        <strong>${escape(c.reference_id)}</strong><br>
        ${escape(c.title)}<br>
        ${escape(c.category)}<br>
        Severity: ${escape(c.effective_severity)}
      `;

      marker.bindPopup(popup);

      marker.on("click", () => showDetail(c));
      marker.addTo(markerLayer);

      heatPoints.push([lat, lng, severityWeight(c.effective_severity)]);
    });

    if (heatLayer) {
      heatLayer.setLatLngs(heatPoints);

      if (heatmapVisible && !map.hasLayer(heatLayer)) {
        heatLayer.addTo(map);
      } else if (!heatmapVisible && map.hasLayer(heatLayer)) {
        map.removeLayer(heatLayer);
      }
    }

    if (firstLoad && validItems.length > 0) {
      const bounds = L.latLngBounds(
        validItems.map(c => [Number(c.latitude), Number(c.longitude)])
      );
      map.fitBounds(bounds, { padding: [35, 35], maxZoom: 14 });
      firstLoad = false;
    }

    setTimeout(() => map.invalidateSize(), 100);
  }

  function renderComplaintList(items) {
    const listEl = document.getElementById("mapIssuesList");
    const countEl = document.getElementById("mapCount");

    if (!listEl || !countEl) return;

    countEl.textContent = items.length;

    if (items.length === 0) {
      listEl.innerHTML = `
        <div class="alert-banner">
          No complaints match the current filters or no complaints have been reported yet.
        </div>
      `;
      return;
    }

    listEl.innerHTML = items.map((c, index) => `
      <div class="glass-card glass-card-hover"
           data-idx="${index}"
           style="padding:12px;border-radius:14px;cursor:pointer;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
          <strong style="font-size:0.86rem;color:var(--accent-cyan);">
            ${escape(c.reference_id)}
          </strong>
          ${window.CG_UI.severityBadge(c.effective_severity)}
        </div>

        <div style="font-weight:600;font-size:0.9rem;margin-top:4px;">
          ${escape(c.title)}
        </div>

        <div style="font-size:0.78rem;color:var(--text-secondary);margin-top:3px;">
          ${escape(c.category)}
          ${validCoordinates(c)
            ? ` · ${Number(c.latitude).toFixed(4)}, ${Number(c.longitude).toFixed(4)}`
            : " · Location unavailable"}
          ${typeof c.distance_meters === "number"
            ? ` · ${Math.round(c.distance_meters)} m away`
            : ""}
        </div>
      </div>
    `).join("");

    listEl.querySelectorAll("[data-idx]").forEach(card => {
      card.addEventListener("click", () => {
        const item = items[Number(card.dataset.idx)];
        if (!item) return;

        showDetail(item);

        if (map && validCoordinates(item)) {
          const position = [Number(item.latitude), Number(item.longitude)];
          map.setView(position, 16);
          markerLayer.eachLayer(marker => {
            if (marker.getLatLng &&
                marker.getLatLng().lat === position[0] &&
                marker.getLatLng().lng === position[1]) {
              marker.openPopup();
            }
          });
        }
      });
    });
  }

  async function loadMapData() {
    if (!initializeMap()) return;

    try {
      const query = buildQuery();
      const endpoint = "/api/complaints/map-data" +
        (query ? "?" + query : "");

      const data = await window.CG_UI.apiJson(endpoint);
      const items = Array.isArray(data.complaints) ? data.complaints : [];

      currentItems = items;

      renderComplaintList(items);
      renderMarkers(items);

      const validItems = items.filter(validCoordinates);

      if (items.length > 0 && validItems.length === 0) {
        window.CG_UI.showToast(
          "Complaints were found, but none have valid GPS coordinates.",
          "warning"
        );
      }

      const urlParams = new URLSearchParams(window.location.search);
      const refTarget = urlParams.get("ref");

      if (refTarget) {
        const match = items.find(item => item.reference_id === refTarget);
        if (match) {
          showDetail(match);

          if (validCoordinates(match)) {
            map.setView(
              [Number(match.latitude), Number(match.longitude)],
              16
            );
          }
        }
      }
    } catch (err) {
      console.error("Map data loading failed:", err);
      window.CG_UI.showToast(
        err.message || "Unable to load complaint map data.",
        "error"
      );
    }
  }

  function enableFilters() {
    [
      "mapFilterCategory",
      "mapFilterStatus",
      "mapFilterSeverity"
    ].forEach(id => {
      document.getElementById(id)?.addEventListener("change", loadMapData);
    });

    document.getElementById("mapSearchInput")?.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadMapData, 350);
    });

    document.getElementById("toggleHeatmapBtn")?.addEventListener("click", () => {
      heatmapVisible = !heatmapVisible;

      if (heatLayer && map) {
        if (heatmapVisible) {
          heatLayer.addTo(map);
        } else {
          map.removeLayer(heatLayer);
        }
      }

      window.CG_UI.showToast(
        `Heatmap ${heatmapVisible ? "enabled" : "hidden"}`,
        "info"
      );
    });

    document.getElementById("nearMeBtn")?.addEventListener("click", () => {
      if (!navigator.geolocation) {
        window.CG_UI.showToast(
          "Your browser does not support GPS location.",
          "warning"
        );
        return;
      }

      window.CG_UI.showToast("Requesting your location...", "info");

      navigator.geolocation.getCurrentPosition(
        position => {
          userCenter = {
            lat: position.coords.latitude,
            lng: position.coords.longitude
          };

          map.setView([userCenter.lat, userCenter.lng], 14);
          loadMapData();

          window.CG_UI.showToast(
            "Using your current GPS location.",
            "success"
          );
        },
        error => {
          const message = error.code === 1
            ? "Location permission denied. Allow location access in your browser."
            : error.code === 2
              ? "Your current location is unavailable."
              : "GPS request timed out. Please try again.";

          window.CG_UI.showToast(message, "warning");
        },
        {
          enableHighAccuracy: true,
          timeout: 15000,
          maximumAge: 30000
        }
      );
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (!window.CG_UI) {
      console.error("Civic Guard UI helpers are missing.");
      return;
    }

    if (!initializeMap()) return;

    enableFilters();
    loadMapData();
  });
}) ();
