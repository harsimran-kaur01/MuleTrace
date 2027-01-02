"""Checks applied to every request, and the two login dependencies used by routes."""
import hmac
import os
import time
from collections import defaultdict, deque
from urllib.parse import urlsplit

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from ..services import services

COOKIE = "mt_session"
MAX_BODY = 16 * 1024
LIMITS = {"auth": 10, "post": 60}  # POSTs per visitor per minute
recent = defaultdict(deque)

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; img-src 'self' data:; object-src 'none'; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def behind_proxy():
    return os.environ.get("TRUST_PROXY") == "1"


def visitor(request):
    """X-Forwarded-For is written by the client unless a proxy we trust appends to it,
    so it is used only when TRUST_PROXY=1, and then only the last entry."""
    forwarded = request.headers.get("x-forwarded-for")
    if behind_proxy() and forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "?"


def is_https(request):
    return request.url.scheme == "https" or (behind_proxy() and request.headers.get("x-forwarded-proto") == "https")


def _refuse(request):
    """Reasons to reject a POST before any route sees it."""
    bucket = "auth" if request.url.path.startswith("/api/auth/") else "post"
    times, now = recent[(bucket, visitor(request))], time.monotonic()
    while times and now - times[0] > 60:
        times.popleft()
    if len(times) >= LIMITS[bucket]:
        return 429, "Too many requests. Wait a minute and try again."
    times.append(now)
    if len(recent) > 5000:
        recent.clear()

    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        return 403, "Cross-site request refused"
    if "transfer-encoding" in request.headers:
        return 411, "Send a Content-Length"
    length = request.headers.get("content-length", "0")
    if not length.isdigit() or int(length) > MAX_BODY:
        return 413, "Request is too large"
    if int(length) and not request.headers.get("content-type", "").startswith("application/json"):
        return 415, "Only JSON is accepted"
    return None


async def protect(request: Request, call_next):
    refused = _refuse(request) if request.method == "POST" else None
    response = JSONResponse({"detail": refused[1]}, refused[0]) if refused else await call_next(request)
    if not request.url.path.startswith("/docs"):
        response.headers.update(HEADERS)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if is_https(request):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


def user(request: Request):
    """A signed-in user. Anything that changes state must also echo the CSRF token."""
    session = services.accounts.session(request.cookies.get(COOKIE))
    if not session:
        raise HTTPException(401, "Sign in first")
    if request.method not in ("GET", "HEAD"):
        sent = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(sent.encode(), session["csrf"].encode()):
            raise HTTPException(403, "Missing or wrong CSRF token")
    return session


def admin(request: Request):
    session = user(request)
    if session["role"] != "admin":
        raise HTTPException(403, "Only an admin can change the live model")
    return session
