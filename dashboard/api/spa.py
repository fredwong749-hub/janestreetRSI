"""Serve the built front end (``dashboard/web/dist``) at ``/`` with client-side routing (DESIGN §5).

``StaticFiles(html=True)`` alone answers a deep link such as ``/research/F3-000012`` with 404 on refresh, because no
such file exists. This handler falls back to ``index.html`` for any extension-less path outside ``/api``, so the
React router resolves it; unknown ``/api/*`` paths and missing assets (``/assets/x.js``) stay 404 (the app's error
handler renders the contract's ``{error: {code, message}}``). Hashed assets are cached for a year, ``index.html``
never (a rebuild is picked up on the next load).
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.types import Scope

IMMUTABLE = "public, max-age=31536000, immutable"
NO_CACHE = "no-cache"


class SpaStaticFiles(StaticFiles):
    """StaticFiles with an ``index.html`` fallback for client-side routes."""

    @staticmethod
    def _is_route(path: str) -> bool:
        p = path.strip("/")
        return not (p == "api" or p.startswith("api/")) and "." not in p.rsplit("/", 1)[-1]

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            resp = await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404 or not self._is_route(path):
                raise
            resp = await super().get_response("index.html", scope)
        else:
            if resp.status_code == 404 and self._is_route(path):
                resp = await super().get_response("index.html", scope)
        if resp.status_code == 200:
            hashed = path.strip("/").startswith("assets/")
            resp.headers["Cache-Control"] = IMMUTABLE if hashed else NO_CACHE
        return resp


def mount_spa(app: FastAPI, dist: Path) -> bool:
    """Mount ``dist`` at ``/`` (after every API router). Returns False when there is no build."""
    if not (dist / "index.html").is_file():
        return False
    app.mount("/", SpaStaticFiles(directory=str(dist), html=True), name="web")
    return True
