"""Geographic distance calculation and OpenStreetMap Nominatim reverse geocoding (no paid API key)."""

import math
import requests
from translations import msg


def haversine_meters(lat1, lon1, lat2, lon2):
    """Calculate great-circle distance between two coordinates in meters."""
    r = 6371000.0
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    dphi = math.radians(float(lat2) - float(lat1))
    dlambda = math.radians(float(lon2) - float(lon1))
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def reverse_geocode(lat: float, lng: float, language: str = "en") -> dict:
    """Reverse geocode coordinates using OpenStreetMap Nominatim with graceful offline fallback."""
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={
                "format": "jsonv2",
                "lat": lat,
                "lon": lng,
                "accept-language": "ta,en" if language == "ta" else "en",
            },
            headers={"User-Agent": "CivicGuardAI/2.0 (Smart City Civic Management)"},
            timeout=8,
        )
        if resp.status_code == 200:
            data = resp.json()
            display = data.get("display_name")
            if display:
                return {
                    "configured": True,
                    "provider": "OpenStreetMap Nominatim",
                    "address": display[:250],
                    "message": "Address resolved via OpenStreetMap.",
                }
        return {
            "configured": True,
            "provider": "OpenStreetMap Nominatim",
            "address": None,
            "message": msg("maps_missing", language),
        }
    except requests.RequestException:
        return {
            "configured": False,
            "provider": "OpenStreetMap Nominatim",
            "address": None,
            "message": msg("maps_missing", language),
        }
