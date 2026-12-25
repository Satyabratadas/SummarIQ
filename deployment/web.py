"""What the public can reach: the page, and the parts of the API that it uses.

Visitors can call the API without the page, so what they send is not trusted.
"""
import os
from collections import Counter
from pathlib import Path

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.staticfiles import StaticFiles

from src import app, config, visitors

PAGE = Path(__file__).parent.parent / "frontend" / "dist"
# Proxies in front of the app. Without the right number, a visitor cannot be told
# from the proxy, or can make up an address.
PROXIES = int(os.getenv("SUMMARIQ_PROXIES", "0"))

# Not public: /metrics and the documentation of the API.
WORK = {"/summarize", "/summarize-arxiv", "/compare-arxiv", "/compare-files"}
PUBLIC = {("GET", "/settings"), ("POST", "/feedback"), *(("POST", path) for path in WORK)}
# Papers and comparisons at the same time. Each one keeps a thread busy, and the
# server has 40 of them, which also send the files of the page.
MAX_RUNNING = 20
MAX_RUNNING_VISITOR = 3

SECURITY = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


class Web:
    def __init__(self, api, page):
        self.api, self.page = api, page
        self.running = Counter()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return

        async def send_safely(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY)
                headers["Cache-Control"] = (
                    # The names of these files change with their content.
                    "public, max-age=31536000, immutable"
                    if scope["path"].startswith("/assets/") and message["status"] == 200
                    else "no-cache"
                )
            await send(message)

        try:
            if scope["path"].startswith("/api/"):
                await self.call_api(scope, receive, send_safely)
            else:
                await self.page(scope, receive, send_safely)
        except HTTPException as e:
            answer = JSONResponse({"detail": e.detail}, e.status_code)
            await answer(scope, receive, send_safely)

    async def call_api(self, scope, receive, send):
        path = scope["path"].removeprefix("/api")
        headers = Headers(scope=scope)
        if scope["method"] == "OPTIONS" and "origin" in headers:
            # A browser asks first whether another website may send this request. The
            # API answers it by SUMMARIQ_CORS_ORIGINS, before it looks at the path.
            if (headers.get("access-control-request-method"), path) in PUBLIC:
                return await self.api({**scope, "path": path, "raw_path": path.encode()}, receive, send)
        if (scope["method"], path) not in PUBLIC:
            raise HTTPException(404, "Not found.")
        if scope["method"] == "POST":
            check_size(headers.get("content-length"))

        forwarded = ",".join(headers.getlist("x-forwarded-for"))
        visitor = visitors.address(scope["client"][0], forwarded, PROXIES)
        # Replaces the header when a visitor sent one.
        name = visitors.HEADER.lower().encode()
        scope = {
            **scope, "path": path, "raw_path": path.encode(),
            "headers": [h for h in scope["headers"] if h[0].lower() != name]
            + [(name, visitor.encode("latin-1", "replace"))],
        }
        if path not in WORK:
            return await self.api(scope, receive, send)

        visitor = visitors.network(visitor)
        if self.running[visitor] >= MAX_RUNNING_VISITOR:
            raise HTTPException(
                429, "Your earlier papers are still being read. Please wait for them first."
            )
        if self.running.total() >= MAX_RUNNING:
            raise HTTPException(503, "SummarIQ is busy right now. Please try again in a minute.")
        self.running[visitor] += 1
        try:
            await self.api(scope, receive, send)
        finally:
            self.running[visitor] -= 1
            if not self.running[visitor]:
                del self.running[visitor]


def check_size(length):
    """Refuse a request that is too large before any of it is read."""
    if not (length or "").isdigit():
        raise HTTPException(411, "The size of the request is missing.")
    if int(length) > (config.MAX_UPLOAD_MB + 1) * 1024 * 1024:  # 1 MB for the form around it
        raise HTTPException(413, f"The file is larger than {config.MAX_UPLOAD_MB} MB.")


def create():
    if not (PAGE / "index.html").exists():
        raise SystemExit("Build the page first: cd frontend && npm ci && npm run build")
    return Web(app.app, StaticFiles(directory=PAGE, html=True))
