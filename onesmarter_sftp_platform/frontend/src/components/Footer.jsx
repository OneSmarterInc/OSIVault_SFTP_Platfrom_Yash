import React from "react";

export default function Footer({ onOpenTrial }) {
  return (
    <footer className="footer">
      <div className="container" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 30 }}>
        <div>
          <div style={{ color: "#ffffff", fontWeight: 800, fontSize: 18, marginBottom: 10 }}>
            OneSmarter SFTP Vault
          </div>
          <p style={{ margin: 0, lineHeight: 1.65 }}>
            Secure Platforms, Practical AI, Trusted Execution. Enterprise zero-trust SFTP gateway and native
            desktop transfer client.
          </p>
        </div>

        <div style={{ display: "grid", gap: 8 }}>
          <strong style={{ color: "#ffffff" }}>Platform</strong>
          <a href="#platform">Zero-Trust SFTP Server</a>
          <a href="#downloads">Desktop Client Download Hub</a>
          <a href="#integrations">Security &amp; Compliance</a>
          <a href="#pricing">Enterprise Licensing</a>
        </div>

        <div style={{ display: "grid", gap: 8 }}>
          <strong style={{ color: "#ffffff" }}>Desktop Downloads</strong>
          <a href="/api/v1/releases/download/windows/">Windows 10/11 (.exe)</a>
          <a href="/api/v1/releases/download/macos/">macOS (.tar.gz)</a>
          <a href="/api/v1/releases/download/linux/">Linux (.tar.gz)</a>
        </div>

        <div style={{ display: "grid", gap: 10, alignContent: "start" }}>
          <strong style={{ color: "#ffffff" }}>Company</strong>
          <a href="https://www.onesmarter.com/" target="_blank" rel="noreferrer">
            OneSmarter Official Website ↗
          </a>
          <button
            type="button"
            className="btn btn-primary"
            style={{ justifySelf: "start", padding: "8px 14px", fontSize: 13 }}
            onClick={() => onOpenTrial("sales")}
          >
            Contact Sales
          </button>
        </div>
      </div>

      <div className="container" style={{ borderTop: "1px solid #1e293b", marginTop: 34, paddingTop: 20, fontSize: 12, display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 10 }}>
        <span>© {new Date().getFullYear()} OneSmarter Inc. All rights reserved.</span>
        <span>Built cleanly with React + Django REST Framework</span>
      </div>
    </footer>
  );
}
