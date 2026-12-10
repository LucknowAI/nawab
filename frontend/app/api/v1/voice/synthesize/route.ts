import { NextRequest, NextResponse } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";

/**
 * POST /api/v1/voice/synthesize
 * Proxies JSON text → raw WAV from FastAPI TTS.
 * Upstream returns binary audio on success (not the ok() envelope).
 */

export const maxDuration = 300;

function authHeaders(req: NextRequest): Record<string, string> {
  const token = req.cookies.get("access_token")?.value;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export const POST = async (req: NextRequest) => {
  const headers = authHeaders(req);
  if (!headers.Authorization) {
    return fail("Not authenticated", 401);
  }

  let body: string;
  try {
    body = await req.text();
  } catch {
    return fail("Invalid request body", 400);
  }

  try {
    const upstream = await fetch(`${BACKEND}/api/v1/voice/synthesize`, {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body,
    });

    if (!upstream.ok) return forward(upstream);

    const audio = await upstream.arrayBuffer();
    return new NextResponse(audio, {
      status: 200,
      headers: {
        "Content-Type": upstream.headers.get("Content-Type") || "audio/wav",
        "Cache-Control": "no-store",
      },
    });
  } catch (err) {
    console.error("[voice/synthesize] proxy error:", err);
    return fail("Failed to reach backend", 502);
  }
};
