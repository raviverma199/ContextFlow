from fastapi import FastAPI

from app.api.routes import health
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
)

app.include_router(health.router)


@app.get("/")
def root() -> dict:
    return {"message": f"Welcome to {settings.app_name} API"}
