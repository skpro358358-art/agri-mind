"use client";
import { useState } from "react";

import { post } from "@/lib/api";
import { Status, useApi } from "@/lib/ui";

interface Ev { id: string; event_type: string; effective_from: string; effective_to: string | null; value: number | null; unit: string | null;
  description: string; source_url: string | null; extracted_by: string; confidence: number | null; is_reviewed: boolean }

export default function Policy() {
  const [tab, setTab] = useState<"false" | "true">("false");
  const q = useApi<Ev[]>(`/v1/admin/policy-events?reviewed=${tab}`);
  const [edit, setEdit] = useState<Record<string, { from?: string; value?: string }>>({});
  const review = async (e: Ev, approve: boolean) => {
    const x = edit[e.id] ?? {};
    await post(`/v1/admin/policy-events/${e.id}/review`, { approve, effective_from: x.from || null,
      value: x.value ? Number(x.value) : null });
    q.reload();
  };
  return (
    <>
      <h1>Policy events</h1>
      <div className="row" style={{ marginBottom: 12 }}>
        <button className={tab === "false" ? "primary" : ""} onClick={() => setTab("false")}>Waiting for review</button>
        <button className={tab === "true" ? "primary" : ""} onClick={() => setTab("true")}>Reviewed (used by models)</button>
      </div>
      <Status error={q.error} loading={q.loading}>
        <div className="card">
          {!q.data?.length ? <p>None.</p> : (
            <table>
              <thead><tr><th>Type</th><th>From</th><th>To</th><th>Value</th><th>Description</th><th>Source</th>{tab === "false" ? <th /> : null}</tr></thead>
              <tbody>{q.data.map((e) => (
                <tr key={e.id}>
                  <td><b>{e.event_type}</b><div className="muted">{e.extracted_by}{e.confidence != null ? ` · ${Math.round(e.confidence * 100)}%` : ""}</div></td>
                  <td>{tab === "false" ? <input type="date" defaultValue={e.effective_from}
                        onChange={(ev) => setEdit({ ...edit, [e.id]: { ...edit[e.id], from: ev.target.value } })} /> : e.effective_from}</td>
                  <td>{e.effective_to ?? "—"}</td>
                  <td>{tab === "false" ? <input style={{ width: 90 }} defaultValue={e.value ?? ""}
                        onChange={(ev) => setEdit({ ...edit, [e.id]: { ...edit[e.id], value: ev.target.value } })} /> : (e.value ?? "—")} {e.unit ?? ""}</td>
                  <td>{e.description}</td>
                  <td>{e.source_url ? <a href={e.source_url} target="_blank" rel="noreferrer">open</a> : <span className="bad pill">no source</span>}</td>
                  {tab === "false" ? <td className="row">
                    <button className="primary" onClick={() => review(e, true)}>Approve</button>
                    <button className="danger" onClick={() => review(e, false)}>Reject</button></td> : null}
                </tr>))}
              </tbody>
            </table>)}
          <p className="muted">Models ignore events until they are approved here. Check the date and value against the official notification first.</p>
        </div>
      </Status>
    </>
  );
}
