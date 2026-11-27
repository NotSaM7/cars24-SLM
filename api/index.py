"""Vercel serverless entrypoint for the Cars24 SLM FastAPI backend."""

import os
import sys
from urllib.parse import parse_qsl, urlencode

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app.main import app as fastapi_app  # noqa: E402


class VercelPathMiddleware:
    """Restores the original request path when Vercel rewrites to /api/index.py?__path=..."""

    def __init__(self, asgi_app):
        self.asgi_app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") in {"http", "websocket"}:
            raw_qs = scope.get("query_string", b"").decode("latin-1")
            if "__path=" in raw_qs:
                params = parse_qsl(raw_qs, keep_blank_values=True)
                restored_path = None
                filtered = []
                for k, v in params:
                    if k == "__path" and restored_path is None:
                        restored_path = v
                    else:
                        filtered.append((k, v))
                if restored_path:
                    scope = dict(scope)
                    scope["path"] = restored_path
                    scope["raw_path"] = restored_path.encode("utf-8")
                    scope["query_string"] = urlencode(filtered).encode("latin-1")
        await self.asgi_app(scope, receive, send)


app = VercelPathMiddleware(fastapi_app)
