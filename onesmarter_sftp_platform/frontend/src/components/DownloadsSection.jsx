import React, { useState } from "react";
import { getDownloadHref, verifyReleaseChecksum } from "../api/client";

const OS_ICONS = {
  windows: "⊞",
  macos: "",
  linux: "🐧",
};

export default function DownloadsSection({ releaseCatalog, detectedOs, onReloadReleases }) {
  const [selectedPlatform, setSelectedPlatform] = useState(detectedOs || "windows");
  const [copiedKey, setCopiedKey] = useState("");
  const [hashInput, setHashInput] = useState("");
  const [verifyPlatform, setVerifyPlatform] = useState(detectedOs || "windows");
  const [verifyResult, setVerifyResult] = useState(null);
  const [verifying, setVerifying] = useState(false);

  const releases = releaseCatalog?.releases || [];
  const highlights = releaseCatalog?.highlights || [];
  const recommended = releases.find((r) => r.platform === detectedOs) || releases[0];
  const activeGuide = releases.find((r) => r.platform === selectedPlatform) || recommended;

  function copyText(text, tag) {
    if (!text) return;
    navigator.clipboard?.writeText(text);
    setCopiedKey(tag);
    setTimeout(() => setCopiedKey(""), 2000);
  }

  async function handleVerify(e) {
    e.preventDefault();
    setVerifying(true);
    setVerifyResult(null);
    try {
      const res = await verifyReleaseChecksum(verifyPlatform, hashInput);
      setVerifyResult(res);
    } catch (err) {
      setVerifyResult({ matched: false, reason: err.message });
    } finally {
      setVerifying(false);
    }
  }

  return (
    <section id="downloads" className="section section-muted">
      <div className="container">
        <div className="section-head">
          <span className="eyebrow">Official Desktop Client Hub · v{releaseCatalog?.version || "1.0.0"}</span>
          <h2>Download OneSmarter Secure SFTP Desktop Client</h2>
          <p>
            No WinSCP or third-party tools needed. Deploy our standalone native dual-pane desktop SFTP
            client directly to your Windows, macOS, or Linux workstations.
          </p>
        </div>

        {recommended && (
          <div className="os-banner">
            <div style={{ maxWidth: 660 }}>
              <span className="badge badge-green" style={{ marginBottom: 10 }}>
                Detected OS: {recommended.short_name} · Verified Release
              </span>
              <h3 style={{ margin: "6px 0 8px", fontSize: 23 }}>
                Recommended Installer: {recommended.filename}
              </h3>
              <p style={{ margin: 0, color: "#cbd5e1", fontSize: 14, lineHeight: 1.55 }}>
                {recommended.package_type} · {recommended.size_human} · Strict TOFU + OS Keyring + 2FA Ready
              </p>
            </div>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <a
                href={getDownloadHref(recommended.download_url)}
                className="btn btn-primary"
                onClick={() => setTimeout(onReloadReleases, 1200)}
              >
                Download for {recommended.short_name} ↓
              </a>
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => copyText(recommended.sha256, "banner-sha")}
              >
                {copiedKey === "banner-sha" ? "✓ SHA-256 Copied" : "Copy SHA-256"}
              </button>
            </div>
          </div>
        )}

        <div className="downloads-grid">
          {releases.map((rel) => {
            const isRec = rel.platform === detectedOs;
            return (
              <div className={`dl-card ${isRec ? "recommended" : ""}`} key={rel.platform}>
                <div className="dl-top">
                  <div>
                    <div style={{ fontSize: 18, fontWeight: 800 }}>
                      <span style={{ marginRight: 8 }}>{OS_ICONS[rel.platform] || "💻"}</span>
                      {rel.short_name}
                    </div>
                    <div style={{ fontSize: 13, color: "var(--muted)", marginTop: 2 }}>{rel.os_label}</div>
                  </div>
                  <span className={`badge ${isRec ? "badge-green" : ""}`}>
                    {isRec ? "Recommended" : rel.size_human}
                  </span>
                </div>

                <div style={{ fontSize: 13, color: "#334155" }}>
                  <strong>{rel.filename}</strong> ({rel.size_human})
                  <div style={{ color: "var(--muted)", marginTop: 4 }}>{rel.requirements}</div>
                </div>

                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginBottom: 4 }}>
                    <span style={{ fontWeight: 700, color: "var(--muted)" }}>SHA-256 Checksum</span>
                    <button
                      type="button"
                      onClick={() => copyText(rel.sha256, rel.platform)}
                      style={{
                        border: "none",
                        background: "none",
                        color: "var(--indigo)",
                        cursor: "pointer",
                        fontSize: 12,
                        fontWeight: 700,
                      }}
                    >
                      {copiedKey === rel.platform ? "✓ Copied" : "Copy"}
                    </button>
                  </div>
                  <div className="sha-box mono">{rel.sha256 || "Unavailable"}</div>
                </div>

                <div style={{ marginTop: "auto", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                  <a
                    href={getDownloadHref(rel.download_url)}
                    className={`btn ${isRec ? "btn-indigo" : "btn-primary"}`}
                    style={{ flex: 1 }}
                    onClick={() => setTimeout(onReloadReleases, 1200)}
                  >
                    Download ({rel.size_human})
                  </a>
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={() => setSelectedPlatform(rel.platform)}
                  >
                    Setup Guide
                  </button>
                </div>

                <div style={{ fontSize: 12, color: "var(--muted)", display: "flex", justifyContent: "space-between" }}>
                  <span>{rel.available ? "● Binary Online" : "○ Pending Build"}</span>
                  <span>{rel.download_count} verified downloads</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Setup Guide + Capabilities */}
        <div className="grid-3" style={{ marginTop: 28 }}>
          {activeGuide && (
            <div className="card" style={{ gridColumn: "span 2" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                <h3 style={{ margin: 0, fontSize: 18 }}>
                  {activeGuide.short_name} Setup &amp; Terminal Checksum Verification
                </h3>
                <div style={{ display: "flex", gap: 6 }}>
                  {releases.map((r) => (
                    <button
                      key={r.platform}
                      type="button"
                      className={`tab-pill ${selectedPlatform === r.platform ? "active" : ""}`}
                      style={{ padding: "5px 12px", fontSize: 12 }}
                      onClick={() => setSelectedPlatform(r.platform)}
                    >
                      {r.short_name}
                    </button>
                  ))}
                </div>
              </div>

              <ol style={{ margin: "14px 0", paddingLeft: 20, color: "#334155", fontSize: 14, lineHeight: 1.7 }}>
                {activeGuide.install_steps.map((st) => (
                  <li key={st}>{st}</li>
                ))}
              </ol>

              <div className="sha-box mono" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                <span>$ {activeGuide.verify_cmd}</span>
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ padding: "4px 10px", fontSize: 12 }}
                  onClick={() => copyText(activeGuide.verify_cmd, "cmd")}
                >
                  {copiedKey === "cmd" ? "✓ Copied" : "Copy"}
                </button>
              </div>
            </div>
          )}

          <div className="card">
            <h3 style={{ margin: "0 0 8px", fontSize: 18 }}>Client Capabilities</h3>
            <ul className="pillar-list" style={{ marginTop: 10 }}>
              {highlights.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          </div>
        </div>

        <form className="verify-panel" onSubmit={handleVerify}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
            <div>
              <h3 style={{ margin: 0, fontSize: 17 }}>Verify Downloaded Package Integrity (SHA-256)</h3>
              <p style={{ margin: "4px 0 0", color: "var(--muted)", fontSize: 13 }}>
                Paste the SHA-256 output from your terminal to validate authenticity against Django manifest records.
              </p>
            </div>
          </div>

          <div className="verify-row">
            <select
              className="select"
              value={verifyPlatform}
              onChange={(e) => setVerifyPlatform(e.target.value)}
              aria-label="Platform to verify"
            >
              <option value="windows">Windows (.exe)</option>
              <option value="macos">macOS (.tar.gz)</option>
              <option value="linux">Linux (.tar.gz)</option>
            </select>
            <input
              type="text"
              className="input mono"
              style={{ flex: 1, minWidth: 260 }}
              placeholder="Paste 64-character SHA-256 hex digest..."
              value={hashInput}
              onChange={(e) => setHashInput(e.target.value)}
              required
            />
            <button type="submit" className="btn btn-indigo" disabled={verifying}>
              {verifying ? "Verifying..." : "Verify Digest"}
            </button>
          </div>

          {verifyResult && (
            <div
              style={{
                marginTop: 12,
                padding: "10px 14px",
                borderRadius: 8,
                fontSize: 13,
                fontWeight: 600,
                background: verifyResult.matched ? "#ecfdf5" : "#fef2f2",
                color: verifyResult.matched ? "#065f46" : "#991b1b",
                border: `1px solid ${verifyResult.matched ? "#a7f3d0" : "#fecaca"}`,
              }}
            >
              {verifyResult.matched ? "✓ " : "⚠ "}
              {verifyResult.reason}
            </div>
          )}
        </form>
      </div>
    </section>
  );
}
