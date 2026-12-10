import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";

/**
 * GET /api/mock-conversations
 * Proxies to GET {NEXT_PUBLIC_BACKEND_URL}/api/v1/chat/mock/conversations
 * Returns the list of captured replay files from the backend.
 */
export const GET = async (req: NextRequest) => {
  const accessToken = req.cookies.get("access_token")?.value;

  const headers: Record<string, string> = {};
  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }

  try {
    const upstream = await fetch(
      `${BACKEND}/api/v1/chat/mock/conversations`,
      { headers }
    );

    return forward(upstream);
  } catch (err) {
    console.error("[mock-conversations] fetch error:", err);
    return fail("Failed to reach backend", 502);
  }
};
