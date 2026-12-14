/**
 * Clean API client communicating with Django REST Framework (/api/v1/*).
 */

const API_BASE = import.meta.env.VITE_API_BASE || "";

async function requestJson(url, options = {}) {
  const resp = await fetch(`${API_BASE}${url}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const msg = data.detail || data.message || Object.values(data).flat().join(" ") || "Request failed";
    throw new Error(msg);
  }
  return data;
}

export function fetchPlatformOverview() {
  return requestJson("/api/v1/platform/overview/");
}

export function fetchPlatformStatusSummary() {
  return requestJson("/api/v1/platform/status-summary/");
}

export function generateConnectionConfig(payload) {
  return requestJson("/api/v1/platform/config-generator/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchReleasesCatalog() {
  return requestJson("/api/v1/releases/");
}

export function verifyReleaseChecksum(platform, sha256) {
  return requestJson("/api/v1/releases/verify-checksum/", {
    method: "POST",
    body: JSON.stringify({ platform, sha256 }),
  });
}

export function submitEnterpriseInquiry(payload) {
  return requestJson("/api/v1/inquiries/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function askPlatformAi(question) {
  return requestJson("/api/v1/platform/ask-ai/", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function getDownloadHref(downloadUrl) {
  return `${API_BASE}${downloadUrl}`;
}

export function detectVisitorOS() {
  const ua = (navigator.userAgent || "").toLowerCase();
  const plat = (navigator.platform || "").toLowerCase();
  if (ua.includes("win") || plat.includes("win")) return "windows";
  if (ua.includes("mac") || plat.includes("mac")) return "macos";
  if (ua.includes("linux") || ua.includes("x11")) return "linux";
  return "windows";
}
