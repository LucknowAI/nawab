import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";


export const DELETE = async (
  req: NextRequest,
  context: { params: Promise<{ threadId: string }> }
) => {
  const { threadId } = await context.params;
  const accessToken = req.cookies.get("access_token")?.value;

  const headers: Record<string, string> = {};
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;

  try {
    const upstream = await fetch(
      `${BACKEND}/api/v1/chat/conversations/${encodeURIComponent(threadId)}`,
      { method: "DELETE", headers }
    );

    return forward(upstream);
  } catch (err) {
    console.error("[conversations/delete] fetch error:", err);
    return fail("Failed to reach backend", 502);
  }
};
