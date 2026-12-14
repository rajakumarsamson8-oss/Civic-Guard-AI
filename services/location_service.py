"""Geographic distance calculation and optional Google Geocoding API lookup."""

import math
import os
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


def reverse_geocode(lat, lng, language="en"):
    """Reverse geocode coordinates using Google Geocoding API if configured."""
    api_key = (
        os.environ.get("GOOGLE_GEOCODING_API_KEY")
        or os.environ.get("GOOGLE_MAPS_API_KEY")
        or ""
    ).strip()
    if not api_key:
        return {
            "configured": False,
            "address": None,
            "message": msg("maps_missing", language),
        }

    try:
        resp = requests.get(
            "https://maps.googleapis.com/maps/api/geocode/json",
            params={"latlng": f"{lat},{lng}", "key": api_key, "language": "ta" if language == "ta" else "en"},
            timeout=10,
        )
        data = resp.json()
        if data.get("status") == "OK" and data.get("results"):
            return {
                "configured": True,
                "address": data["results"][0].get("formatted_address"),
                "message": "Address resolved.",
            }
        return {
            "configured": True,
            "address": None,
            "message": f"Geocoding returned status: {data.get('status', 'UNKNOWN')}",
        }
    except requests.RequestException as exc:
        return {
            "configured": True,
            "address": None,
            "message": f"Reverse geocoding request failed: {exc}",
        }
