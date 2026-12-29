import React, { useEffect, useRef, useState } from "react";
import { Check, Mic, MicOff, Trash2 } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";

function getSpeechRecognitionCtor() {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export default function VoiceAssistantInput({ onAppendText, onLanguageChange, compact = false }) {
  const { lang, t } = useLanguage();
  const recognitionRef = useRef(null);
  const baseTranscriptRef = useRef("");
  const manualStopRef = useRef(false);

  const [speechLang, setSpeechLang] = useState(() => (lang === "ta" ? "ta-IN" : "en-IN"));
  const [status, setStatus] = useState("idle"); // idle | listening | processing | error
  const [errorMsg, setErrorMsg] = useState("");
  const [transcript, setTranscript] = useState("");
  const [interimText, setInterimText] = useState("");

  const supported = Boolean(getSpeechRecognitionCtor());

  // Automatically follow application language changes
  useEffect(() => {
    setSpeechLang(lang === "ta" ? "ta-IN" : "en-IN");
  }, [lang]);

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // ignore cleanup error
        }
        recognitionRef.current = null;
      }
    };
  }, []);

  const handleStart = () => {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      setStatus("error");
      setErrorMsg(t("voice_unsupported"));
      return;
    }

    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch {
        // ignore stale instance
      }
      recognitionRef.current = null;
    }

    setErrorMsg("");
    setInterimText("");
    baseTranscriptRef.current = transcript.trim();
    manualStopRef.current = false;

    try {
      const rec = new Ctor();
      rec.lang = speechLang;
      rec.continuous = true;
      rec.interimResults = true;
      rec.maxAlternatives = 1;

      rec.onstart = () => {
        setStatus("listening");
      };

      rec.onresult = (event) => {
        let sessionFinal = "";
        let sessionInterim = "";
        for (let i = 0; i < event.results.length; i += 1) {
          const piece = (event.results[i]?.[0]?.transcript || "").trim();
          if (!piece) continue;
          if (event.results[i].isFinal) {
            sessionFinal += `${piece} `;
          } else {
            sessionInterim += `${piece} `;
          }
        }
        const mergedFinal = [baseTranscriptRef.current, sessionFinal.trim()]
          .filter(Boolean)
          .join(" ")
          .trim();
        setTranscript(mergedFinal);
        setInterimText(sessionInterim.trim());
        setStatus("listening");
      };

      rec.onerror = (event) => {
        const code = event?.error || "";
        if (manualStopRef.current && (code === "aborted" || code === "no-speech")) {
          setStatus("idle");
          setInterimText("");
          return;
        }
        if (code === "not-allowed" || code === "service-not-allowed") {
          setErrorMsg(t("voice_perm_denied"));
        } else if (code === "no-speech") {
          setErrorMsg(t("voice_no_speech"));
        } else if (code === "audio-capture") {
          setErrorMsg(t("voice_no_mic"));
        } else if (code === "network") {
          setErrorMsg(t("voice_network_err"));
        } else {
          setErrorMsg(t("voice_error_generic"));
        }
        setStatus("error");
        setInterimText("");
      };

      rec.onend = () => {
        setInterimText("");
        setStatus((prev) => (prev === "error" ? "error" : "idle"));
        recognitionRef.current = null;
      };

      recognitionRef.current = rec;
      rec.start();
    } catch {
      setStatus("error");
      setErrorMsg(t("voice_error_generic"));
    }
  };

  const handleStop = () => {
    manualStopRef.current = true;
    if (recognitionRef.current) {
      setStatus("processing");
      try {
        recognitionRef.current.stop();
      } catch {
        setStatus("idle");
      }
    } else {
      setStatus("idle");
    }
  };

  const handleAppend = () => {
    const clean = [transcript.trim(), interimText.trim()].filter(Boolean).join(" ").trim();
    if (!clean) return;
    onAppendText(clean);
    baseTranscriptRef.current = "";
    setTranscript("");
    setInterimText("");
  };

  const handleClear = () => {
    baseTranscriptRef.current = "";
    setTranscript("");
    setInterimText("");
    setErrorMsg("");
    if (status === "error") setStatus("idle");
  };

  const combinedPreview = [transcript, interimText].filter(Boolean).join(" ");

  return (
    <div
      className="glass-card"
      style={{
        padding: compact ? 12 : 14,
        borderRadius: 14,
        marginBottom: 12,
        borderColor: status === "listening" ? "rgba(34, 211, 238, 0.55)" : "var(--glass-border)",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Mic size={16} color={status === "listening" ? "#22D3EE" : "#94A3B8"} />
          <strong style={{ fontSize: "0.84rem" }}>{t("voice_title")}</strong>
          <span
            className={`badge ${
              status === "listening"
                ? "badge-progress"
                : status === "processing"
                  ? "badge-verify"
                  : status === "error"
                    ? "badge-critical"
                    : "badge-low"
            }`}
          >
            {status === "listening"
              ? t("voice_listening")
              : status === "processing"
                ? t("voice_processing")
                : status === "error"
                  ? "Error"
                  : t("voice_ready")}
          </span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
          <select
            className="form-select form-control-sm"
            aria-label="Voice recognition language"
            style={{ width: "auto", minWidth: 142 }}
            value={speechLang}
            onChange={(e) => {
              const next = e.target.value;
              setSpeechLang(next);
              onLanguageChange?.(next);
            }}
            disabled={status === "listening"}
          >
            <option value="en-IN">English (en-IN)</option>
            <option value="ta-IN">தமிழ் (ta-IN)</option>
          </select>

          {!supported ? (
            <button type="button" className="btn btn-glass btn-sm" disabled>
              <MicOff size={14} />
              <span>{t("voice_start")}</span>
            </button>
          ) : status === "listening" ? (
            <button type="button" className="btn btn-danger btn-sm" onClick={handleStop}>
              <MicOff size={14} />
              <span>{t("voice_stop")}</span>
            </button>
          ) : (
            <button type="button" className="btn btn-primary btn-sm" onClick={handleStart}>
              <Mic size={14} />
              <span>{t("voice_start")}</span>
            </button>
          )}
        </div>
      </div>

      {!supported && (
        <div className="alert-banner warning" style={{ fontSize: "0.8rem", marginBottom: 8 }}>
          {t("voice_unsupported")}
        </div>
      )}

      {errorMsg && (
        <div className="alert-banner warning" style={{ fontSize: "0.8rem", marginBottom: 8 }}>
          {errorMsg}
        </div>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <textarea
          className="form-textarea"
          style={{ minHeight: compact ? 54 : 68, fontSize: "0.85rem" }}
          placeholder={t("voice_transcript_placeholder")}
          value={combinedPreview}
          onChange={(e) => {
            setInterimText("");
            setTranscript(e.target.value);
          }}
        />
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
          <span style={{ fontSize: "0.73rem", color: "var(--text-muted)", flex: 1, minWidth: 200 }}>
            {t("voice_privacy_note")}
          </span>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className="btn btn-glass btn-sm"
              onClick={handleClear}
              disabled={!combinedPreview && !errorMsg}
            >
              <Trash2 size={14} />
              <span>{t("voice_clear")}</span>
            </button>
            <button
              type="button"
              className="btn btn-success btn-sm"
              onClick={handleAppend}
              disabled={!combinedPreview.trim()}
            >
              <Check size={14} />
              <span>{t("voice_append")}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
