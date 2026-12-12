import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getDashboard, getDashboardNarrative } from "../api";
import { AiPanel, money } from "../components/ui";
import type { AiText } from "../types";

const BRAND = "#1f4fd6";

function compact(n: number) {
  return "$" + Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);
}

export default function Dashboard() {
  const { data } = useQuery({ queryKey: ["dashboard"], queryFn: getDashboard });
  const [narrative, setNarrative] = useState<AiText | null>(null);
  const narrativeMut = useMutation({
    mutationFn: getDashboardNarrative,
    onSuccess: setNarrative,
  });

  if (!data) return <div className="centered">Loading dashboard...</div>;

  const monthData = data.by_month.map((b) => ({ name: b.label, recovered: b.recovered }));
  const hospitalData = data.by_hospital.slice(0, 8).map((b) => ({ name: b.label, recovered: b.recovered }));
  const payerData = data.by_payer.filter((b) => b.recovered > 0).map((b) => ({ name: b.label, recovered: b.recovered }));

  return (
    <div>
      <h1 className="page-title">Recovery dashboard</h1>
      <p className="page-sub">Money recovered from payers, derived from recorded payments.</p>

      <div className="kpis">
        <div className="card card-pad kpi"><div className="label">Recovered this month</div><div className="value green">{money(data.recovered_this_month)}</div></div>
        <div className="card card-pad kpi"><div className="label">Recovered all time</div><div className="value">{money(data.recovered_total)}</div></div>
        <div className="card card-pad kpi"><div className="label">Outstanding</div><div className="value">{money(data.outstanding_total)}</div></div>
        <div className="card card-pad kpi"><div className="label">Open claims</div><div className="value">{data.open_claims}</div></div>
        <div className="card card-pad kpi"><div className="label">Paid claims</div><div className="value">{data.paid_claims}</div></div>
        <div className="card card-pad kpi"><div className="label">Past deadline</div><div className={`value ${data.overdue_claims ? "red" : ""}`}>{data.overdue_claims}</div></div>
      </div>

      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="card-title">AI narrative</div>
        <AiPanel
          title="Dashboard narrative"
          data={narrative}
          loading={narrativeMut.isPending}
          onGenerate={() => narrativeMut.mutate()}
        />
      </div>

      <div className="card card-pad" style={{ marginBottom: 16 }}>
        <div className="card-title">Recovered over time</div>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={monthData} margin={{ left: 10, right: 20, top: 10 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#eef1f7" />
            <XAxis dataKey="name" tick={{ fontSize: 12 }} />
            <YAxis tickFormatter={compact} tick={{ fontSize: 12 }} />
            <Tooltip formatter={(v: number) => money(v)} />
            <Line type="monotone" dataKey="recovered" stroke={BRAND} strokeWidth={2.5} dot={{ r: 3 }} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="grid-2">
        <div className="card card-pad">
          <div className="card-title">Recovered by hospital</div>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={hospitalData} layout="vertical" margin={{ left: 40, right: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef1f7" horizontal={false} />
              <XAxis type="number" tickFormatter={compact} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="name" width={140} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v: number) => money(v)} />
              <Bar dataKey="recovered" radius={[0, 4, 4, 0]}>
                {hospitalData.map((_, i) => <Cell key={i} fill={BRAND} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="card card-pad">
          <div className="card-title">Recovered by payer</div>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={payerData} layout="vertical" margin={{ left: 40, right: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#eef1f7" horizontal={false} />
              <XAxis type="number" tickFormatter={compact} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="name" width={150} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v: number) => money(v)} />
              <Bar dataKey="recovered" radius={[0, 4, 4, 0]} fill="#137a4b" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
