import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";


/**
 * GET /api/conversations
 * Proxy to GET {BACKEND}/chat/conversations
 * Returns the list of conversations for the logged-in user, newest first.
 *
 * Query params forwarded: limit, page
 */
export const GET = async (req: NextRequest) => {
  const accessToken = req.cookies.get("access_token")?.value;

  const headers: Record<string, string> = {};
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;

  // Forward limit / page query params
  const { searchParams } = new URL(req.url);
  const qs = searchParams.toString();
  const url = `${BACKEND}/api/v1/chat/conversations${qs ? `?${qs}` : ""}`;

  try {
    const upstream = await fetch(url, { headers });

    return forward(upstream);
  } catch (err) {
    console.error("[conversations] fetch error:", err);
    return fail("Failed to reach backend", 502);
  }
};
