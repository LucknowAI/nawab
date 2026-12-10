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

export const POST = async (req: NextRequest) => {
  const headers = authHeaders(req);
  if (!headers.Authorization) {
    return fail("Not authenticated", 401);
  }

  try {
    const formData = await req.formData();
    const upstream = await fetch(`${BACKEND}/api/v1/voice/transcribe`, {
      method: "POST",
      headers,
      body: formData,
    });
    return forward(upstream);
  } catch (err) {
    console.error("[voice/transcribe] proxy error:", err);
    return fail("Failed to reach backend", 502);
  }
};
