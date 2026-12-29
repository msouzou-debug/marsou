import { NextResponse, type NextRequest } from "next/server";
import { isItSupportOnly } from "@ecapital/shared";
import { isPublicPath, PATH_HEADER, SESSION_COOKIE } from "@/auth/cookies";
import { IT_SUPPORT_HOME, isItSupportPath, rolesInToken } from "@/auth/it-support";

// The gate (R01). Next 16 calls this file `proxy.ts`; it is the former
// `middleware.ts` under its new name, and it runs before any route renders.
//
// RULE: everything except `/sign-in`, `/preview` (the dev-only component
// gallery, ADR-0004) and `/api/*` (the same-origin proxy route, ADR-0005's
// "status" paragraph) needs a session. `/api/proxy/*` checks for the cookie
// itself and answers 401 without it — this file does
// not need to gate it too. This file checks that the cookie is *there*, not
// that it is good: whether the token still verifies is the API's answer to
// give, and asking it here would put a network call in front of every
// request, including the ones for CSS. The `(app)` layout does the real
// check once, with `getSession()`.
//
// RULE: never a redirect loop (UI instructions §6). Two cases, one hop each:
//   - no cookie        -> /sign-in?next=<path>, and /sign-in is outside the gate.
//   - cookie rejected  -> the layout sends the caller to /sign-in?…&stale=1,
//                         and we delete the cookie on the way through, so the
//                         next request is the "no cookie" case, not this one
//                         again.
export const STALE_PARAM = "stale";

/** Next's own requests and files with an extension: never a page. */
const NOT_A_PAGE = /^\/_next\/|\.[A-Za-z0-9]+$/;

export function proxy(request: NextRequest): NextResponse {
  const { pathname, search } = request.nextUrl;

  if (pathname === "/sign-in" && request.nextUrl.searchParams.has(STALE_PARAM)) {
    const response = NextResponse.next();
    response.cookies.delete(SESSION_COOKIE);
    return response;
  }

  if (isPublicPath(pathname)) return NextResponse.next();
  if (request.cookies.has(SESSION_COOKIE)) {
    // RULE (ADR-0041): an account that is IT and nothing else has one page.
    // Here and not in the `(app)` layout, because a layout is not rendered
    // again when the browser moves between pages, and because the page that
    // was asked for never starts to render or to call the API.
    if (
      !isItSupportPath(pathname) &&
      !NOT_A_PAGE.test(pathname) &&
      isItSupportOnly(rolesInToken(request.cookies.get(SESSION_COOKIE)?.value))
    ) {
      const home = request.nextUrl.clone();
      home.pathname = IT_SUPPORT_HOME;
      home.search = "";
      return NextResponse.redirect(home);
    }
    // OWNER UAT 25/11/2026: where the user is, for the layout's «sign in
    // again and come back here» when the API rejects the cookie.
    const forwarded = new Headers(request.headers);
    forwarded.set(PATH_HEADER, `${pathname}${search}`);
    return NextResponse.next({ request: { headers: forwarded } });
  }

  const url = request.nextUrl.clone();
  url.pathname = "/sign-in";
  url.search = "";
  url.searchParams.set("next", `${pathname}${search}`);
  return NextResponse.redirect(url);
}

export const config = {
  // Everything but the build output, the brand assets and the favicon. A
  // matcher that caught those would send the sign-in page's own stylesheet
  // through the gate and leave it unstyled.
  matcher: ["/((?!_next/static|_next/image|brand|favicon.ico|icon.svg).*)"],
};
