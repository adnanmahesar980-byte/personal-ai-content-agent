from typing import Annotated

from fastapi import Depends, Request

from app.config import AI_API_BASE_URL, AI_API_KEY, AI_MODEL, AI_PROVIDER
from app.database import SQLiteDatabase
from app.database.repositories.linkedin_posts import LinkedInPostRepository
from app.database.repositories.workspace_analyses import WorkspaceAnalysisRepository
from app.schemas.workspaces import AIProviderSettingsResponse
from app.services.ai_post_generator import AIPostGenerator
from app.services.linkedin_post_service import LinkedInPostService
from app.services.markdown_post_store import MarkdownPostStore
from app.services.workspace_analyzer import WorkspaceAnalyzer
from app.services.workspace_service import WorkspaceService


def get_database(request: Request) -> SQLiteDatabase:
    return request.app.state.database


def get_workspace_repository(
    database: Annotated[SQLiteDatabase, Depends(get_database)],
) -> WorkspaceAnalysisRepository:
    return WorkspaceAnalysisRepository(database)


def get_workspace_service(
    repository: Annotated[
        WorkspaceAnalysisRepository,
        Depends(get_workspace_repository),
    ],
) -> WorkspaceService:
    return WorkspaceService(repository, WorkspaceAnalyzer())


def get_markdown_post_store() -> MarkdownPostStore:
    return MarkdownPostStore()


def get_linkedin_post_service(
    database: Annotated[SQLiteDatabase, Depends(get_database)],
    workspace_repository: Annotated[
        WorkspaceAnalysisRepository,
        Depends(get_workspace_repository),
    ],
    markdown_store: Annotated[
        MarkdownPostStore,
        Depends(get_markdown_post_store),
    ],
) -> LinkedInPostService:
    return LinkedInPostService(
        LinkedInPostRepository(database),
        workspace_repository,
        markdown_store,
        AIPostGenerator(),
    )


def get_ai_provider_settings() -> AIProviderSettingsResponse:
    return AIProviderSettingsResponse(
        provider=AI_PROVIDER,
        model=AI_MODEL or "Not configured",
        configured=bool(AI_API_BASE_URL and AI_API_KEY and AI_MODEL),
    )
