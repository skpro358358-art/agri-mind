"use client";
import { useState } from "react";

import { post } from "@/lib/api";
import { Status, useApi } from "@/lib/ui";

interface Alias { id: number; source: string; state: string; district: string; raw_name: string; best_score: number | null }
interface Market { id: number; name: string; district: string; state: string }

export default function Aliases() {
  const q = useApi<Alias[]>("/v1/admin/alias-queue");
  const markets = useApi<Market[]>("/v1/markets?limit=500");
  const [pick, setPick] = useState<Record<number, string>>({});
  const resolve = async (a: Alias) => {
    if (!pick[a.id]) return;
    await post(`/v1/admin/alias-queue/${a.id}`, { market_id: Number(pick[a.id]) });
    q.reload();
  };
  return (
    <>
      <h1>Market names to review</h1>
      <Status error={q.error ?? markets.error} loading={q.loading || markets.loading}>
        <div className="card">
          {!q.data?.length ? <p>Nothing to review. Every source spelling is matched to a market.</p> : (
            <table>
              <thead><tr><th>Source</th><th>Name as reported</th><th>State / district</th><th>Best match score</th><th>Match to</th><th /></tr></thead>
              <tbody>{q.data.map((a) => (
                <tr key={a.id}>
                  <td>{a.source}</td><td><b>{a.raw_name}</b></td><td>{a.state} {a.district}</td>
                  <td>{a.best_score != null ? a.best_score.toFixed(2) : "—"}</td>
                  <td><select value={pick[a.id] ?? ""} onChange={(e) => setPick({ ...pick, [a.id]: e.target.value })}>
                    <option value="">Choose market…</option>
                    {markets.data?.filter((m) => !a.state || m.state === a.state).map((m) =>
                      <option key={m.id} value={m.id}>{m.name} ({m.district})</option>)}
                  </select></td>
                  <td><button className="primary" disabled={!pick[a.id]} onClick={() => resolve(a)}>Save</button></td>
                </tr>))}
              </tbody>
            </table>)}
          <p className="muted">Rows for unmatched names are held back from the price tables until a name is matched here.</p>
        </div>
      </Status>
    </>
  );
}
