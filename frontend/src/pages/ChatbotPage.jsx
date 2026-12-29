import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, Send, Square, Volume2 } from "lucide-react";
import Layout from "../components/Layout";
import VoiceAssistantInput from "../components/VoiceAssistantInput";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { isSpeechPlaybackSupported, speakText, stopSpeechPlayback } from "../utils/speechPlayback";

const QUICK_PROMPTS_EN = [
  "How do I report a pothole or broken streetlight?",
  "What are the live city complaint statistics?",
  "What safety steps should I take for sparking live wires?",
  "Check status of my recent complaints",
];

const QUICK_PROMPTS_TA = [
  "சாலை குழி மற்றும் குப்பை புகார் எவ்வாறு பதிவு செய்வது?",
  "நகரத்தின் நேரடி புகார் புள்ளிவிவரங்கள் என்ன?",
  "மின்கம்பி தீப்பொறி அபாயத்தில் என்ன பாதுகாப்பு நடவடிக்கை எடுக்க வேண்டும்?",
  "எனது சமீபத்திய புகார்களின் நிலையைக் காட்டு",
];

export default function ChatbotPage() {
  const { lang, setLang, t } = useLanguage();
  const [messages, setMessages] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [speakingIdx, setSpeakingIdx] = useState(null);
  const ttsSupported = isSpeechPlaybackSupported();

  useEffect(() => {
    return () => {
      stopSpeechPlayback();
    };
  }, []);

  const handleToggleSpeak = (idx, text, msgLang) => {
    if (speakingIdx === idx) {
      stopSpeechPlayback();
      setSpeakingIdx(null);
      return;
    }
    speakText({
      text,
      lang: msgLang || lang,
      onStart: () => setSpeakingIdx(idx),
      onEnd: () => setSpeakingIdx((curr) => (curr === idx ? null : curr)),
      onError: () => setSpeakingIdx((curr) => (curr === idx ? null : curr)),
    });
  };

  const loadHistory = useCallback(() => {
    setLoadingHistory(true);
    setErrorMsg("");
    apiRequest("/api/chatbot/history")
      .then((res) => {
        setMessages(res.messages || []);
      })
      .catch((err) => {
        setErrorMsg(err.message || "Unable to load chat history.");
      })
      .finally(() => setLoadingHistory(false));
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const sendPrompt = async (text) => {
    const clean = text.trim();
    if (!clean || busy) return;
    setErrorMsg("");
    setMessages((prev) => [...prev, { sender: "user", content: clean }]);
    setBusy(true);
    try {
      const data = await apiRequest("/api/chatbot/message", {
        method: "POST",
        body: JSON.stringify({ message: clean, language: lang }),
      });
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          content: data.reply,
          ai_powered: data.ai_powered,
          model: data.model,
        },
      ]);
    } catch (err) {
      setErrorMsg(err.message || "Failed to send message.");
    } finally {
      setBusy(false);
    }
  };

  const quickPrompts = lang === "ta" ? QUICK_PROMPTS_TA : QUICK_PROMPTS_EN;

  return (
    <Layout title={t("nav_chatbot")}>
      <div style={{ marginBottom: 20 }}>
        <h1 className="gradient-heading page-title">{t("chat_title")}</h1>
        <p className="page-subtitle">{t("chat_subtitle")}</p>
      </div>

      <div className="chat-layout">
        <div className="glass-card">
          <h2 style={{ fontSize: "1.05rem", marginBottom: 12 }}>{t("chat_quick_prompts")}</h2>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {quickPrompts.map((p) => (
              <button
                key={p}
                type="button"
                className="btn btn-glass btn-sm"
                style={{ justifyContent: "flex-start", textAlign: "left", whiteSpace: "normal" }}
                onClick={() => sendPrompt(p)}
                disabled={busy}
              >
                {p}
              </button>
            ))}
          </div>
        </div>

        <div className="glass-card" style={{ display: "flex", flexDirection: "column", minHeight: 580, padding: 0, overflow: "hidden" }}>
          <div className="chat-header">
            <div>
              <strong>CIVIC GUARD AI</strong>
              <div style={{ fontSize: "0.78rem", color: "var(--accent-cyan)" }}>{t("chat_header_sub")}</div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <div className="lang-switch" role="group" aria-label={t("chat_lang_label")}>
                <button
                  type="button"
                  className={`lang-btn ${lang === "en" ? "active" : ""}`}
                  onClick={() => setLang("en")}
                >
                  EN
                </button>
                <button
                  type="button"
                  className={`lang-btn ${lang === "ta" ? "active" : ""}`}
                  onClick={() => setLang("ta")}
                >
                  தமிழ்
                </button>
              </div>
              <button type="button" className="btn btn-glass btn-sm" aria-label={t("intel_refresh")} onClick={loadHistory} disabled={loadingHistory}>
                <RefreshCw size={14} />
              </button>
            </div>
          </div>

          <div className="chat-messages">
            {loadingHistory ? (
              <div className="alert-banner">{t("chat_loading_history")}</div>
            ) : messages.length === 0 ? (
              <div className="chat-bubble bot">
                {lang === "ta"
                  ? "வணக்கம்! புகார் பதிவு, வகைகள், பாதுகாப்பு வழிமுறைகள் அல்லது உங்கள் புகார் எண் (எ.கா. CG-2026-0001) குறித்து கேளுங்கள்."
                  : "Hello! Ask me about reporting civic issues, hazard safety, live city stats, Civic Points, or sign in to check your own complaint reference ID."}
              </div>
            ) : (
              messages.map((m, idx) => {
                const isSpeaking = speakingIdx === idx;
                return (
                  <div key={m.id || idx} className={`chat-bubble ${m.sender}`}>
                    {m.sender === "bot" && (
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginBottom: 4 }}>
                        <span style={{ fontSize: "0.68rem", opacity: 0.85, fontWeight: 700, color: m.ai_powered === false ? "var(--status-warning)" : "var(--accent-cyan)" }}>
                          {m.ai_powered === false ? t("chat_fallback_badge") : t("chat_ai_badge")}
                        </span>
                        {ttsSupported && (
                          <button
                            type="button"
                            className="btn btn-glass btn-sm"
                            style={{ minHeight: 26, padding: "2px 8px", fontSize: "0.72rem", borderRadius: 999 }}
                            onClick={() => handleToggleSpeak(idx, m.content, m.language || lang)}
                            aria-label={isSpeaking ? t("chat_stop_audio") : t("chat_listen")}
                          >
                            {isSpeaking ? <Square size={11} /> : <Volume2 size={12} />}
                            <span>{isSpeaking ? t("chat_stop_audio") : t("chat_listen")}</span>
                          </button>
                        )}
                      </div>
                    )}
                    <div style={{ whiteSpace: "pre-wrap" }}>{m.content}</div>
                  </div>
                );
              })
            )}
            {busy && <div className="chat-bubble bot">{t("chat_sending")}</div>}
          </div>

          {errorMsg && (
            <div className="alert-banner error" style={{ margin: "0 16px 8px", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
              <span>{errorMsg}</span>
              <button type="button" className="btn btn-glass btn-sm" onClick={loadHistory}>
                {t("intel_error_retry")}
              </button>
            </div>
          )}

          <div style={{ padding: "10px 16px 0" }}>
            <VoiceAssistantInput
              compact
              onLanguageChange={(code) => setLang(code.startsWith("ta") ? "ta" : "en")}
              onAppendText={(spoken) =>
                setInput((prev) => (prev.trim() ? `${prev.trim()} ${spoken}` : spoken))
              }
            />
          </div>

          <form
            className="chat-input-bar"
            onSubmit={(e) => {
              e.preventDefault();
              const val = input;
              setInput("");
              sendPrompt(val);
            }}
          >
            <input
              className="form-control"
              type="text"
              maxLength={1000}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={t("chat_placeholder")}
            />
            <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
              <Send size={15} />
              <span>{t("chat_send")}</span>
            </button>
          </form>
        </div>
      </div>
    </Layout>
  );
}
