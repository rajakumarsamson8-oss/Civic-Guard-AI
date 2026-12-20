"""Centralized backend translations and civic categories for English and Tamil (தமிழ்)."""

SUPPORTED_CATEGORIES = [
    "Potholes and damaged roads",
    "Garbage accumulation",
    "Water leakage",
    "Drainage problems",
    "Broken streetlights",
    "Damaged public infrastructure",
    "Other civic issues",
]

# Accept both existing categories and Phase-1 prompt phrasing seamlessly
CATEGORY_ALIASES = {
    "road damage and potholes": "Potholes and damaged roads",
    "potholes and damaged roads": "Potholes and damaged roads",
    "garbage and waste dumping": "Garbage accumulation",
    "garbage accumulation": "Garbage accumulation",
    "water leakage": "Water leakage",
    "drainage problems": "Drainage problems",
    "streetlight failures": "Broken streetlights",
    "broken streetlights": "Broken streetlights",
    "public sanitation": "Damaged public infrastructure",
    "damaged public infrastructure": "Damaged public infrastructure",
    "other civic problems": "Other civic issues",
    "other civic issues": "Other civic issues",
}

MESSAGES = {
    "en": {
        "auth_required": "Authentication required. Please sign in.",
        "admin_required": "Administrator access is required for this resource.",
        "invalid_credentials": "Invalid email or password.",
        "account_disabled": "This account has been deactivated. Contact an administrator.",
        "email_exists": "An account with this email already exists.",
        "ai_unavailable": "AI analysis service is currently unavailable. You can still submit your complaint normally.",
        "maps_missing": "Reverse geocoding unavailable; enter address manually.",
        "complaint_submitted": "Complaint submitted successfully.",
        "verification_saved_resolved": "Thank you! Issue confirmed as resolved.",
        "verification_saved_reopened": "Feedback recorded. Complaint has been reopened for further repair.",
        "invalid_file": "Unsupported image file type. Allowed formats: JPG, PNG, WEBP.",
    },
    "ta": {
        "auth_required": "தயவுசெய்து உள்நுழையவும்.",
        "admin_required": "இந்தப் பகுதிக்கு நிர்வாகி அனுமதி தேவை.",
        "invalid_credentials": "தவறான மின்னஞ்சல் அல்லது கடவுச்சொல்.",
        "account_disabled": "இந்த கணக்கு முடக்கப்பட்டுள்ளது. நிர்வாகியைத் தொடர்பு கொள்ளவும்.",
        "email_exists": "இந்த மின்னஞ்சலில் ஏற்கனவே கணக்கு உள்ளது.",
        "ai_unavailable": "AI பகுப்பாய்வு சேவை இப்போது கிடைக்கவில்லை. ஆனால் உங்கள் புகாரைச் சாதாரணமாகச் சமர்ப்பிக்கலாம்.",
        "maps_missing": "முகவரி தேடல் கிடைக்கவில்லை; முகவரியை கைமுறையாக உள்ளிடவும்.",
        "complaint_submitted": "புகார் வெற்றிகரமாகப் பதிவு செய்யப்பட்டது.",
        "verification_saved_resolved": "நன்றி! பிரச்சினை தீர்க்கப்பட்டதாக உறுதிப்படுத்தப்பட்டது.",
        "verification_saved_reopened": "உங்கள் கருத்து பதிவு செய்யப்பட்டது. புகார் மீண்டும் திறக்கப்பட்டது.",
        "invalid_file": "ஆதரிக்கப்படாத கோப்பு வகை. JPG, PNG, WEBP மட்டுமே அனுமதிக்கப்படும்.",
    },
}


def normalize_submitted_category(raw: str | None) -> str | None:
    if not raw:
        return None
    key = raw.strip().lower()
    if key in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[key]
    for cat in SUPPORTED_CATEGORIES:
        if cat.lower() == key:
            return cat
    return None


def msg(key: str, lang: str = "en") -> str:
    lang_dict = MESSAGES.get(lang, MESSAGES["en"])
    return lang_dict.get(key) or MESSAGES["en"].get(key, key)
