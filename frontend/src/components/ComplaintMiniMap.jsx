import React, { useEffect, useRef } from "react";
import L from "leaflet";

export default function ComplaintMiniMap({ latitude, longitude, title }) {
  const ref = useRef(null);

  useEffect(() => {
    const lat = Number(latitude);
    const lng = Number(longitude);
    if (!ref.current || !Number.isFinite(lat) || !Number.isFinite(lng)) return;

    const map = L.map(ref.current, { center: [lat, lng], zoom: 15, zoomControl: true });
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap",
    }).addTo(map);

    const marker = L.circleMarker([lat, lng], {
      radius: 9,
      color: "#F8FAFC",
      weight: 2,
      fillColor: "#EF4444",
      fillOpacity: 0.95,
    }).addTo(map);
    if (title) marker.bindPopup(title);

    setTimeout(() => map.invalidateSize(), 120);
    return () => {
      map.remove();
    };
  }, [latitude, longitude, title]);

  return (
    <div
      ref={ref}
      style={{
        height: 185,
        width: "100%",
        borderRadius: 12,
        overflow: "hidden",
        border: "1px solid var(--glass-border)",
        background: "var(--input-bg)",
      }}
    />
  );
}
