import React from "react";

export default function Navbar({ onOpenTrial, statusSummary, clientVersion }) {
  const isHealthy = !statusSummary || statusSummary.gateway_status === "Operational";

  return (
    <>
      <div className="top-ribbon">
        <div className="container top-ribbon-inner">
          <span>
            <strong>NEW v{clientVersion || "1.0.0"}</strong> — Branded WinSCP-Grade Native SFTP Client (Windows .exe, macOS, Linux) · SHA-256 Verified
          </span>
          <a href="#downloads" className="ribbon-link">
            Download Desktop Client →
          </a>
        </div>
      </div>

      <header className="navbar">
        <div className="container nav-inner">
          <a href="#top" className="brand-lockup">
            <span className="brand-mark">OS</span>
            <span>OneSmarter</span>
            <span className="brand-tag">SFTP Vault</span>
          </a>

          <nav className="nav-links" aria-label="Primary Navigation">
            <a href="#platform">Platform</a>
            <a href="#downloads">Download Client</a>
            <a href="#workbench">Tools &amp; Compare</a>
            <a href="#integrations">Security</a>
            <a href="#pricing">Pricing</a>
            <a href="https://www.onesmarter.com/" target="_blank" rel="noreferrer">
              OneSmarter.com ↗
            </a>
          </nav>

          <div className="nav-actions">
            <span className="status-pill" title="Live Django DRF Platform Status">
              <span className={`status-dot ${isHealthy ? "ok" : ""}`} />
              {statusSummary ? `${statusSummary.artifacts_online}/${statusSummary.artifacts_total} Ready` : "Operational"}
            </span>
            <button type="button" className="btn btn-ghost" onClick={() => onOpenTrial("sales")}>
              Contact Sales
            </button>
            <a href="#downloads" className="btn btn-outline">
              Download Client
            </a>
            <button type="button" className="btn btn-primary" onClick={() => onOpenTrial("trial")}>
              Start Free Trial
            </button>
          </div>
        </div>
      </header>
    </>
  );
}
