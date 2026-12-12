import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getImports, uploadImport } from "../api";
import { fmtDate } from "../components/ui";
import type { ImportBatch } from "../types";

const KINDS: { key: string; label: string; file: string }[] = [
  { key: "accounts", label: "Hospitals", file: "accounts.csv" },
  { key: "claims", label: "Claims", file: "claims.csv" },
  { key: "payments", label: "Payments", file: "payments.csv" },
  { key: "activities", label: "Activities", file: "activities.csv" },
];

function Counts({ obj }: { obj?: Record<string, number> }) {
  if (!obj) return null;
  return (
    <span className="muted" style={{ fontSize: 12.5 }}>
      {Object.entries(obj).map(([k, v]) => `${k}: ${v}`).join("  ·  ")}
    </span>
  );
}

function Summary({ batch }: { batch: ImportBatch }) {
  const s = batch.summary;
  return (
    <div className="card card-pad" style={{ marginBottom: 12 }}>
      <div className="flex-between">
        <b>{batch.label}</b>
        <span className="muted">{fmtDate(batch.imported_at)}</span>
      </div>
      <div style={{ display: "grid", gap: 4, marginTop: 8 }}>
        <div>Hospitals &mdash; <Counts obj={s.accounts} /></div>
        <div>Claims &mdash; <Counts obj={s.claims} /></div>
        <div>Payments &mdash; <Counts obj={s.payments} /></div>
        <div>Activities &mdash; <Counts obj={s.activities} /></div>
      </div>
      {s.anomalies && s.anomalies.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <div className="card-title" style={{ fontSize: 13 }}>
            Data issues found ({s.anomalies.length})
          </div>
          {s.anomalies.map((a, i) => <div key={i} className="anomaly">{a}</div>)}
        </div>
      )}
    </div>
  );
}

export default function ImportPage() {
  const qc = useQueryClient();
  const [files, setFiles] = useState<Record<string, File | undefined>>({});
  const [result, setResult] = useState<ImportBatch | null>(null);
  const formRef = useRef<HTMLFormElement>(null);

  const { data: history } = useQuery({ queryKey: ["imports"], queryFn: getImports });
  const mut = useMutation({
    mutationFn: () => uploadImport(files),
    onSuccess: (batch) => {
      setResult(batch);
      setFiles({});
      formRef.current?.reset();
      qc.invalidateQueries();
    },
    onError: (e: any) => alert(e?.response?.data?.detail ?? "Import failed"),
  });

  const hasFiles = Object.values(files).some(Boolean);

  return (
    <div>
      <h1 className="page-title">Import claims</h1>
      <p className="page-sub">
        Upload the weekly CSV files a hospital sends. Re-sent claims update to their newest version,
        duplicate payments are ignored, and any data problems are reported below.
      </p>

      <form ref={formRef} className="card card-pad" style={{ marginBottom: 20 }}>
        <div className="grid-2">
          {KINDS.map((k) => (
            <div key={k.key} className="field">
              <label>{k.label} <span className="muted mono">({k.file})</span></label>
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setFiles((f) => ({ ...f, [k.key]: e.target.files?.[0] }))}
              />
            </div>
          ))}
        </div>
        <button className="primary" disabled={!hasFiles || mut.isPending} onClick={(e) => { e.preventDefault(); mut.mutate(); }}>
          {mut.isPending ? "Importing..." : "Import files"}
        </button>
      </form>

      {result && (
        <>
          <div className="card-title">Latest import result</div>
          <Summary batch={result} />
        </>
      )}

      <div className="card-title" style={{ marginTop: 20 }}>Import history</div>
      {(history ?? []).map((b) => <Summary key={b.id} batch={b} />)}
      {history && history.length === 0 && <div className="muted">No imports yet.</div>}
    </div>
  );
}
