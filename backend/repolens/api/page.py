"""Serves the built web page. The Docker image uses this, so it needs only one server. During development Vite does it."""

from pathlib import Path, PurePosixPath

from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.types import Scope

from repolens.settings import ROOT

PAGE = ROOT / "frontend" / "dist"


class Page(StaticFiles):
    """An address such as /report/abc is no file. The page itself knows what to show there, so it gets index.html."""

    def __init__(self, folder: Path = PAGE):
        super().__init__(directory=folder, html=True)

    async def get_response(self, path: str, scope: Scope) -> Response:
        address = PurePosixPath(scope["path"])
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            if error.status_code != 404 or address.suffix or address.parts[1:2] == ("api",):
                raise
            response = await super().get_response("index.html", scope)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-cache"  # after an update the browser must not show the old page
        return response
