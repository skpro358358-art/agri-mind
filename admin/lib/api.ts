// Admin API client. The token is kept in this browser only (sessionStorage), never in the code or URL.
export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const getToken = () => (typeof window === "undefined" ? null : sessionStorage.getItem("am_admin_token"));
export const setToken = (t: string | null) => (t ? sessionStorage.setItem("am_admin_token", t) : sessionStorage.removeItem("am_admin_token"));

export class ApiError extends Error {
  constructor(public status: number, public detail: unknown) {
    super(`HTTP ${status}`);
  }
}

export async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(API + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(getToken() ? { Authorization: `Bearer ${getToken()}` } : {}), ...(init.headers ?? {}) },
  });
  if (!res.ok) {
    let detail: unknown = null;
    try { detail = await res.json(); } catch { /* not JSON */ }
    throw new ApiError(res.status, detail);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export const post = <T,>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });
export const patch = <T,>(path: string, body: unknown) => call<T>(path, { method: "PATCH", body: JSON.stringify(body) });
