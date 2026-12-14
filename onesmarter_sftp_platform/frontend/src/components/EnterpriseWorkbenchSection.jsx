import React, { useState } from "react";
import { generateConnectionConfig } from "../api/client";

export default function EnterpriseWorkbenchSection({ comparisonMatrix = [], useCases = [] }) {
  const [host, setHost] = useState("sftp.onesmarter.com");
  const [port, setPort] = useState(2222);
  const [username, setUsername] = useState("partner_vault");
  const [authMethod, setAuthMethod] = useState("interactive");
  const [target, setTarget] = useState("desktop_profile");
  const [generated, setGenerated] = useState(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [errMsg, setErrMsg] = useState("");

  async function handleGenerate(e) {
    e.preventDefault();
    setLoading(true);
    setErrMsg("");
    try {
      const res = await generateConnectionConfig({
        host,
        port: Number(port) || 2222,
        username,
        auth_method: authMethod,
        target,
      });
      setGenerated(res);
    } catch (err) {
      setErrMsg(err.message);
    } finally {
      setLoading(false);
    }
  }

  function handleCopy() {
    if (!generated?.snippet) return;
    navigator.clipboard?.writeText(generated.snippet);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <section id="workbench" className="section">
      <div className="container">
        <div className="section-head">
          <span className="eyebrow">Enterprise Onboarding Workbench</span>
          <h2>Connection Profile Generator &amp; Security Benchmark</h2>
          <p>
            Generate hardened desktop client profiles, CLI commands, or container variables for your IT
            and trading partner teams in seconds.
          </p>
        </div>

        {/* Interactive Config Generator backed by Django DRF */}
        <div className="workbench-grid">
          <form className="card" onSubmit={handleGenerate} style={{ display: "grid", gap: 12 }}>
            <h3 style={{ margin: 0, fontSize: 19 }}>Generate Ready-to-Use Connection Config</h3>
            <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 10 }}>
              <div>
                <label className="field-label">SFTP Server Host</label>
                <input className="input" style={{ width: "100%" }} value={host} onChange={(e) => setHost(e.target.value)} required />
              </div>
              <div>
                <label className="field-label">Port</label>
                <input
                  type="number"
                  min={1}
                  max={65535}
                  className="input"
                  style={{ width: "100%" }}
                  value={port}
                  onChange={(e) => setPort(e.target.value)}
                  required
                />
              </div>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <div>
                <label className="field-label">Tenant Username</label>
                <input className="input" style={{ width: "100%" }} value={username} onChange={(e) => setUsername(e.target.value)} required />
              </div>
              <div>
                <label className="field-label">Authentication Policy</label>
                <select className="select" style={{ width: "100%" }} value={authMethod} onChange={(e) => setAuthMethod(e.target.value)}>
                  <option value="interactive">Password + RFC 6238 2FA</option>
                  <option value="key">Ed25519 / ECDSA SSH Key</option>
                  <option value="password">Password Only</option>
                </select>
              </div>
            </div>

            <div>
              <label className="field-label">Output Format</label>
              <select className="select" style={{ width: "100%" }} value={target} onChange={(e) => setTarget(e.target.value)}>
                <option value="desktop_profile">OneSmarter Desktop Client Profile JSON</option>
                <option value="openssh_cli">Hardened OpenSSH CLI Command</option>
                <option value="docker_env">Zero-Trust Docker / Env Block</option>
              </select>
            </div>

            {errMsg && <div style={{ color: "var(--crimson)", fontSize: 13, fontWeight: 600 }}>{errMsg}</div>}
            <button type="submit" className="btn btn-indigo" disabled={loading}>
              {loading ? "Generating..." : "Generate Config Snippet ⚡"}
            </button>
          </form>

          <div className="metrics-panel" style={{ minHeight: 280 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <strong style={{ fontSize: 14, color: "#e2e8f0" }}>
                {generated?.title || "Preview Output (Click Generate Config Snippet)"}
              </strong>
              {generated?.snippet && (
                <button
                  type="button"
                  onClick={handleCopy}
                  className="btn btn-outline"
                  style={{ padding: "5px 12px", fontSize: 12 }}
                >
                  {copied ? "✓ Copied" : "Copy Snippet"}
                </button>
              )}
            </div>
            <pre className="hero-console-body mono" style={{ padding: 14, borderRadius: 10, background: "#020617", margin: 0, flex: 1 }}>
              {generated?.snippet ||
                `{\n  "name": "${username}@${host}",\n  "host": "${host}",\n  "port": ${port},\n  "auth_mode": "${authMethod}",\n  "save_password": false\n}`}
            </pre>
            <div style={{ fontSize: 12, color: "#94a3b8" }}>
              Passwords are excluded by policy and stored strictly in OS Credential Vault (keyring).
            </div>
          </div>
        </div>

        {/* Comparison Table: Legacy vs OneSmarter */}
        {comparisonMatrix.length > 0 && (
          <div className="card" style={{ marginTop: 32, overflowX: "auto" }}>
            <h3 style={{ margin: "0 0 14px", fontSize: 19 }}>Why Enterprises Replace Ad-Hoc FTP with OneSmarter</h3>
            <table className="compare-table">
              <thead>
                <tr>
                  <th>Security &amp; Operations Capability</th>
                  <th>Legacy FTP / Ad-Hoc Clients</th>
                  <th style={{ color: "var(--indigo)" }}>OneSmarter Zero-Trust Platform</th>
                </tr>
              </thead>
              <tbody>
                {comparisonMatrix.map((row) => (
                  <tr key={row.capability}>
                    <td><strong>{row.capability}</strong></td>
                    <td style={{ color: "var(--muted)" }}>✕ {row.legacy}</td>
                    <td style={{ color: "#065f46", fontWeight: 600 }}>✓ {row.onesmarter}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Industry Use Cases */}
        {useCases.length > 0 && (
          <div className="grid-3" style={{ marginTop: 28 }}>
            {useCases.map((uc) => (
              <div className="card" key={uc.title}>
                <span className="badge badge-green" style={{ marginBottom: 10 }}>{uc.industry}</span>
                <h3 style={{ margin: "0 0 8px", fontSize: 18 }}>{uc.title}</h3>
                <p style={{ margin: "0 0 14px", fontSize: 14, color: "var(--muted)", lineHeight: 1.6 }}>{uc.summary}</p>
                <div className="mono" style={{ fontSize: 12, fontWeight: 700, color: "var(--indigo)" }}>
                  ● {uc.metric}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
