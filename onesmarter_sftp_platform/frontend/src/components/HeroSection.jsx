import React, { useState } from "react";

const PREVIEW_TABS = [
  {
    id: "client",
    label: "Desktop Client UI",
    title: "OneSmarter Dual-Pane Desktop SFTP Client (WinSCP-Grade)",
    lines: [
      "[LOCAL]  D:\\Transfers\\healthcare\\    <->  [REMOTE] /tenants/yash/edi_834/",
      "  📁 CAPRX/          File folder              📁 archive/        rwxr-xr-x   uid:0",
      "  📄 TRI221205.834   752.0 KB  834 File       📄 ACK_999.txt     14.2 KB   rw-r--r--",
      "[QUEUE]  ↑ TRI221205.834 -> 100%  |  Speed: 48.2 MB/s  |  SHA-256 Verified",
      "[CRYPTO] SSH2 • SFTP-v3 • 🔒 AES256-CTR • Host FP: SHA256:9xQp...k8Lm",
    ],
  },
  {
    id: "tofu",
    label: "Zero-Trust Handshake",
    title: "Strict TOFU Host-Key Pinning & AES-256-GCM Envelope Encryption",
    lines: [
      "$ sftp -P 2222 -o StrictHostKeyChecking=yes yash@vault.onesmarter.com",
      "[TOFU] Inspecting remote Ed25519 key fingerprint against ~/.onesmarter_sftp/known_hosts",
      "[OK]   Exact match verified (MITM Guard Armed). Opening Keyboard-Interactive MFA...",
      "[AUTH] Password + RFC 6238 6-digit TOTP verified in 42ms.",
      "[DISK] File stream encrypted via AES-256-GCM (256-bit unique nonce) + JSONL hash-chain logged.",
    ],
  },
  {
    id: "cloud",
    label: "Docker & Cloud Deploy",
    title: "Turnkey Multi-Tenant Gateway + Download Portal Deployment",
    lines: [
      "$ docker compose up -d --build",
      "[+] SFTP Zero-Trust Gateway listening on :2222 (Chroot + At-Rest Encryption)",
      "[+] OneSmarter Portal & Client Hub serving Windows .exe / macOS / Linux",
      "[+] Audit Chain Integrity: VALID (SHA-256 linked JSONL + verified .tar.gz backups)",
    ],
  },
];

export default function HeroSection({ awards, onOpenTrial, recommendedRelease }) {
  const [previewId, setPreviewId] = useState("client");
  const currentPreview = PREVIEW_TABS.find((t) => t.id === previewId) || PREVIEW_TABS[0];

  return (
    <section id="top" className="hero-section">
      <div className="container hero-center">
        <div className="hero-pill">
          ✦ Powered by OneSmarter · Zero-Trust Platforms &amp; Practical AI
        </div>

        <h1 className="hero-title">The Secure File Orchestration Platform</h1>
        <p className="hero-sub">
          One Unified System for Zero-Trust SFTP Vaults, MFT Workflows &amp; Native Desktop Transfers
        </p>
        <p className="hero-copy">
          Run every critical file workflow from a single zero-trust platform engineered by{" "}
          <strong>OneSmarter</strong>. Encrypted at rest with <strong>AES-256-GCM</strong>, pinned with
          strict TOFU SSH host verification, and paired with our native WinSCP-grade desktop client.
        </p>

        <div className="hero-cta-row">
          <a href="#downloads" className="btn btn-primary">
            {recommendedRelease
              ? `Download for ${recommendedRelease.short_name} (${recommendedRelease.size_human}) ↓`
              : "Download SFTP Desktop Client ↓"}
          </a>
          <button type="button" className="btn btn-indigo" onClick={() => onOpenTrial("trial")}>
            Start Free Enterprise Trial &gt;
          </button>
          <a href="#workbench" className="btn btn-outline">
            Generate Client Config &gt;
          </a>
        </div>

        <div className="hero-meta">
          Standalone Windows .exe &amp; cross-platform bundles · SHA-256 verified · Zero plaintext secrets on disk
        </div>

        <div className="hero-checks">
          <span><b>✓</b> AES-256-GCM Vault Encryption</span>
          <span><b>✓</b> WinSCP-Grade Dual-Pane Client</span>
          <span><b>✓</b> RFC 6238 TOTP 2FA &amp; SSH Keys</span>
          <span><b>✓</b> Tamper-Evident Audit Chain</span>
        </div>

        <div className="awards-row">
          {(awards || []).map((a) => (
            <div className="award-shield" key={a.title} style={{ borderTopColor: a.accent }}>
              <div className="award-season">{a.season}</div>
              <div className="award-title">{a.title}</div>
            </div>
          ))}
        </div>

        {/* Interactive Enterprise Console Preview Deck */}
        <div className="hero-console-card">
          <div className="hero-console-top">
            <div className="console-dots">
              <span style={{ background: "#ef4444" }} />
              <span style={{ background: "#f59e0b" }} />
              <span style={{ background: "#10b981" }} />
              <span className="mono" style={{ fontSize: 12, color: "#94a3b8", marginLeft: 8 }}>
                {currentPreview.title}
              </span>
            </div>
            <div className="console-tabs">
              {PREVIEW_TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`console-tab ${previewId === t.id ? "active" : ""}`}
                  onClick={() => setPreviewId(t.id)}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>
          <pre className="hero-console-body mono">{currentPreview.lines.join("\n")}</pre>
        </div>

        <div className="partners-strip">
          <span>Deploy Ready For:</span>
          <span>AWS Cloud</span>
          <span>·</span>
          <span>Docker &amp; Linux VPS</span>
          <span>·</span>
          <span>Windows Server</span>
          <span>·</span>
          <span>macOS Apple Silicon</span>
        </div>
      </div>
    </section>
  );
}
