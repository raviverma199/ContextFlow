from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api.routes import auth, chat, documents, health
from app.core.config import settings

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)


@app.get("/")
def root() -> dict:
    return {"message": f"Welcome to {settings.app_name} API", "viewer": "/viewer"}


@app.get("/viewer", include_in_schema=False)
def citation_viewer() -> FileResponse:
    return FileResponse(STATIC_DIR / "citation_viewer.html")
