from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.errors import (
    APIException,
    handle_api_exception,
    handle_http_exception,
    handle_unexpected_exception,
    handle_validation_exception,
)
from app.api.routes.health import router as health_router
from app.api.routes.linkedin_posts import router as linkedin_posts_router
from app.api.routes.settings import router as settings_router
from app.api.routes.workspaces import router as workspaces_router
from app.config import APP_NAME, DATABASE_PATH
from app.database import SQLiteDatabase


FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def create_app(serve_frontend: bool = True) -> FastAPI:
    application = FastAPI(
        title=APP_NAME,
        description="Local VS Code workspace analysis and LinkedIn post generation.",
    )
    application.state.database = SQLiteDatabase(DATABASE_PATH)
    application.add_exception_handler(APIException, handle_api_exception)
    application.add_exception_handler(
        RequestValidationError,
        handle_validation_exception,
    )
    application.add_exception_handler(StarletteHTTPException, handle_http_exception)
    application.add_exception_handler(Exception, handle_unexpected_exception)
    application.include_router(health_router)
    application.include_router(workspaces_router)
    application.include_router(settings_router)
    application.include_router(linkedin_posts_router)

    if serve_frontend and FRONTEND_DIR.exists():
        application.mount(
            "/",
            StaticFiles(directory=FRONTEND_DIR, html=True),
            name="frontend",
        )
    return application


app = create_app()
