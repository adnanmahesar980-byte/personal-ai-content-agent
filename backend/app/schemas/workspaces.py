from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class WorkspaceAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    workspace_path: str = Field(min_length=1, max_length=4096)


class WorkspaceAnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis_id: int
    project_id: int
    project_name: str
    workspace_path: str
    project_description: str
    analysis: dict[str, Any]
    is_active: bool
    approved_at: str
    analyzed_at: str
    pending_meaningful_changes: list[dict[str, Any]] = Field(default_factory=list)


class WorkspaceReportSection(BaseModel):
    title: str
    content: str


class WorkspaceReportResponse(BaseModel):
    project_name: str
    report_path: str
    markdown_url: str
    sections: list[WorkspaceReportSection]


class AIProviderSettingsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str
    configured: bool
