from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from app.api.dependencies import get_workspace_service
from app.schemas.workspaces import (
    WorkspaceAnalysisResponse,
    WorkspaceAnalyzeRequest,
    WorkspaceReportResponse,
)
from app.services.workspace_service import WorkspaceService


router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])
WorkspaceServiceDependency = Annotated[
    WorkspaceService,
    Depends(get_workspace_service),
]


@router.get("", response_model=list[WorkspaceAnalysisResponse])
def list_workspaces(service: WorkspaceServiceDependency) -> list[dict]:
    return service.list()


@router.get("/active", response_model=WorkspaceAnalysisResponse)
def get_active_workspace(service: WorkspaceServiceDependency) -> dict:
    return service.active()


@router.post("/analyze", response_model=WorkspaceAnalysisResponse)
def analyze_workspace(
    payload: WorkspaceAnalyzeRequest,
    service: WorkspaceServiceDependency,
) -> dict:
    return service.analyze(payload.workspace_path)


@router.put("/{project_id}/activate", response_model=WorkspaceAnalysisResponse)
def activate_workspace(
    project_id: int,
    service: WorkspaceServiceDependency,
) -> dict:
    return service.activate(project_id)


@router.post("/report", response_model=WorkspaceReportResponse)
def generate_workspace_report(service: WorkspaceServiceDependency) -> dict:
    return service.report()


@router.get("/report/markdown", response_class=PlainTextResponse)
def download_workspace_report(
    service: WorkspaceServiceDependency,
) -> PlainTextResponse:
    return PlainTextResponse(
        service.markdown_report(),
        media_type="text/markdown",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{service.markdown_report_filename()}"'
            )
        },
    )
