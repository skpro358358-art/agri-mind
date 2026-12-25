"use client";
import { Status, useApi } from "@/lib/ui";

interface Source { source: string; name: string; health: string; last_status: string | null; last_run: string | null;
  rows_loaded: number | null; rows_rejected: number | null; error: string | null; hours_since_run: number | null }
const CLS: Record<string, string> = { ok: "ok", stale: "warn", failed: "bad", never_run: "warn" };

export default function SourceHealth() {
  const q = useApi<Source[]>("/v1/admin/source-health");
  return (
    <>
      <h1>Data sources</h1>
      <Status error={q.error} loading={q.loading}>
        <div className="card">
          <table>
            <thead><tr><th>Source</th><th>Health</th><th>Last run</th><th>Loaded</th><th>Rejected</th><th>Error</th></tr></thead>
            <tbody>{q.data?.map((s) => (
              <tr key={s.source}>
                <td><b>{s.name}</b><div className="muted">{s.source}</div></td>
                <td><span className={`pill ${CLS[s.health] ?? ""}`}>{s.health.replace("_", " ")}</span></td>
                <td>{s.last_run ? `${new Date(s.last_run).toLocaleString()} (${s.hours_since_run} h ago)` : "—"}</td>
                <td>{s.rows_loaded ?? "—"}</td><td>{s.rows_rejected ?? "—"}</td>
                <td className="muted">{s.error ?? ""}</td>
              </tr>))}
            </tbody>
          </table>
          <p className="muted">Stale = no run for 36 hours. Rejected rows are kept with reasons in raw.rejected_rows.</p>
          <button onClick={q.reload}>Refresh</button>
        </div>
      </Status>
    </>
  );
}
