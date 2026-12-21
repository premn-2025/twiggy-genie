// Passes every /api call on to the Python API.
// The login token lives in an httpOnly cookie, so scripts in the page can never read it. This file adds it to each request.
import { NextRequest, NextResponse } from "next/server";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
const COOKIE = "twiggy_session";

export const maxDuration = 60; // seconds: a chat reply, or waking the free server, can be slow

async function forward(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const token = request.cookies.get(COOKIE)?.value;
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  let answer: Response;
  try {
    answer = await fetch(API_URL + pathname + search, {
      method: request.method,
      headers,
      body: request.method === "GET" ? undefined : await request.text(),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json({ code: "API_DOWN", message: "The Twiggy server is not answering. Try again in a minute." }, { status: 502 });
  }

  // Logging in: keep the token in the cookie and do not show it to the page.
  if (answer.ok && (pathname === "/api/login" || pathname === "/api/signup")) {
    const response = NextResponse.json({ ok: true });
    response.cookies.set(COOKIE, (await answer.json()).token, {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax", // other websites cannot send it with their own POST requests
      path: "/",
      maxAge: 7 * 24 * 60 * 60,
    });
    return response;
  }

  const response = new NextResponse(answer.status === 204 ? null : answer.body, {
    status: answer.status,
    headers: { "Content-Type": answer.headers.get("Content-Type") ?? "application/json", "Cache-Control": "no-store, no-transform" },
  });
  if (pathname === "/api/logout") response.cookies.delete(COOKIE);
  return response;
}

export { forward as GET, forward as POST, forward as PUT, forward as DELETE };
