import React from "react";

export default function IntegrationsSecuritySection({ integrations = [] }) {
  return (
    <section id="integrations" className="section">
      <div className="container">
        <div className="section-head">
          <span className="eyebrow">Defense-in-Depth Infrastructure</span>
          <h2>Built for Zero-Trust Security Teams &amp; Hybrid Clouds</h2>
          <p>
            Every connection, file write, host fingerprint, and superuser session is cryptographically verified
            across client and vault server boundaries.
          </p>
        </div>

        <div className="grid-3">
          {integrations.map((item) => (
            <div className="card" key={item.name}>
              <span className="badge" style={{ marginBottom: 12 }}>{item.category}</span>
              <h3 style={{ margin: "0 0 8px", fontSize: 18 }}>{item.name}</h3>
              <p style={{ margin: 0, color: "var(--muted)", fontSize: 14, lineHeight: 1.6 }}>{item.desc}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
