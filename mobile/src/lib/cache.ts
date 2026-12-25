// Offline-first GET: reuse the saved copy with ETags (a 304 costs ~100 bytes on weak networks), and fall back
// to the saved copy when there's no network. Storage and fetch are injected so this is unit-testable.
export interface KV {
  getItem(key: string): Promise<string | null>;
  setItem(key: string, value: string): Promise<void>;
}
export interface CachedResult<T> {
  data: T;
  fromCache: boolean;
  offline: boolean;
  savedAt: number;
}
interface Entry<T> {
  etag: string | null;
  savedAt: number;
  data: T;
}
export class HttpError extends Error {
  constructor(public status: number, public body: unknown) {
    super(`HTTP ${status}`);
  }
}

export async function cachedGet<T>(
  url: string,
  headers: Record<string, string>,
  store: KV,
  fetchImpl: typeof fetch,
  now: () => number = Date.now,
): Promise<CachedResult<T>> {
  const key = "cache:" + url;
  const raw = await store.getItem(key);
  const saved: Entry<T> | null = raw ? JSON.parse(raw) : null;
  const h = { ...headers };
  if (saved?.etag) h["If-None-Match"] = saved.etag;
  let res: Response;
  try {
    res = await fetchImpl(url, { headers: h });
  } catch {
    if (saved) return { data: saved.data, fromCache: true, offline: true, savedAt: saved.savedAt };
    throw new Error("offline");
  }
  if (res.status === 304 && saved) {
    return { data: saved.data, fromCache: true, offline: false, savedAt: saved.savedAt };
  }
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* not JSON */
    }
    if (res.status >= 500 && saved) return { data: saved.data, fromCache: true, offline: true, savedAt: saved.savedAt };
    throw new HttpError(res.status, body);
  }
  const data = (await res.json()) as T;
  const entry: Entry<T> = { etag: res.headers.get("etag"), savedAt: now(), data };
  await store.setItem(key, JSON.stringify(entry));
  return { data, fromCache: false, offline: false, savedAt: entry.savedAt };
}
