"""Duplicate complaint detection using category, Haversine distance, and text similarity."""

from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import os
import re
from models import Complaint
from services.location_service import haversine_meters


def _tokenize(text):
    return set(re.findall(r"[a-z0-9\u0B80-\u0BFF]{2,}", (text or "").lower()))


def compute_text_similarity(text_a, text_b):
    """Blend token Jaccard overlap with SequenceMatcher ratio for robust comparison."""
    a = (text_a or "").strip().lower()
    b = (text_b or "").strip().lower()
    if not a or not b:
        return 0.0
    tokens_a = _tokenize(a)
    tokens_b = _tokenize(b)
    jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b) if (tokens_a | tokens_b) else 0.0
    seq = SequenceMatcher(None, a, b).ratio()
    return round(0.6 * jaccard + 0.4 * seq, 3)


def find_possible_duplicates(category, description, latitude, longitude):
    """Find recent complaints with same category within configurable distance and similarity."""
    radius_m = float(os.environ.get("DUPLICATE_RADIUS_METERS", "250"))
    window_days = int(os.environ.get("DUPLICATE_WINDOW_DAYS", "14"))
    sim_threshold = float(os.environ.get("DUPLICATE_SIMILARITY_THRESHOLD", "0.45"))

    cutoff = datetime.now(timezone.utc) - timedelta(days=window_days)
    candidates = (
        Complaint.query
        .filter(Complaint.category == category)
        .filter(Complaint.created_at >= cutoff.replace(tzinfo=None))
        .filter(Complaint.is_duplicate.is_(False))
        .all()
    )

    matches = []
    for c in candidates:
        dist = haversine_meters(latitude, longitude, c.latitude, c.longitude)
        if dist > radius_m:
            continue
        sim = compute_text_similarity(description, f"{c.title} {c.description}")
        if sim >= sim_threshold or dist <= min(60.0, radius_m * 0.35):
            matches.append({
                "id": c.id,
                "reference_id": c.reference_id,
                "title": c.title,
                "category": c.category,
                "status": c.status,
                "distance_meters": round(dist, 1),
                "similarity": sim,
            })

    matches.sort(key=lambda x: (x["distance_meters"], -x["similarity"]))
    short_cat = category.lower().split(" and ")[0]
    warning = (
        f"Similar {short_cat} complaint already reported near this location."
        if matches
        else None
    )
    return {"duplicates": matches, "warning_message": warning}
