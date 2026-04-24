import { NextRequest } from "next/server";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function GET(req: NextRequest): Promise<Response> {
  const userId = req.nextUrl.searchParams.get("user_id") ?? "demo_user";
  const resp = await fetch(
    `${BACKEND_URL}/api/sessions?user_id=${encodeURIComponent(userId)}`,
    { cache: "no-store" },
  );
  return new Response(resp.body, {
    status: resp.status,
    headers: { "content-type": "application/json" },
  });
}

export async function POST(req: NextRequest): Promise<Response> {
  const body = await req.text();
  const resp = await fetch(`${BACKEND_URL}/api/sessions`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body,
  });
  return new Response(resp.body, {
    status: resp.status,
    headers: { "content-type": "application/json" },
  });
}
