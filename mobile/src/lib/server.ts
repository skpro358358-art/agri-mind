// Which Agri Mind server the app talks to. Set at build time (EXPO_PUBLIC_API_URL) or, for a laptop behind a
// tunnel whose address changes, typed in on the server screen and kept on the phone.

/** Tidy what people paste: spaces, missing https://, a trailing slash or /docs. Returns "" if it isn't a URL. */
export function normalizeServerUrl(input: string): string {
  let s = (input ?? "").trim();
  if (!s) return "";
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(s) && !/^https?:\/\//i.test(s)) return "";   // ftp://, file://, …
  if (!/^https?:\/\//i.test(s)) s = "https://" + s;
  s = s.replace(/\/+(docs|openapi\.json|health)?\/*$/i, "");
  try {
    const u = new URL(s);
    if (!u.hostname || !/^https?:$/.test(u.protocol)) return "";
    return `${u.protocol}//${u.host}${u.pathname.replace(/\/+$/, "")}`;
  } catch {
    return "";
  }
}

/** True when the address answers like an Agri Mind API (GET /health within the timeout). */
export async function checkServer(url: string, fetcher: typeof fetch = fetch, timeoutMs = 10000): Promise<boolean> {
  const base = normalizeServerUrl(url);
  if (!base) return false;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetcher(base + "/health", { signal: ctrl.signal });
    if (!res.ok) return false;
    const body = (await res.json().catch(() => null)) as { status?: string } | null;
    return body?.status === "ok";
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}
