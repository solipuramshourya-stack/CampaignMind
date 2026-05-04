"""
CampaignMind FastAPI app entrypoint.

Wires up all routers and serves static uploads. The launcher in `run.py` boots
this with uvicorn (`app.main:app`).

Endpoints (all under /api):
  POST /api/audience         build audience profile + creative direction
  POST /api/trends           niche trend report
  POST /api/calendar         generate calendar of posts
  POST /api/scope            campaign forecast
  POST /api/creative-image   story / carousel image generation
  POST /api/reel             reel generation (Server-Sent Events stream)
  GET  /api/reel/{id}/preview     stream finished mp4 inline
  GET  /api/reel/{id}/download    download finished mp4
  POST /api/uploads          upload a reference image (multipart)
  GET  /uploads/{name}       static serve of uploaded / generated images
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.routers import audience, calendar, creative_images, reel, scope, trends, uploads

# Load secrets from the nearest .env file. We walk up from this file so the
# server runs whether you launch it from backend/, campaignmind/, or the repo
# root. Falls back to the default `load_dotenv()` search if nothing matches.
_here = Path(__file__).resolve().parent
for env_path in (
    _here.parent / ".env",
    _here.parent.parent / ".env",
    _here.parent.parent.parent / ".env",
):
    if env_path.exists():
        load_dotenv(env_path)
        break
else:
    load_dotenv()

app = FastAPI(title="CampaignMind API", version="0.1.0")

# CORS allowlist for the Vite dev server (frontend at :5173 by default).
_origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
_origins_list = [o.strip() for o in _origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Routers ---------------------------------------------------------------
app.include_router(audience.router)
app.include_router(calendar.router)
app.include_router(reel.router)
app.include_router(scope.router)
app.include_router(creative_images.router)
app.include_router(trends.router)
app.include_router(uploads.router)

# --- Static uploads --------------------------------------------------------
# /uploads/{name} serves both user-uploaded reference images AND generated
# story/carousel images so the React app can <img src> them directly.
_uploads_dir = Path(
    os.environ.get(
        "UPLOAD_STORAGE_DIR",
        str(Path(__file__).resolve().parent / "var" / "uploads"),
    )
)
_uploads_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(_uploads_dir)), name="uploads")


@app.get("/")
def root() -> dict[str, str]:
    """Friendly landing payload so opening the API in a browser is not a 404."""
    return {
        "service": "CampaignMind API",
        "docs": "/docs",
        "health": "/api/health",
        "ui_hint": "Vite UI: http://127.0.0.1:5173 — ReelForge: POST /api/reel (SSE), GET /api/reel/{post_id}/preview|download",
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness probe used by the dev tooling and smoke tests."""
    return {"status": "ok"}
