import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";

/**
 * POST /api/v1/chat/new
 *
 * Creates a new conversation in the backend and returns its thread_id.
 * Called by page.tsx before opening a WebSocket connection.
 * Returns: { thread_id: string, city_id: string, greeting: string }
 */

export const POST = async (req: NextRequest) => {
  const accessToken = req.cookies.get("access_token")?.value;

  if (!accessToken) {
    return fail("Not authenticated", 401);
  }

  let body: unknown;
  try {
    body = await req.json();
  } catch {
    // city_id is optional — an empty body is valid for this endpoint
    body = {};
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND}/api/v1/chat/new`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: JSON.stringify(body),
    });
  } catch (err) {
    console.error("[chat/new] backend unreachable:", err);
    return fail("Backend unreachable", 502);
  }

  return forward(upstream);
};
