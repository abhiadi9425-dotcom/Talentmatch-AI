"""Serve the built frontend and API from one origin on Render."""

from pathlib import Path

from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.main import app

frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})
