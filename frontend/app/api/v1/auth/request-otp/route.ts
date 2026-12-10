import { NextRequest } from "next/server";
import { BACKEND } from "@/app/lib/backend";
import { fail, forward } from "@/app/lib/proxy";


export const POST = async (req: NextRequest) => {
  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return fail("Invalid JSON body", 400);
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND}/api/v1/auth/request-otp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (err) {
    console.error("[auth/request-otp] backend unreachable:", err);
    return fail("Backend unreachable", 502);
  }

  return forward(upstream);
};
