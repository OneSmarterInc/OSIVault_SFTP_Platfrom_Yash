import React, { useState } from "react";

export default function PlatformTabsSection({ pillars = [] }) {
  const [activeId, setActiveId] = useState(pillars[0]?.id || "vault");
  const current = pillars.find((p) => p.id === activeId) || pillars[0];

  if (!current) return null;

  return (
    <section id="platform" className="section">
      <div className="container">
        <div className="section-head">
          <span className="eyebrow">Unified Zero-Trust Architecture</span>
          <h2>Enterprise MFT, Encrypted Storage &amp; Native Desktop Tooling</h2>
          <p>
            Purpose-built modular architecture uniting server-side envelope encryption with an instant
            dual-pane SFTP desktop experience.
          </p>
        </div>

        <div className="tabs-bar" role="tablist">
          {pillars.map((p) => (
            <button
              key={p.id}
              type="button"
              role="tab"
              aria-selected={p.id === current.id}
              className={`tab-pill ${p.id === current.id ? "active" : ""}`}
              onClick={() => setActiveId(p.id)}
            >
              {p.tab}
            </button>
          ))}
        </div>

        <div className="pillar-card">
          <div>
            <h3 style={{ marginTop: 0, fontSize: "24px", letterSpacing: "-0.02em" }}>{current.title}</h3>
            <p style={{ color: "var(--muted)", lineHeight: 1.65 }}>{current.summary}</p>
            <ul className="pillar-list">
              {current.bullets.map((b) => (
                <li key={b}>{b}</li>
              ))}
            </ul>
          </div>

          <div className="metrics-panel">
            <div>
              <div style={{ fontSize: 12, color: "#94a3b8", textTransform: "uppercase", fontWeight: 700 }}>
                Verified Security &amp; Telemetry Spec
              </div>
              <div className="mono" style={{ marginTop: 8, fontSize: 13, color: "#cbd5e1" }}>
                OneSmarter SFTP Vault Gateway · SSH2 / SFTP-v3
              </div>
            </div>

            <div style={{ display: "grid", gap: 12 }}>
              {Object.entries(current.metrics || {}).map(([k, v]) => (
                <div className="metric-row" key={k}>
                  <span>{k}</span>
                  <strong className="mono">{v}</strong>
                </div>
              ))}
            </div>

            <a href="#downloads" className="btn btn-primary" style={{ width: "100%" }}>
              Get Matching Desktop Client ↓
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
