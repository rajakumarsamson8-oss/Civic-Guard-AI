"""Centralized backend translations for English and Tamil (தமிழ்)."""

SUPPORTED_CATEGORIES = [
    "Potholes and damaged roads",
    "Garbage accumulation",
    "Water leakage",
    "Drainage problems",
    "Broken streetlights",
    "Damaged public infrastructure",
    "Other civic issues",
]

MESSAGES = {
    "en": {
        "auth_required": "Authentication required. Please sign in.",
        "admin_required": "Administrator access is required for this resource.",
        "invalid_credentials": "Invalid email or password.",
        "email_exists": "An account with this email already exists.",
        "gemini_missing": "Gemini AI API key is not configured on the server. Set GEMINI_API_KEY in .env to enable AI features.",
        "maps_missing": "Google Geocoding API key is not configured; enter address manually.",
        "complaint_submitted": "Complaint submitted successfully.",
        "verification_saved_resolved": "Thank you! Issue confirmed as resolved.",
        "verification_saved_reopened": "Feedback recorded. Complaint has been reopened for further repair.",
        "invalid_file": "Unsupported image file type. Allowed formats: JPG, PNG, WEBP.",
    },
    "ta": {
        "auth_required": "தயவுசெய்து உள்நுழையவும்.",
        "admin_required": "இந்தப் பகுதிக்கு நிர்வாகி அனுமதி தேவை.",
        "invalid_credentials": "தவறான மின்னஞ்சல் அல்லது கடவுச்சொல்.",
        "email_exists": "இந்த மின்னஞ்சலில் ஏற்கனவே கணக்கு உள்ளது.",
        "gemini_missing": "சேவையகத்தில் GEMINI_API_KEY அமைக்கப்படவில்லை. AI சேவைக்கு .env கோப்பில் அமைக்கவும்.",
        "maps_missing": "Google Geocoding API விசை அமைக்கப்படவில்லை; முகவரியை கைமுறையாக உள்ளிடவும்.",
        "complaint_submitted": "புகார் வெற்றிகரமாகப் பதிவு செய்யப்பட்டது.",
        "verification_saved_resolved": "நன்றி! பிரச்சினை தீர்க்கப்பட்டதாக உறுதிப்படுத்தப்பட்டது.",
        "verification_saved_reopened": "உங்கள் கருத்து பதிவு செய்யப்பட்டது. புகார் மீண்டும் திறக்கப்பட்டது.",
        "invalid_file": "ஆதரிக்கப்படாத கோப்பு வகை. JPG, PNG, WEBP மட்டுமே அனுமதிக்கப்படும்.",
    },
}


def msg(key, lang="en"):
    lang_dict = MESSAGES.get(lang, MESSAGES["en"])
    return lang_dict.get(key) or MESSAGES["en"].get(key, key)
