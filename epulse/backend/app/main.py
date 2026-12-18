import os

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from . import api, auth
from .config import settings

app = FastAPI(title="ePulse", docs_url="/api/docs" if settings.env != "prod" else None, redoc_url=None,
              openapi_url="/api/openapi.json" if settings.env != "prod" else None)


@app.middleware("http")
async def guard(request: Request, call_next):
    # CSRF: browsers can't add this header to a cross-site form post
    if request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("x-epulse") != "1":
        return JSONResponse({"detail": "Missing X-EPulse header"}, status_code=400)
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, session_cookie="epulse_session",
                   max_age=settings.session_hours * 3600, same_site="lax", https_only=settings.cookie_secure)

app.include_router(auth.router)
app.include_router(api.router)


@app.get("/api/health")
def health():
    return {"ok": True, "env": settings.env, "version": api.VERSION}


# the built front end (frontend/dist), when present, is served by the same process
_dist = os.getenv("FRONTEND_DIST", os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist"))
if os.path.isdir(_dist):
    app.mount("/assets", StaticFiles(directory=os.path.join(_dist, "assets")), name="static")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        f = os.path.abspath(os.path.join(_dist, path))
        if path and f.startswith(os.path.abspath(_dist) + os.sep) and os.path.isfile(f):
            # hashed files under /assets never change; the rest (icons, manifest) may, so the browser must ask each time
            return FileResponse(f, headers={"Cache-Control": "no-cache"})
        return FileResponse(os.path.join(_dist, "index.html"), headers={"Cache-Control": "no-cache"})
