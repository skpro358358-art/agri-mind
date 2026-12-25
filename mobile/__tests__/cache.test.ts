/// <reference types="jest" />
import { cachedGet, HttpError, type KV } from "../src/lib/cache";

class Mem implements KV {
  m = new Map<string, string>();
  async getItem(k: string) { return this.m.get(k) ?? null; }
  async setItem(k: string, v: string) { this.m.set(k, v); }
}
const res = (status: number, body?: unknown, etag?: string) =>
  ({ status, ok: status >= 200 && status < 300, headers: { get: (h: string) => (h.toLowerCase() === "etag" ? etag ?? null : null) },
     json: async () => body }) as unknown as Response;

test("saves with ETag, then sends If-None-Match and serves the saved copy on 304", async () => {
  const store = new Mem();
  const f1 = jest.fn().mockResolvedValue(res(200, { v: 1 }, '"abc"'));
  const a = await cachedGet("u", {}, store, f1, () => 1000);
  expect(a).toEqual({ data: { v: 1 }, fromCache: false, offline: false, savedAt: 1000 });
  const f2 = jest.fn().mockResolvedValue(res(304));
  const b = await cachedGet("u", {}, store, f2);
  expect(f2.mock.calls[0][1].headers["If-None-Match"]).toBe('"abc"');
  expect(b).toMatchObject({ data: { v: 1 }, fromCache: true, offline: false, savedAt: 1000 });
});
test("no network: serves saved copy marked offline; nothing saved -> throws", async () => {
  const store = new Mem();
  await cachedGet("u", {}, store, jest.fn().mockResolvedValue(res(200, { v: 2 })), () => 5);
  const down = jest.fn().mockRejectedValue(new TypeError("Network request failed"));
  expect(await cachedGet("u", {}, store, down)).toMatchObject({ data: { v: 2 }, offline: true });
  await expect(cachedGet("other", {}, store, down)).rejects.toThrow("offline");
});
test("server errors fall back to cache; client errors are raised", async () => {
  const store = new Mem();
  await cachedGet("u", {}, store, jest.fn().mockResolvedValue(res(200, { v: 3 })));
  expect(await cachedGet("u", {}, store, jest.fn().mockResolvedValue(res(503)))).toMatchObject({ offline: true });
  await expect(cachedGet("u", {}, store, jest.fn().mockResolvedValue(res(404, { detail: "x" })))).rejects.toBeInstanceOf(HttpError);
});
