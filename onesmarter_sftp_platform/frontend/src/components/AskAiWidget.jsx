import React, { useState } from "react";
import { askPlatformAi } from "../api/client";

const QUICK_PROMPTS = [
  "How do I download the Windows SFTP client?",
  "How is security & encryption enforced?",
  "Does it support WinSCP-style sync & queues?",
];

export default function AskAiWidget() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hi! Ask me anything about OneSmarter SFTP Desktop downloads, SHA-256 verification, AES-256-GCM encryption, or Enterprise deployment.",
    },
  ]);

  async function sendQuestion(q) {
    const clean = (q || "").trim();
    if (!clean || busy) return;
    setMessages((prev) => [...prev, { role: "user", text: clean }]);
    setInput("");
    setBusy(true);
    try {
      const res = await askPlatformAi(clean);
      setMessages((prev) => [...prev, { role: "assistant", text: res.answer }]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: "assistant", text: `Assistant error: ${err.message}` }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {open && (
        <div className="ask-ai-drawer">
          <div style={{ background: "#0f172a", color: "#fff", padding: "12px 16px", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 14 }}>✦ OneSmarter SFTP Assistant</strong>
            <button type="button" onClick={() => setOpen(false)} style={{ border: "none", background: "none", color: "#cbd5e1", cursor: "pointer", fontSize: 15 }}>
              ✕
            </button>
          </div>

          <div style={{ padding: 14, maxHeight: 280, overflowY: "auto", display: "grid", gap: 10 }}>
            {messages.map((m, i) => (
              <div
                key={i}
                style={{
                  padding: "9px 12px",
                  borderRadius: 10,
                  fontSize: 13,
                  lineHeight: 1.5,
                  justifySelf: m.role === "user" ? "end" : "start",
                  background: m.role === "user" ? "#4f46e5" : "#f1f5f9",
                  color: m.role === "user" ? "#ffffff" : "#0f172a",
                }}
              >
                {m.text}
              </div>
            ))}
          </div>

          <div style={{ padding: "0 14px 10px", display: "flex", flexWrap: "wrap", gap: 6 }}>
            {QUICK_PROMPTS.map((qp) => (
              <button
                key={qp}
                type="button"
                onClick={() => sendQuestion(qp)}
                style={{
                  border: "1px solid var(--border)",
                  background: "#ffffff",
                  borderRadius: 999,
                  padding: "4px 10px",
                  fontSize: 11,
                  cursor: "pointer",
                  color: "#334155",
                }}
              >
                {qp}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuestion(input);
            }}
            style={{ display: "flex", borderTop: "1px solid var(--border)", padding: 10, gap: 8 }}
          >
            <input
              className="input"
              style={{ flex: 1, padding: "8px 10px", fontSize: 13 }}
              placeholder="Ask about client, security, pricing..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" style={{ padding: "8px 14px", fontSize: 13 }} disabled={busy}>
              Ask
            </button>
          </form>
        </div>
      )}

      <button type="button" className="ask-ai-fab" onClick={() => setOpen((v) => !v)}>
        ✦ Ask AI
      </button>
    </>
  );
}
