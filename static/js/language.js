/**
 * CIVIC GUARD AI — Centralized Bilingual Dictionary (English & Tamil / தமிழ்)
 * Preserves user-submitted original complaint descriptions untranslated by default.
 */
(function () {
  const TRANSLATIONS = {
    en: {
      app_name: "CIVIC GUARD AI",
      app_tagline: "Smart City Civic Intelligence",
      nav_section_citizen: "Citizen Portal",
      nav_section_ai: "AI & Intelligence",
      nav_section_admin: "Governance",
      nav_home: "Home Dashboard",
      nav_report: "Report a Complaint",
      nav_ai_detection: "AI Image Detection",
      nav_map: "Live Civic Map",
      nav_chatbot: "Civic AI Chatbot",
      nav_my_reports: "My Reports",
      nav_verification: "Complaint Verification",
      nav_leaderboard: "Civic Points & Leaderboard",
      nav_profile: "User Profile",
      nav_admin: "Admin Dashboard",
      nav_login: "Sign In",
      nav_register: "Create Account",
      nav_logout: "Sign Out",

      theme_dark: "Dark",
      theme_light: "Light",
      quick_report: "Quick Report",
      welcome_title: "Smart City Civic Command",
      welcome_subtitle: "Report infrastructure issues, classify problems with Gemini Vision, verify repairs, and earn civic rewards.",
      stat_total_complaints: "Total Complaints",
      stat_pending: "Pending Review",
      stat_in_progress: "In Progress",
      stat_resolved: "Resolved Issues",
      stat_civic_points: "My Civic Points",
      recent_activity: "Recent Civic Activity",
      nearby_mini_map: "Nearby Civic Issues",
      workflow_title: "How Civic Guard AI Works",
      no_complaints_yet: "No complaints have been reported yet. Be the first citizen to submit a real issue.",

      report_title: "Report a Civic Complaint",
      report_subtitle: "Upload a photo, capture GPS location, let AI inspect severity, and check for nearby duplicates.",
      label_title: "Issue Title",
      label_category: "Complaint Category",
      label_description: "Detailed Description",
      label_photo: "Evidence Photograph",
      label_location: "GPS Location & Address",
      btn_detect_gps: "Detect My GPS Location",
      btn_analyze_ai: "Analyze with Civic Guard AI",
      btn_check_duplicates: "Check Nearby Duplicates",
      btn_submit_complaint: "Submit Complaint",
      gps_permission_note: "Location is accessed only when you click Detect GPS and grant browser permission.",
      ai_disclaimer: "AI severity and category are advisory suggestions. You may review and edit before submitting.",

      cat_pothole: "Potholes and damaged roads",
      cat_garbage: "Garbage accumulation",
      cat_water: "Water leakage",
      cat_drainage: "Drainage problems",
      cat_streetlight: "Broken streetlights",
      cat_infra: "Damaged public infrastructure",
      cat_other: "Other civic issues",

      sev_low: "LOW",
      sev_medium: "MEDIUM",
      sev_high: "HIGH",
      sev_critical: "CRITICAL",

      status_pending: "Pending",
      status_in_progress: "In Progress",
      status_pending_verification: "Pending Verification",
      status_resolved: "Resolved",
      status_reopened: "Reopened",

      ai_page_title: "AI Image Detection & Severity Lab",
      ai_page_subtitle: "Upload a civic problem photo for real-time Gemini Vision categorization and advisory severity scoring.",
      ai_upload_prompt: "Drop an image here or click to browse (JPG, PNG, WEBP up to 8 MB)",
      ai_detected_issue: "Detected Issue",
      ai_confidence: "Confidence Score",
      ai_recommended_action: "Recommended Action",
      ai_severity_reason: "Severity Reasoning",
      ai_use_in_report: "Proceed to Report Form",

      map_title: "Live Civic Issue Heatmap",
      map_subtitle: "Real-time database coordinates, category markers, severity filters, and Google Maps concentration heatmap.",
      filter_category: "Category",
      filter_status: "Status",
      filter_severity: "Severity",
      filter_all: "All",
      search_location_placeholder: "Search area or address...",

      chatbot_title: "Civic AI Assistant",
      chatbot_subtitle: "Ask in English or Tamil (தமிழ்) about reporting, categories, status tracking, or civic guidelines.",
      chatbot_placeholder: "Ask in English or தமிழ்...",
      chatbot_send: "Send",

      reports_title: "My Submitted Reports",
      reports_subtitle: "Track live progress, AI classifications, department assignments, and repair updates.",

      verify_title: "Before & After Complaint Verification",
      verify_subtitle: "Compare original and after-repair photographs side by side and confirm if the issue is truly resolved.",
      btn_issue_resolved: "Issue Resolved",
      btn_issue_not_resolved: "Issue Not Resolved",
      label_original_photo: "Before (Citizen Report)",
      label_repair_photo: "After (Department Repair)",

      leaderboard_title: "Civic Points & Leaderboard",
      leaderboard_subtitle: "Earn points for valid civic reports, verified resolutions, and helpful repair confirmations.",
      points_rule_1: "Valid complaint submitted: +10 pts",
      points_rule_2: "Verified issue confirmed: +20 pts",
      points_rule_3: "Helpful citizen verification: +5 pts",

      profile_title: "Citizen Profile & Preferences",
      admin_title: "Municipal Admin Command Center",
      admin_subtitle: "Review complaints, override advisory AI severity, assign departments, upload repair photos, and monitor analytics."
    },
    ta: {
      app_name: "சிவிக் கார்ட் AI",
      app_tagline: "ஸ்மார்ட் நகர குடிமக்கள் தளம்",
      nav_section_citizen: "குடிமக்கள் சேவை",
      nav_section_ai: "AI மற்றும் நுண்ணறிவு",
      nav_section_admin: "நிர்வாகம்",
      nav_home: "முகப்பு பலகை",
      nav_report: "புகார் பதிவு செய்க",
      nav_ai_detection: "AI புகைப்பட பகுப்பாய்வு",
      nav_map: "நேரடி நகர வரைபடம்",
      nav_chatbot: "சிவிக் AI உதவியாளர்",
      nav_my_reports: "எனது புகார்கள்",
      nav_verification: "புகார் சரிபார்ப்பு",
      nav_leaderboard: "குடிமை புள்ளிகள் & பட்டியல்",
      nav_profile: "பயனர் சுயவிவரம்",
      nav_admin: "நிர்வாகி பலகை",
      nav_login: "உள்நுழைக",
      nav_register: "கணக்கு உருவாக்கு",
      nav_logout: "வெளியேறு",

      theme_dark: "இருள்",
      theme_light: "ஒளி",
      quick_report: "விரைவு புகார்",
      welcome_title: "ஸ்மார்ட் நகர குடிமைக் கட்டுப்பாட்டு மையம்",
      welcome_subtitle: "பொதுப் பிரச்சினைகளைப் புகாரளிக்கவும், Gemini AI மூலம் வகைப்படுத்தவும், பழுதுபார்ப்பைச் சரிபார்க்கவும்.",
      stat_total_complaints: "மொத்த புகார்கள்",
      stat_pending: "நிலுவையில் உள்ளவை",
      stat_in_progress: "நடவடிக்கையில்",
      stat_resolved: "தீர்க்கப்பட்டவை",
      stat_civic_points: "எனது குடிமைப் புள்ளிகள்",
      recent_activity: "சமீபத்திய செயல்பாடுகள்",
      nearby_mini_map: "அருகிலுள்ள புகார்கள்",
      workflow_title: "சிவிக் கார்ட் AI செயல்படும் விதம்",
      no_complaints_yet: "இதுவரை புகார்கள் எதுவும் பதிவு செய்யப்படவில்லை. முதல் புகாரைப் பதிவு செய்யுங்கள்.",

      report_title: "புதிய புகார் பதிவு செய்க",
      report_subtitle: "புகைப்படம் பதிவேற்றவும், GPS இடத்தைப் பெறவும், AI தீவிரத்தை அறியவும், நகல் புகார்களைச் சரிபார்க்கவும்.",
      label_title: "புகாரின் தலைப்பு",
      label_category: "புகார் வகை",
      label_description: "விரிவான விளக்கம்",
      label_photo: "ஆதாரப் புகைப்படம்",
      label_location: "GPS இருப்பிடம் & முகவரி",
      btn_detect_gps: "எனது GPS இருப்பிடத்தைக் கண்டறி",
      btn_analyze_ai: "Gemini AI மூலம் ஆய்வு செய்",
      btn_check_duplicates: "அருகிலுள்ள ஒத்த புகார்களைச் சரிபார்",
      btn_submit_complaint: "புகாரைச் சமர்ப்பி",
      gps_permission_note: "நீங்கள் அனுமதி அளித்த பிறகே உலாவியின் GPS இருப்பிடம் பெறப்படும்.",
      ai_disclaimer: "AI வகைப்பாடும் தீவிரமும் ஆலோசனை மட்டுமே. சமர்ப்பிக்கும் முன் நீங்களே திருத்தலாம்.",

      cat_pothole: "குழிகள் மற்றும் சேதமடைந்த சாலைகள்",
      cat_garbage: "குப்பைக் குவியல்",
      cat_water: "குடிநீர் கசிவு",
      cat_drainage: "வடிகால் பிரச்சினைகள்",
      cat_streetlight: "பழுதடைந்த தெருவிளக்குகள்",
      cat_infra: "சேதமடைந்த பொது உட்கட்டமைப்பு",
      cat_other: "பிற குடிமைப் பிரச்சினைகள்",

      sev_low: "குறைவு",
      sev_medium: "நடுத்தரம்",
      sev_high: "அதிகம்",
      sev_critical: "அவசரம்",

      status_pending: "நிலுவையில்",
      status_in_progress: "நடவடிக்கையில்",
      status_pending_verification: "சரிபார்ப்பு நிலுவையில்",
      status_resolved: "தீர்க்கப்பட்டது",
      status_reopened: "மீண்டும் திறக்கப்பட்டது",

      ai_page_title: "AI புகைப்படம் மற்றும் தீவிரம் ஆய்வுக் கூடம்",
      ai_page_subtitle: "பொதுப் பிரச்சினைப் புகைப்படத்தைப் பதிவேற்றி Gemini Vision பகுப்பாய்வைப் பெறுங்கள்.",
      ai_upload_prompt: "புகைப்படத்தை இங்கே இழுக்கவும் அல்லது தேர்ந்தெடுக்கவும் (JPG, PNG, WEBP - 8 MB வரை)",
      ai_detected_issue: "கண்டறியப்பட்ட பிரச்சினை",
      ai_confidence: "நம்பகத்தன்மை மதிப்பெண்",
      ai_recommended_action: "பரிந்துரைக்கப்பட்ட நடவடிக்கை",
      ai_severity_reason: "தீவிரத்திற்கான காரணம்",
      ai_use_in_report: "புகார் படிவத்திற்குச் செல்லவும்",

      map_title: "நேரடி நகரப் பிரச்சினை வரைபடம்",
      map_subtitle: "தரவுத்தளத்தில் உள்ள உண்மையான புகார் இடங்கள், வகை குறியீடுகள் மற்றும் Google Maps வெப்ப வரைபடம்.",
      filter_category: "வகை",
      filter_status: "நிலை",
      filter_severity: "தீவிரம்",
      filter_all: "அனைத்தும்",
      search_location_placeholder: "இடம் அல்லது முகவரியைத் தேடுக...",

      chatbot_title: "சிவிக் AI உதவியாளர்",
      chatbot_subtitle: "புகார் பதிவு, வகைகள், புகார் நிலை குறித்து தமிழ் அல்லது ஆங்கிலத்தில் கேளுங்கள்.",
      chatbot_placeholder: "தமிழ் அல்லது ஆங்கிலத்தில் கேளுங்கள்...",
      chatbot_send: "அனுப்பு",

      reports_title: "எனது சமர்ப்பித்த புகார்கள்",
      reports_subtitle: "புகாரின் நிலை, AI பகுப்பாய்வு, துறை ஒதுக்கீடு மற்றும் பழுதுபார்ப்பு விவரங்களைக் காண்க.",

      verify_title: "முன் மற்றும் பின் புகார் சரிபார்ப்பு",
      verify_subtitle: "அசல் புகைப்படத்தையும் பழுதுபார்த்த பின் எடுத்த புகைப்படத்தையும் ஒப்பிட்டுத் தீர்வை உறுதி செய்யவும்.",
      btn_issue_resolved: "பிரச்சினை தீர்க்கப்பட்டது",
      btn_issue_not_resolved: "பிரச்சினை தீர்க்கப்படவில்லை",
      label_original_photo: "முன் (குடிமக்கள் புகார்)",
      label_repair_photo: "பின் (துறை பழுதுபார்ப்பு)",

      leaderboard_title: "குடிமைப் புள்ளிகள் & முன்னணிப் பட்டியல்",
      leaderboard_subtitle: "செல்லுபடியாகும் புகார்கள் மற்றும் பயனுள்ள சரிபார்ப்புகளுக்குப் புள்ளிகள் பெறுங்கள்.",
      points_rule_1: "செல்லுபடியாகும் புகார்: +10 புள்ளிகள்",
      points_rule_2: "உறுதிப்படுத்தப்பட்ட தீர்வு: +20 புள்ளிகள்",
      points_rule_3: "பயனுள்ள சரிபார்ப்பு: +5 புள்ளிகள்",

      profile_title: "குடிமக்கள் சுயவிவரம் & விருப்பங்கள்",
      admin_title: "நகராட்சி நிர்வாகக் கட்டுப்பாட்டு மையம்",
      admin_subtitle: "புகார்களை ஆய்வு செய்தல், AI தீவிரத்தை மாற்றுதல், துறை ஒதுக்கீடு மற்றும் பழுதுபார்ப்பு புகைப்படம் பதிவேற்றல்."
    }
  };

  function getLanguage() {
    return localStorage.getItem("cg_lang") || window.__CG_INITIAL_LANG__ || "en";
  }

  function t(key, fallback) {
    const lang = getLanguage();
    return (TRANSLATIONS[lang] && TRANSLATIONS[lang][key]) || TRANSLATIONS.en[key] || fallback || key;
  }

  function applyTranslations(lang) {
    const chosen = TRANSLATIONS[lang] ? lang : "en";
    document.documentElement.lang = chosen === "ta" ? "ta" : "en";
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      const val = (TRANSLATIONS[chosen] && TRANSLATIONS[chosen][key]) || TRANSLATIONS.en[key];
      if (val) el.textContent = val;
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      const key = el.getAttribute("data-i18n-placeholder");
      const val = (TRANSLATIONS[chosen] && TRANSLATIONS[chosen][key]) || TRANSLATIONS.en[key];
      if (val) el.setAttribute("placeholder", val);
    });
    document.querySelectorAll(".lang-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.lang === chosen);
    });
  }

  async function setLanguage(lang, persistToServer = true) {
    const chosen = TRANSLATIONS[lang] ? lang : "en";
    localStorage.setItem("cg_lang", chosen);
    applyTranslations(chosen);
    window.dispatchEvent(new CustomEvent("cg:languageChanged", { detail: { lang: chosen } }));
    if (persistToServer && window.__CG_USER__ && window.__CG_USER__.authenticated) {
      try {
        await fetch("/api/auth/preferences", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ preferred_language: chosen })
        });
      } catch (_) {}
    }
  }

  window.CG_I18N = { TRANSLATIONS, getLanguage, setLanguage, applyTranslations, t };

  document.addEventListener("DOMContentLoaded", () => {
    applyTranslations(getLanguage());
    document.querySelectorAll(".lang-btn").forEach((btn) => {
      btn.addEventListener("click", () => setLanguage(btn.dataset.lang));
    });
  });
})();
