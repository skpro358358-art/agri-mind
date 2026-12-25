"use client";
import { Status, useApi } from "@/lib/ui";

interface Mv { id: number; target: string; status: string; trained_until: string; created_at: string; champions: Record<string, string> | null }

export default function Models() {
  const q = useApi<Mv[]>("/v1/admin/models");
  return (
    <>
      <h1>Model versions</h1>
      <Status error={q.error} loading={q.loading}>
        <div className="card">
          {!q.data?.length ? <p>No models registered yet. Run <code>python -m app.ml.cli train-forecast</code> after the backfill.</p> : (
            <table>
              <thead><tr><th>ID</th><th>Target</th><th>Status</th><th>Trained until</th><th>Champion per horizon (days)</th><th>Created</th></tr></thead>
              <tbody>{q.data.map((m) => (
                <tr key={m.id}><td>{m.id}</td><td>{m.target}</td>
                  <td><span className={`pill ${m.status === "CHAMPION" ? "ok" : "warn"}`}>{m.status}</span></td>
                  <td>{m.trained_until}</td>
                  <td>{m.champions ? Object.entries(m.champions).map(([h, n]) => `${h}: ${n}`).join(" · ") : "—"}</td>
                  <td className="muted">{new Date(m.created_at).toLocaleString()}</td></tr>))}
              </tbody>
            </table>)}
          <p className="muted">Full backtest metrics are in reports/backtest_real.md after each weekly retrain.</p>
        </div>
      </Status>
    </>
  );
}
