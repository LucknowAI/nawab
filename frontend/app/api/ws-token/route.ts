import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward, ok } from "@/app/lib/proxy";

/**
 * GET /api/ws-token
 *
 * Mints a short-lived, single-use WebSocket ticket via the backend.
 * The long-lived JWT stays in the HttpOnly cookie and is never returned to JS.
 */
export const GET = async (req: NextRequest) => {
  const accessToken = req.cookies.get("access_token")?.value;
  if (!accessToken) {
    return fail("Not authenticated", 401);
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND}/api/v1/auth/ws-ticket`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        Accept: "application/json",
      },
    });
  } catch (err) {
    console.error("[ws-token] backend unreachable:", err);
    return fail("Backend unreachable", 502);
  }

  if (!upstream.ok) return forward(upstream);
  const data = await upstream.json().catch(() => ({}));

  // Backend ok() envelope: { success, status_code, message: { ticket, expires_in } }
  const payload =
    data && typeof data === "object" && "message" in data
      ? (data as { message: { ticket?: string } }).message
      : (data as { ticket?: string });
  const ticket = payload?.ticket;
  if (!ticket) {
    return fail("Ticket unavailable", 502);
  }

  return ok({ token: ticket });
};
