"use client";
import { useState } from "react";

import { post } from "@/lib/api";
import { Status, useApi } from "@/lib/ui";

interface Rule {
  id: number; commodity: string; iso3: string; country: string; rule_type: string; effective_from: string;
  effective_to: string | null; value: number | null; description: string; source_url: string; is_reviewed: boolean;
}
const TYPES = ["IMPORT_BAN", "IMPORT_DUTY", "QUOTA", "PHYTO", "OTHER"];
const blank = { commodity: "onion", partner_iso3: "", rule_type: "IMPORT_BAN", effective_from: "", effective_to: "", value: "",
                description: "", source_url: "" };

export default function ImporterRules() {
  const q = useApi<Rule[]>("/v1/admin/importer-rules");
  const [f, setF] = useState(blank);
  const [msg, setMsg] = useState("");
  const add = async () => {
    try {
      await post("/v1/admin/importer-rules", { ...f, partner_iso3: f.partner_iso3.toUpperCase(), effective_to: f.effective_to || null,
                                                value: f.value === "" ? null : Number(f.value) });
      setF(blank); setMsg("Added. Review it below to make it visible in the app."); q.reload();
    } catch (e) { setMsg(`Not added: ${String((e as { detail?: unknown }).detail ? JSON.stringify((e as { detail: unknown }).detail) : e)}`); }
  };
  const review = async (r: Rule, approve: boolean) => { await post(`/v1/admin/importer-rules/${r.id}/review`, { approve }); q.reload(); };
  const set = (k: keyof typeof blank) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <>
      <h1>Importer rules</h1>
      <div className="card">
        <p className="muted">Rules in a destination country (import ban, duty, quota, plant-health rule). Exporters see a rule only
          after it is approved here. A source link is required.</p>
        <div className="form">
          <label>Commodity <input value={f.commodity} onChange={set("commodity")} /></label>
          <label>Country (ISO3) <input value={f.partner_iso3} onChange={set("partner_iso3")} maxLength={3} placeholder="BGD" /></label>
          <label>Type <select value={f.rule_type} onChange={set("rule_type")}>{TYPES.map((t) => <option key={t}>{t}</option>)}</select></label>
          <label>From <input type="date" value={f.effective_from} onChange={set("effective_from")} /></label>
          <label>To <input type="date" value={f.effective_to} onChange={set("effective_to")} /></label>
          <label>Value <input value={f.value} onChange={set("value")} placeholder="e.g. 10 (%)" /></label>
          <label className="wide">Description <input value={f.description} onChange={set("description")} /></label>
          <label className="wide">Source URL <input value={f.source_url} onChange={set("source_url")} placeholder="https://" /></label>
          <button className="primary" onClick={add}>Add rule</button>
        </div>
        {msg ? <p>{msg}</p> : null}
      </div>
      <Status error={q.error} loading={q.loading}>
        <div className="card">
          {q.data?.length ? (
            <table>
              <thead><tr><th>Country</th><th>Crop</th><th>Rule</th><th>From – to</th><th>Description</th><th>Status</th><th /></tr></thead>
              <tbody>{q.data.map((r) => (
                <tr key={r.id}>
                  <td><b>{r.country}</b> <span className="muted">{r.iso3}</span></td><td>{r.commodity}</td>
                  <td>{r.rule_type}{r.value != null ? ` ${r.value}` : ""}</td>
                  <td>{r.effective_from} – {r.effective_to ?? "open"}</td>
                  <td>{r.description} <a href={r.source_url} target="_blank" rel="noreferrer">source</a></td>
                  <td><span className={`pill ${r.is_reviewed ? "ok" : "warn"}`}>{r.is_reviewed ? "approved" : "waiting"}</span></td>
                  <td>{r.is_reviewed ? null : <><button className="primary" onClick={() => review(r, true)}>Approve</button>{" "}
                    <button className="danger" onClick={() => review(r, false)}>Reject</button></>}</td>
                </tr>))}
              </tbody>
            </table>
          ) : <p>No importer rules yet.</p>}
        </div>
      </Status>
    </>
  );
}
