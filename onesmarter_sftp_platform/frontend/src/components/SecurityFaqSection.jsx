import React, { useState } from "react";

export default function SecurityFaqSection({ faqs = [], onOpenTrial }) {
  const [openIdx, setOpenIdx] = useState(0);

  return (
    <section className="section">
      <div className="container">
        <div className="impact-band">
          <div className="impact-item">
            <strong>AES-256-GCM</strong>
            <span>Per-File Envelope Encryption</span>
          </div>
          <div className="impact-item">
            <strong>Strict TOFU</strong>
            <span>MITM SSH Host Pinning</span>
          </div>
          <div className="impact-item">
            <strong>0 Secrets</strong>
            <span>Plaintext Passwords Stored</span>
          </div>
          <div className="impact-item">
            <strong>&lt; 15 ms</strong>
            <span>Instant Desktop Tab Switch</span>
          </div>
        </div>

        <div className="section-head" style={{ marginTop: 56 }}>
          <span className="eyebrow">Enterprise Architecture FAQ</span>
          <h2>Questions IT &amp; Security Teams Ask</h2>
          <p>Ready for HIPAA, SOC 2 Type II, FinTech, and hybrid enterprise MFT rollouts.</p>
        </div>

        <div className="faq-list">
          {faqs.map((item, idx) => {
            const isOpen = openIdx === idx;
            return (
              <div className="faq-item" key={item.q}>
                <button
                  type="button"
                  className="faq-trigger"
                  onClick={() => setOpenIdx(isOpen ? -1 : idx)}
                  aria-expanded={isOpen}
                >
                  <span>{item.q}</span>
                  <span style={{ fontSize: 18, color: "var(--indigo)" }}>{isOpen ? "−" : "+"}</span>
                </button>
                {isOpen && <div className="faq-body">{item.a}</div>}
              </div>
            );
          })}
        </div>

        <div className="cta-banner">
          <div>
            <h3 style={{ margin: "0 0 6px", fontSize: 22 }}>Ready to Deploy Your Zero-Trust SFTP Gateway?</h3>
            <p style={{ margin: 0, color: "#cbd5e1", fontSize: 14 }}>
              Download the standalone desktop client today or schedule an enterprise architecture walkthrough.
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <a href="#downloads" className="btn btn-primary">
              Download SFTP Client ↓
            </a>
            <button type="button" className="btn btn-outline" onClick={() => onOpenTrial("sales")}>
              Talk to Security Engineering
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
