import { checkServer, normalizeServerUrl } from "../src/lib/server";

describe("normalizeServerUrl", () => {
  it("tidies what people paste", () => {
    expect(normalizeServerUrl("  abc-xyz.trycloudflare.com ")).toBe("https://abc-xyz.trycloudflare.com");
    expect(normalizeServerUrl("https://abc-xyz.trycloudflare.com/")).toBe("https://abc-xyz.trycloudflare.com");
    expect(normalizeServerUrl("https://abc-xyz.trycloudflare.com/docs")).toBe("https://abc-xyz.trycloudflare.com");
    expect(normalizeServerUrl("http://192.168.1.20:8000/health")).toBe("http://192.168.1.20:8000");
    expect(normalizeServerUrl("https://api.example.in/agri")).toBe("https://api.example.in/agri");
  });
  it("rejects non-addresses", () => {
    expect(normalizeServerUrl("")).toBe("");
    expect(normalizeServerUrl("   ")).toBe("");
    expect(normalizeServerUrl("ftp://x.y")).toBe("");
  });
});

describe("checkServer", () => {
  const ok = (body: unknown, status = 200) =>
    jest.fn(async () => ({ ok: status < 400, status, json: async () => body })) as unknown as typeof fetch;
  it("accepts only an Agri Mind health answer", async () => {
    const f = ok({ status: "ok", env: "dev" });
    expect(await checkServer("abc.trycloudflare.com", f)).toBe(true);
    expect((f as unknown as jest.Mock).mock.calls[0][0]).toBe("https://abc.trycloudflare.com/health");
    expect(await checkServer("abc.trycloudflare.com", ok({ hello: "world" }))).toBe(false);
    expect(await checkServer("abc.trycloudflare.com", ok({ status: "ok" }, 502))).toBe(false);
  });
  it("is false when unreachable or invalid", async () => {
    const down = jest.fn(async () => { throw new TypeError("Network request failed"); }) as unknown as typeof fetch;
    expect(await checkServer("abc.trycloudflare.com", down)).toBe(false);
    expect(await checkServer("", down)).toBe(false);
  });
});
