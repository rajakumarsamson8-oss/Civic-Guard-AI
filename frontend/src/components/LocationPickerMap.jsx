import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";

export default function LocationPickerMap({ latitude, longitude, onSelectLocation }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const markerRef = useRef(null);
  const [tileWarning, setTileWarning] = useState(false);

  const hasCoords = Number.isFinite(Number(latitude)) && Number.isFinite(Number(longitude));
  const initialCenter = hasCoords ? [Number(latitude), Number(longitude)] : [13.0827, 80.2707];

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: initialCenter,
      zoom: hasCoords ? 15 : 12,
      zoomControl: true,
    });

    const tileLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    });

    tileLayer.on("tileerror", () => {
      setTileWarning(true);
    });
    tileLayer.addTo(map);

    map.on("click", (e) => {
      onSelectLocation(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)));
    });

    mapRef.current = map;
    setTimeout(() => map.invalidateSize(), 150);

    return () => {
      map.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !hasCoords) return;

    const lat = Number(latitude);
    const lng = Number(longitude);

    if (!markerRef.current) {
      const marker = L.circleMarker([lat, lng], {
        radius: 10,
        color: "#F8FAFC",
        weight: 2.5,
        fillColor: "#22D3EE",
        fillOpacity: 0.95,
      }).addTo(map);
      markerRef.current = marker;
    } else {
      markerRef.current.setLatLng([lat, lng]);
    }
    map.setView([lat, lng], Math.max(map.getZoom(), 15));
  }, [latitude, longitude, hasCoords]);

  return (
    <div>
      <div
        ref={containerRef}
        style={{
          height: 230,
          width: "100%",
          borderRadius: 14,
          overflow: "hidden",
          border: "1px solid var(--glass-border)",
          background: "var(--input-bg)",
        }}
      />
      <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", marginTop: 6 }}>
        Click anywhere on the OpenStreetMap to adjust the complaint pin.
        {tileWarning && " (Map tiles unavailable offline — GPS and manual coordinates still work.)"}
      </div>
    </div>
  );
}
