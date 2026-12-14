import React, { useState } from "react";
import { submitEnterpriseInquiry } from "../api/client";

export default function TrialModal({ mode = "trial", onClose }) {
  const [form, setForm] = useState({
    full_name: "",
    work_email: "",
    company: "",
    team_size: "10-50",
    deployment_mode: "cloud",
    inquiry_type: mode,
    use_case: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [ticket, setTicket] = useState(null);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const res = await submitEnterpriseInquiry(form);
      setTicket(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true">
      <div className="modal-card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
          <h3 style={{ margin: 0, fontSize: 20 }}>
            {form.inquiry_type === "sales" ? "Contact OneSmarter Sales" : "Start 7-Day Enterprise Trial"}
          </h3>
          <button type="button" className="btn btn-ghost" onClick={onClose} style={{ padding: "4px 10px" }}>
            ✕
          </button>
        </div>

        {ticket ? (
          <div style={{ display: "grid", gap: 12 }}>
            <div style={{ padding: 14, borderRadius: 10, background: "#ecfdf5", border: "1px solid #a7f3d0", color: "#065f46" }}>
              <strong>✓ Request Confirmed · Reference {ticket.reference_id}</strong>
              <p style={{ margin: "6px 0 0", fontSize: 14 }}>{ticket.message}</p>
            </div>
            <button type="button" className="btn btn-primary" onClick={onClose}>
              Done
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} style={{ display: "grid", gap: 12 }}>
            <input
              className="input"
              placeholder="Full Name *"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              required
            />
            <input
              type="email"
              className="input"
              placeholder="Work Email *"
              value={form.work_email}
              onChange={(e) => setForm({ ...form, work_email: e.target.value })}
              required
            />
            <input
              className="input"
              placeholder="Company / Organization *"
              value={form.company}
              onChange={(e) => setForm({ ...form, company: e.target.value })}
              required
            />
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <select
                className="select"
                value={form.deployment_mode}
                onChange={(e) => setForm({ ...form, deployment_mode: e.target.value })}
              >
                <option value="cloud">Managed Cloud</option>
                <option value="on_prem">On-Premises / Dedicated VPC</option>
                <option value="hybrid">Hybrid Gateway</option>
              </select>
              <select
                className="select"
                value={form.team_size}
                onChange={(e) => setForm({ ...form, team_size: e.target.value })}
              >
                <option value="1-10">1-10 Users</option>
                <option value="10-50">10-50 Users</option>
                <option value="50-250">50-250 Users</option>
                <option value="250+">250+ Enterprise</option>
              </select>
            </div>
            <textarea
              className="textarea"
              rows={3}
              placeholder="Describe your SFTP / EDI / compliance workflow (optional)..."
              value={form.use_case}
              onChange={(e) => setForm({ ...form, use_case: e.target.value })}
            />
            {error && <div style={{ color: "#dc2626", fontSize: 13, fontWeight: 600 }}>{error}</div>}
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Submitting..." : "Submit Request"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
