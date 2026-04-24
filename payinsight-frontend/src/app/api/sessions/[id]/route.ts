import { NextRequest } from "next/server";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<Response> {
  const { id } = await params;
  const resp = await fetch(`${BACKEND_URL}/api/sessions/${id}`, {
    cache: "no-store",
  });
  return new Response(resp.body, {
    status: resp.status,
    headers: { "content-type": "application/json" },
  });
}

export async function PUT(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<Response> {
  const { id } = await params;
  const body = await req.text();
  const resp = await fetch(`${BACKEND_URL}/api/sessions/${id}`, {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body,
  });
  return new Response(resp.body, {
    status: resp.status,
    headers: { "content-type": "application/json" },
  });
}

export async function DELETE(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<Response> {
  const { id } = await params;
  const resp = await fetch(`${BACKEND_URL}/api/sessions/${id}`, {
    method: "DELETE",
  });
  return new Response(resp.body, {
    status: resp.status,
    headers: { "content-type": "application/json" },
  });
}
