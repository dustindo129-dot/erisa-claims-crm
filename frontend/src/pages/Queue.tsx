import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { getQueue } from "../api";
import { DeadlinePill, StatusBadge, money, fmtDate } from "../components/ui";

export default function Queue() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const { data, isLoading } = useQuery({ queryKey: ["queue"], queryFn: getQueue });

  const rows = (data ?? []).filter((c) => {
    if (!q.trim()) return true;
    const t = q.trim().toLowerCase();
    return (
      c.claim_number.toLowerCase().includes(t) ||
      (c.hospital_name ?? "").toLowerCase().includes(t) ||
      (c.payer ?? "").toLowerCase().includes(t) ||
      (c.patient_ref ?? "").toLowerCase().includes(t)
    );
  });

  const overdue = (data ?? []).filter((c) => (c.days_until_deadline ?? 99) < 0).length;

  return (
    <div>
      <h1 className="page-title">Work queue</h1>
      <p className="page-sub">
        Open claims in the order to work them: soonest appeal deadline first, then the most money
        still owed. Paid and finally-denied claims are hidden.
      </p>

      <div className="toolbar">
        <input
          placeholder="Search claim #, hospital, payer, patient..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <span className="muted">{data?.length ?? 0} claims to work</span>
        {overdue > 0 && <span className="badge red">{overdue} past deadline</span>}
      </div>

      <div className="card">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Hospital</th>
              <th>Payer</th>
              <th>Status</th>
              <th>Appeal deadline</th>
              <th className="num">Outstanding</th>
              <th>Next follow-up</th>
            </tr>
          </thead>
          <tbody>
            {isLoading ? (
              <tr><td colSpan={7} className="empty">Loading...</td></tr>
            ) : rows.length === 0 ? (
              <tr><td colSpan={7} className="empty">No claims to work. Nice.</td></tr>
            ) : (
              rows.map((c) => (
                <tr key={c.id} onClick={() => navigate(`/claims/${c.id}`)}>
                  <td>
                    <b>{c.claim_number}</b>
                    {c.version_count > 1 && (
                      <span className="badge" style={{ marginLeft: 6 }}>
                        {c.version_count} versions
                      </span>
                    )}
                    <div className="muted" style={{ fontSize: 12 }}>{c.patient_ref}</div>
                  </td>
                  <td>{c.hospital_name}</td>
                  <td>{c.payer}</td>
                  <td><StatusBadge status={c.status} /></td>
                  <td><DeadlinePill days={c.days_until_deadline} date={c.appeal_deadline} /></td>
                  <td className="num">{money(c.outstanding_amount)}</td>
                  <td>{fmtDate(c.next_follow_up)}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
