import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/**
 * Public: / and /auth and /share
 * Do not force login on introduction.
 */
export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  // Explicitly allow introduction — never rewrite to auth
  if (pathname === "/" || pathname === "") {
    return NextResponse.next();
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/", "/auth/:path*", "/app/:path*"],
};
