from fastapi import FastAPI

from app.api.routes import auth, health
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
)

app.include_router(health.router)
app.include_router(auth.router)


@app.get("/")
def root() -> dict:
    return {"message": f"Welcome to {settings.app_name} API"}
