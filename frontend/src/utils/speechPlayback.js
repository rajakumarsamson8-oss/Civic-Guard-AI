/** Browser-native Web Speech synthesis helper for Tamil (ta-IN) and English (en-IN) playback. */

const TAMIL_CHAR_RE = /[\u0B80-\u0BFF]/;

export function isSpeechPlaybackSupported() {
  return (
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof window.SpeechSynthesisUtterance !== "undefined"
  );
}

export function resolvePlaybackLang(text, preferredLang = "en") {
  if (text && TAMIL_CHAR_RE.test(text)) return "ta-IN";
  return preferredLang === "ta" ? "ta-IN" : "en-IN";
}

function selectVoice(voices, targetLocale) {
  if (!Array.isArray(voices) || voices.length === 0) return null;
  const prefix = targetLocale.toLowerCase().split("-")[0];
  const exact = voices.find((v) => (v.lang || "").toLowerCase() === targetLocale.toLowerCase());
  if (exact) return exact;
  return voices.find((v) => (v.lang || "").toLowerCase().startsWith(prefix)) || null;
}

export function stopSpeechPlayback() {
  if (typeof window !== "undefined" && "speechSynthesis" in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // ignore cancellation failure
    }
  }
}

export function speakText({ text, lang = "en", onStart, onEnd, onError }) {
  if (!isSpeechPlaybackSupported()) {
    onError?.("unsupported");
    return false;
  }

  const cleaned = String(text || "")
    .replace(/[•*#`]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!cleaned) {
    onEnd?.();
    return false;
  }

  stopSpeechPlayback();

  const targetLocale = resolvePlaybackLang(cleaned, lang);
  const utterance = new window.SpeechSynthesisUtterance(cleaned);
  utterance.lang = targetLocale;
  utterance.rate = targetLocale === "ta-IN" ? 0.96 : 1;

  const assignVoiceAndSpeak = () => {
    const voices = window.speechSynthesis.getVoices?.() || [];
    const chosen = selectVoice(voices, targetLocale);
    if (chosen) {
      utterance.voice = chosen;
    }
    utterance.onstart = () => onStart?.();
    utterance.onend = () => onEnd?.();
    utterance.onerror = () => onError?.("playback_error");
    window.speechSynthesis.speak(utterance);
  };

  const initialVoices = window.speechSynthesis.getVoices?.() || [];
  if (initialVoices.length === 0 && typeof window.speechSynthesis.addEventListener === "function") {
    let spoken = false;
    const onVoices = () => {
      if (spoken) return;
      spoken = true;
      window.speechSynthesis.removeEventListener("voiceschanged", onVoices);
      assignVoiceAndSpeak();
    };
    window.speechSynthesis.addEventListener("voiceschanged", onVoices);
    // Fallback if browser already populated voices without firing voiceschanged
    setTimeout(() => {
      if (!spoken) {
        spoken = true;
        window.speechSynthesis.removeEventListener("voiceschanged", onVoices);
        assignVoiceAndSpeak();
      }
    }, 180);
  } else {
    assignVoiceAndSpeak();
  }

  return true;
}
