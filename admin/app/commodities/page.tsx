"use client";
import { patch } from "@/lib/api";
import { Status, useApi } from "@/lib/ui";

interface C { code: string; name: string; is_active: boolean; sort_order: number; agmarknet_id: string | null; msamb_code: string | null;
  hs_codes: string[]; storage_loss_pct_week: number; max_hold_days: number; notes: string | null }

export default function Commodities() {
  const q = useApi<C[]>("/v1/admin/commodities");
  const toggle = async (c: C) => { await patch(`/v1/admin/commodities/${c.code}`, { is_active: !c.is_active }); q.reload(); };
  return (
    <>
      <h1>Commodities</h1>
      <Status error={q.error} loading={q.loading}>
        <div className="card">
          <table>
            <thead><tr><th>Commodity</th><th>Shown in the app</th><th>Codes</th><th>Advisor default</th><th>Order</th><th /></tr></thead>
            <tbody>{q.data?.map((c) => (
              <tr key={c.code}><td><b>{c.name}</b> <span className="muted">{c.code}</span></td>
                <td><span className={`pill ${c.is_active ? "ok" : "warn"}`}>{c.is_active ? "yes" : "no"}</span></td>
                <td className="muted">Agmarknet {c.agmarknet_id ?? "–"} · MSAMB {c.msamb_code ?? "–"} · HS {c.hs_codes.join(", ")}</td>
                <td>{c.storage_loss_pct_week}%/week, max {c.max_hold_days} days{c.notes ? <div className="muted">{c.notes}</div> : null}</td>
                <td>{c.sort_order}</td>
                <td><button onClick={() => toggle(c)}>{c.is_active ? "Hide" : "Show"}</button></td></tr>))}
            </tbody>
          </table>
          <p className="muted">Switch a commodity on only after its prices are loaded and its models have a backtest.</p>
        </div>
      </Status>
    </>
  );
}
