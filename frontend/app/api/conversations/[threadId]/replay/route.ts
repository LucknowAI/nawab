import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";


/**
 * GET /api/conversations/[threadId]/replay
 * Proxy to GET {BACKEND}/api/v1/chat/conversations/{threadId}/replay
 *
 * Returns the conversation as ordered frontend-renderable events reconstructed
 * from the stored messages_snapshot. Used to restore tool calls and assistant
 * text when loading chat history.
 */
export const GET = async (
  req: NextRequest,
  context: { params: Promise<{ threadId: string }> }
) => {
  const { threadId } = await context.params;
  const accessToken = req.cookies.get("access_token")?.value;

  const headers: Record<string, string> = {};
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;

  try {
    const upstream = await fetch(
      `${BACKEND}/api/v1/chat/conversations/${encodeURIComponent(threadId)}/replay`,
      { headers }
    );

    return forward(upstream);
  } catch (err) {
    console.error("[conversations/replay] fetch error:", err);
    return fail("Failed to reach backend", 502);
  }
};
