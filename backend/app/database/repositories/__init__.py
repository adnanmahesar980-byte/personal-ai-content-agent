"""Repositories used by the LinkedIn content agent."""

from app.database.repositories.linkedin_posts import LinkedInPostRepository
from app.database.repositories.workspace_analyses import WorkspaceAnalysisRepository

__all__ = [
    "LinkedInPostRepository",
    "WorkspaceAnalysisRepository",
]
