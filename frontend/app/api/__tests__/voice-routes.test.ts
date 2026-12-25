import { describe, it, expect, vi, afterEach } from "vitest";
import { NextRequest } from "next/server";
import { POST as transcribe } from "../v1/voice/transcribe/route";
import { POST as synthesize } from "../v1/voice/synthesize/route";

const req = (path: string, init: { body: string; headers?: Record<string, string> }) =>
  new NextRequest(`http://localhost${path}`, {
    method: "POST",
    ...init,
    headers: { cookie: "access_token=t", ...init.headers },
  });

afterEach(() => vi.restoreAllMocks());

describe("voice proxy routes", () => {
  it("transcribe: non-multipart body is a 400, not a 502", async () => {
    const res = await transcribe(req("/api/v1/voice/transcribe", {
      body: "hi", headers: { "content-type": "text/plain" },
    }));
    expect(res.status).toBe(400);
  });

  it("transcribe: oversized upload is refused with 413 before it is read", async () => {
    const res = await transcribe(req("/api/v1/voice/transcribe", {
      body: "x", headers: { "content-length": String(20 * 1024 * 1024), "content-type": "text/plain" },
    }));
    expect(res.status).toBe(413);
  });

  it("synthesize: a hung backend becomes a 504", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(Object.assign(new Error("t"), { name: "TimeoutError" })));
    const res = await synthesize(req("/api/v1/voice/synthesize", { body: JSON.stringify({ text: "hi" }) }));
    expect(res.status).toBe(504);
    vi.unstubAllGlobals();
  });
});
