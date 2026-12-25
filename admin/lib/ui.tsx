"use client";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { ApiError, call, getToken, post, setToken } from "./api";

/** Load data from the API; shows login on 401 and a clear message on 403. */
export function useApi<T>(path: string) {
  const [state, set] = useState<{ data?: T; error?: unknown; loading: boolean }>({ loading: true });
  const reload = useCallback(() => {
    set((s) => ({ ...s, loading: true }));
    call<T>(path).then((data) => set({ data, loading: false })).catch((error) => set({ error, loading: false }));
  }, [path]);
  useEffect(reload, [reload]);
  return { ...state, reload };
}

export function Status({ error, loading, children }: { error?: unknown; loading: boolean; children: ReactNode }) {
  if (error instanceof ApiError && error.status === 401) return <Login />;
  if (error instanceof ApiError && error.status === 403) return <div className="card">This account is not an admin.</div>;
  if (error) return <div className="card bad">Could not load: {String(error)}. Is the API running at the configured URL?</div>;
  if (loading) return <div className="card muted">Loading…</div>;
  return <>{children}</>;
}

export function Login() {
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [msg, setMsg] = useState("");
  if (getToken()) {
    return <div className="card">Session expired. <button onClick={() => { setToken(null); location.reload(); }}>Log in again</button></div>;
  }
  return (
    <div className="card" style={{ maxWidth: 420 }}>
      <h1>Admin login</h1>
      <form className="row" onSubmit={async (e) => {
        e.preventDefault();
        setMsg("");
        try {
          if (!sent) { await post("/v1/auth/otp/request", { phone, language: "en" }); setSent(true); }
          else {
            const r = await post<{ token: string; role: string }>("/v1/auth/otp/verify", { phone, code, language: "en" });
            if (r.role !== "ADMIN") { setMsg("This number is not an admin."); return; }
            setToken(r.token);
            location.reload();
          }
        } catch (err) { setMsg(err instanceof ApiError && err.status === 429 ? "Too many tries, wait 15 minutes." : "Failed: check the number or code."); }
      }}>
        <input placeholder="Mobile number" value={phone} onChange={(e) => setPhone(e.target.value)} autoComplete="tel" />
        {sent ? <input placeholder="6-digit code" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" maxLength={6} /> : null}
        <button className="primary" type="submit">{sent ? "Log in" : "Send code"}</button>
      </form>
      {msg ? <p className="bad pill">{msg}</p> : null}
      <p className="muted">Admin accounts are set in the database (role ADMIN); they can't be created from the app.</p>
    </div>
  );
}
