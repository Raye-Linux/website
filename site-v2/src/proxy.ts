import { NextResponse, type NextRequest } from "next/server";
import { routes } from "@/lib/locales";

export function proxy(request: NextRequest) {
  const bytes = new Uint8Array(18);
  crypto.getRandomValues(bytes);
  const nonce = Buffer.from(bytes).toString("base64");
  const { pathname } = request.nextUrl;
  const donate = pathname === routes.donate.fr || pathname === routes.donate.en;
  const csp =
    `default-src 'self'; script-src 'self' 'nonce-${nonce}' 'strict-dynamic'; ` +
    "style-src 'self' 'unsafe-inline'; " +
    `img-src 'self' https://rayelinux.com blob: data:${donate ? " https://graph.hcb.hackclub.com" : ""}; ` +
    (donate ? "frame-src https://hcb.hackclub.com; " : "") +
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'";

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: [
    {
      source: "/((?!_next/static|_next/image|assets/|favicon\\.ico|robots\\.txt|sitemap\\.xml|stats\\.json|team-avatars/).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
