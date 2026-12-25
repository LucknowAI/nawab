/**
 * Response helpers for the API proxy routes. Same envelope as the backend's
 * src/schemas/response.py: {success, status_code, message}.
 */
import { NextResponse } from "next/server";

export function ok(message: unknown, status = 200) {
  return NextResponse.json({ success: true, status_code: status, message }, { status });
}

export function fail(message: unknown, status = 500) {
  return NextResponse.json({ success: false, status_code: status, message }, { status });
}

/** Pass a backend response, already enveloped, through with its status. */
export async function forward(upstream: Response) {
  try {
    return NextResponse.json(await upstream.json(), { status: upstream.status });
  } catch {
    // Not JSON — e.g. a gateway's HTML error page.
    return fail("Invalid response from backend", upstream.ok ? 502 : upstream.status);
  }
}
