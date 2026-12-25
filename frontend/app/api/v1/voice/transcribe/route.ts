import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";

/**
 * POST /api/v1/voice/transcribe
 * Proxies multipart audio to the FastAPI STT endpoint.
 * Upstream returns the monorepo ok() envelope; this route forwards it as-is.
 */

function authHeaders(req: NextRequest): Record<string, string> {
  const token = req.cookies.get("access_token")?.value;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

// Backend rejects uploads over 8 MiB; refuse early instead of buffering them here first.
const MAX_BODY_BYTES = 9 * 1024 * 1024;
const UPSTREAM_TIMEOUT_MS = 40_000;

export const POST = async (req: NextRequest) => {
  const headers = authHeaders(req);
  if (!headers.Authorization) {
    return fail("Not authenticated", 401);
  }

  if (Number(req.headers.get("content-length")) > MAX_BODY_BYTES) {
    return fail("Audio is too large", 413);
  }

  let formData: FormData;
  try {
    formData = await req.formData();
  } catch {
    return fail("Expected multipart form data", 400);
  }

  try {
    const upstream = await fetch(`${BACKEND}/api/v1/voice/transcribe`, {
      method: "POST",
      headers,
      body: formData,
      signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
    });
    return forward(upstream);
  } catch (err) {
    console.error("[voice/transcribe] proxy error:", err);
    return (err as Error)?.name === "TimeoutError"
      ? fail("Speech recognition timed out", 504)
      : fail("Failed to reach backend", 502);
  }
};
