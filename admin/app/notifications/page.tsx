"use client";
import { Status, useApi } from "@/lib/ui";

interface Row { kind: string; channel: string; status: string; count: number }
const CLS: Record<string, string> = { SENT: "ok", FAILED: "bad", SKIPPED: "warn", QUEUED: "" };

export default function Notifications() {
  const q = useApi<Row[]>("/v1/admin/notifications");
  return (
    <>
      <h1>Notifications, last 7 days</h1>
      <Status error={q.error} loading={q.loading}>
        <div className="card">
          {!q.data?.length ? <p>Nothing sent in the last 7 days.</p> : (
            <table>
              <thead><tr><th>Kind</th><th>Channel</th><th>Status</th><th>Count</th></tr></thead>
              <tbody>{q.data.map((r, i) => (
                <tr key={i}><td>{r.kind}</td><td>{r.channel}</td><td><span className={`pill ${CLS[r.status] ?? ""}`}>{r.status}</span></td><td>{r.count}</td></tr>))}
              </tbody>
            </table>)}
          <p className="muted">SKIPPED usually means no registered device or phone. FAILED rows keep the provider's error.</p>
        </div>
      </Status>
    </>
  );
}
