import { NextRequest, NextResponse } from "next/server";
export function proxy(request: NextRequest) {
  if (!request.cookies.has("nexus_session")) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  return NextResponse.next();
}
export const config = {
  matcher: ["/dashboard/:path*", "/projects/:path*", "/discovery/:path*", "/datasets/:path*", "/assistant/:path*", "/targets/:path*", "/molecules/:path*", "/design-studio/:path*", "/model-observatory/:path*", "/model-router/:path*", "/analysis/:path*", "/virtual-chemistry/:path*", "/candidates/:path*", "/experiments/:path*", "/active-learning/:path*", "/feedback/:path*", "/reports/:path*", "/governance/:path*", "/settings/:path*"],
};
