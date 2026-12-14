import React, { useState } from "react";

export default function PricingSection({ plans = [], onOpenTrial }) {
  const [annual, setAnnual] = useState(true);

  return (
    <section id="pricing" className="section section-muted">
      <div className="container">
        <div className="section-head">
          <span className="eyebrow">Transparent Enterprise Licensing</span>
          <h2>Deploy Cloud SaaS or Dedicated On-Premises Vaults</h2>
          <p>Start with Vault Starter for free, or launch an automated Enterprise cluster in minutes.</p>

          <div style={{ display: "inline-flex", gap: 8, marginTop: 18, background: "#ffffff", padding: 5, borderRadius: 999, border: "1px solid var(--border)" }}>
            <button
              type="button"
              className={`tab-pill ${!annual ? "active" : ""}`}
              style={{ padding: "7px 16px", border: "none" }}
              onClick={() => setAnnual(false)}
            >
              Monthly
            </button>
            <button
              type="button"
              className={`tab-pill ${annual ? "active" : ""}`}
              style={{ padding: "7px 16px", border: "none" }}
              onClick={() => setAnnual(true)}
            >
              Annual (Save 16%)
            </button>
          </div>
        </div>

        <div className="grid-3">
          {plans.map((p) => {
            const amount = annual ? p.annual : p.monthly;
            return (
              <div className={`card pricing-card ${p.highlight ? "featured" : ""}`} key={p.name}>
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                    <h3 style={{ margin: 0, fontSize: 20 }}>{p.name}</h3>
                    <span className="badge">{p.badge}</span>
                  </div>
                  <div style={{ display: "flex", alignItems: "baseline", gap: 6, margin: "12px 0" }}>
                    <span className="price-num">${amount}</span>
                    <span style={{ color: "var(--muted)", fontSize: 13 }}>{p.unit}</span>
                  </div>

                  <ul className="pillar-list" style={{ marginTop: 14 }}>
                    {p.features.map((f) => (
                      <li key={f}>{f}</li>
                    ))}
                  </ul>
                </div>

                {amount === 0 ? (
                  <a href="#downloads" className="btn btn-outline" style={{ width: "100%" }}>
                    {p.cta}
                  </a>
                ) : (
                  <button
                    type="button"
                    className={`btn ${p.highlight ? "btn-primary" : "btn-indigo"}`}
                    style={{ width: "100%" }}
                    onClick={() => onOpenTrial(p.highlight ? "trial" : "sales")}
                  >
                    {p.cta}
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
