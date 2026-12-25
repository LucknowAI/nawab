import { describe, it, expect } from "vitest";
import { fail, forward, ok } from "../proxy";

describe("proxy envelope", () => {
  it("wraps success and failure", async () => {
    await expect(ok({ token: "t" }).json()).resolves.toEqual({ success: true, status_code: 200, message: { token: "t" } });
    const res = fail("Backend unreachable", 502);
    expect(res.status).toBe(502);
    await expect(res.json()).resolves.toEqual({ success: false, status_code: 502, message: "Backend unreachable" });
  });

  it("forwards the backend envelope and status unchanged", async () => {
    const body = { success: false, status_code: 404, message: "Conversation not found." };
    const res = await forward(new Response(JSON.stringify(body), { status: 404 }));
    expect(res.status).toBe(404);
    await expect(res.json()).resolves.toEqual(body);
  });

  it("wraps a non-JSON backend error", async () => {
    const res = await forward(new Response("<html>Bad gateway</html>", { status: 504 }));
    expect(res.status).toBe(504);
    await expect(res.json()).resolves.toMatchObject({ success: false, status_code: 504 });
  });
});
