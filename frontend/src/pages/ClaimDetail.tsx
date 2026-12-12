import { useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  changeStatus,
  correctActivity,
  getClaim,
  getClaimSummary,
  getStatuses,
  logActivity,
} from "../api";
import { AiPanel, DeadlinePill, PaidBadge, StatusBadge, money, fmtDate } from "../components/ui";
import type { AiText } from "../types";

const ACTIVITY_TYPES = ["Call", "Email", "Chat", "Note"];
const CLOSED = new Set(["Denied - Final"]);

export default function ClaimDetail() {
  const { id } = useParams();
  const claimId = Number(id);
  const qc = useQueryClient();
  const invalidate = () => qc.invalidateQueries({ queryKey: ["claim", claimId] });

  const { data: claim, isLoading } = useQuery({
    queryKey: ["claim", claimId],
    queryFn: () => getClaim(claimId),
  });
  const { data: statuses } = useQuery({ queryKey: ["statuses"], queryFn: getStatuses });

  // --- AI summary ---
  const [summary, setSummary] = useState<AiText | null>(null);
  const summaryMut = useMutation({
    mutationFn: () => getClaimSummary(claimId),
    onSuccess: setSummary,
  });

  // --- Log activity ---
  const [type, setType] = useState("Call");
  const [note, setNote] = useState("");
  const logMut = useMutation({
    mutationFn: () => logActivity(claimId, { type, note }),
    onSuccess: () => { setNote(""); invalidate(); },
  });

  // --- Correct activity (inline) ---
  const [editId, setEditId] = useState<number | null>(null);
  const [editNote, setEditNote] = useState("");
  const correctMut = useMutation({
    mutationFn: (activityId: number) => correctActivity(claimId, activityId, { note: editNote }),
    onSuccess: () => { setEditId(null); setEditNote(""); invalidate(); },
  });

  // --- Change status ---
  const [newStatus, setNewStatus] = useState("");
  const [reason, setReason] = useState("");
  const statusMut = useMutation({
    mutationFn: () => changeStatus(claimId, { to_status: newStatus, reason: reason || undefined }),
    onSuccess: () => { setNewStatus(""); setReason(""); invalidate(); },
    onError: (e: any) => alert(e?.response?.data?.detail ?? "Could not change status"),
  });

  if (isLoading || !claim) return <div className="centered">Loading claim...</div>;

  const reopening = CLOSED.has(claim.status) && newStatus && !CLOSED.has(newStatus);
  const finalizing = CLOSED.has(newStatus);
  const reasonRequired = reopening || finalizing;

  return (
    <div>
      <Link to="/" className="breadcrumb">&larr; Back to work queue</Link>

      <div className="flex-between" style={{ marginBottom: 6 }}>
        <h1 className="page-title" style={{ margin: 0 }}>
          Claim {claim.claim_number}
        </h1>
        <div className="row" style={{ flex: "none", gap: 8 }}>
          <StatusBadge status={claim.status} />
          <PaidBadge isPaid={claim.is_paid} partial={claim.is_partially_paid} />
        </div>
      </div>
      <p className="page-sub">
        {claim.hospital_name} &middot; {claim.payer} &middot; Patient {claim.patient_ref} &middot;{" "}
        Denial reason: {claim.denial_reason ?? "n/a"}
      </p>

      {/* Financials */}
      <div className="kpis">
        <div className="card card-pad kpi"><div className="label">Billed</div><div className="value">{money(claim.billed_amount)}</div></div>
        <div className="card card-pad kpi"><div className="label">Expected</div><div className="value">{money(claim.expected_amount)}</div></div>
        <div className="card card-pad kpi"><div className="label">Recovered</div><div className="value green">{money(claim.paid_amount)}</div></div>
        <div className="card card-pad kpi"><div className="label">Outstanding</div><div className="value">{money(claim.outstanding_amount)}</div></div>
        <div className="card card-pad kpi">
          <div className="label">Appeal deadline</div>
          <div className="value" style={{ fontSize: 18 }}>
            <DeadlinePill days={claim.days_until_deadline} date={claim.appeal_deadline} />
          </div>
          <div className="muted" style={{ fontSize: 12 }}>{fmtDate(claim.appeal_deadline)}</div>
        </div>
      </div>

      <div className="grid-3">
        {/* Left: activity + history */}
        <div style={{ display: "grid", gap: 16 }}>
          <div className="card card-pad">
            <div className="card-title">AI summary of this claim</div>
            <AiPanel
              title="Claim summary"
              data={summary}
              loading={summaryMut.isPending}
              onGenerate={() => summaryMut.mutate()}
            />
          </div>

          <div className="card card-pad">
            <div className="card-title">Log work</div>
            <div className="row">
              <div style={{ flex: "0 0 140px" }}>
                <label>Type</label>
                <select value={type} onChange={(e) => setType(e.target.value)}>
                  {ACTIVITY_TYPES.map((t) => <option key={t}>{t}</option>)}
                </select>
              </div>
              <div style={{ flex: 1 }}>
                <label>Note</label>
                <textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="What happened? (call outcome, email sent, note...)"
                />
              </div>
            </div>
            <button
              className="primary"
              disabled={!note.trim() || logMut.isPending}
              onClick={() => logMut.mutate()}
            >
              {logMut.isPending ? "Saving..." : "Add to history"}
            </button>
          </div>

          <div className="card card-pad">
            <div className="card-title">History ({claim.activities.length})</div>
            <ul className="timeline">
              {claim.activities.map((a) => (
                <li key={a.id} className={a.is_superseded ? "superseded" : ""}>
                  <div className="meta">
                    {fmtDate(a.activity_date)}<br />
                    <span className="tag">{a.type}</span><br />
                    {a.author}
                  </div>
                  <div className="body">
                    {editId === a.id ? (
                      <div>
                        <textarea value={editNote} onChange={(e) => setEditNote(e.target.value)} />
                        <div className="row" style={{ marginTop: 8, flex: "none" }}>
                          <button
                            className="primary"
                            disabled={!editNote.trim() || correctMut.isPending}
                            onClick={() => correctMut.mutate(a.id)}
                          >Save correction</button>
                          <button onClick={() => setEditId(null)}>Cancel</button>
                        </div>
                      </div>
                    ) : (
                      <>
                        {a.note}
                        {a.is_superseded && <span className="badge" style={{ marginLeft: 8 }}>corrected</span>}
                        {a.corrected_from_id && <span className="badge blue" style={{ marginLeft: 8 }}>correction</span>}
                        {!a.is_superseded && (
                          <div>
                            <button
                              style={{ marginTop: 6, padding: "4px 10px" }}
                              onClick={() => { setEditId(a.id); setEditNote(a.note); }}
                            >Correct</button>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </li>
              ))}
              {claim.activities.length === 0 && <li className="muted">No activity yet.</li>}
            </ul>
          </div>
        </div>

        {/* Right: payments, status control, versions */}
        <div style={{ display: "grid", gap: 16 }}>
          <div className="card card-pad">
            <div className="card-title">Change status</div>
            <div className="field">
              <select value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
                <option value="">Select new status...</option>
                {(statuses ?? []).filter((s) => s !== claim.status).map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </div>
            {reasonRequired && (
              <div className="field">
                <label>{reopening ? "Reason to reopen (required)" : "Reason for final denial (required)"}</label>
                <textarea value={reason} onChange={(e) => setReason(e.target.value)} />
              </div>
            )}
            <button
              className="primary"
              disabled={!newStatus || (reasonRequired && !reason.trim()) || statusMut.isPending}
              onClick={() => statusMut.mutate()}
            >Update status</button>
          </div>

          <div className="card card-pad">
            <div className="card-title">Payments ({claim.payments.length})</div>
            {claim.payments.length === 0 ? (
              <div className="muted">No payments recorded.</div>
            ) : (
              <ul className="timeline">
                {claim.payments.map((p) => (
                  <li key={p.id}>
                    <div className="meta">{fmtDate(p.payment_date)}</div>
                    <div className="body">
                      <b>{money(p.amount)}</b>
                      <div className="muted mono" style={{ fontSize: 12 }}>{p.reference}</div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="card card-pad">
            <div className="card-title">Status history</div>
            {claim.status_changes.length === 0 ? (
              <div className="muted">No manual status changes yet.</div>
            ) : (
              <ul className="timeline">
                {claim.status_changes.map((s) => (
                  <li key={s.id}>
                    <div className="meta">{fmtDate(s.changed_at)}<br />{s.changed_by}</div>
                    <div className="body">
                      {s.from_status ?? "?"} &rarr; <b>{s.to_status}</b>
                      {s.reason && <div className="muted">{s.reason}</div>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {claim.versions.length > 1 && (
            <div className="card card-pad">
              <div className="card-title">Imported versions ({claim.versions.length})</div>
              <p className="muted" style={{ marginTop: 0, fontSize: 12.5 }}>
                This claim was re-sent. The most recent version is the one in use.
              </p>
              <ul className="timeline">
                {claim.versions.map((v) => (
                  <li key={v.id}>
                    <div className="meta">{fmtDate(v.source_created_at)}</div>
                    <div className="body">
                      {v.status} &middot; expected {money(v.expected_amount)}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
