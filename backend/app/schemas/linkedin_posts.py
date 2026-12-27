from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


LinkedInPostStatus = Literal["draft", "saved_for_later", "posted"]
LinkedInPostCategory = Literal["completion", "feature", "progress"]
LinkedInPostLanguage = Literal["english", "hindi", "urdu", "roman_urdu"]
LinkedInPostOutputLanguage = Literal["english"]


class LinkedInPostCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=160)
    category: LinkedInPostCategory
    content: str = Field(min_length=1, max_length=3000)


class LinkedInPostGenerate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: LinkedInPostCategory
    output_language: LinkedInPostOutputLanguage = "english"
    project_id: int = Field(gt=0)
    focus_commit_hash: str = Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
    ai_consent: bool
    user_context: str = Field(default="", max_length=2000)
    force_approve: bool = False
    approval_reason: str = Field(default="", max_length=500)


class AutomaticDraftUsageResponse(BaseModel):
    local_date: str
    drafts_used: int
    standard_draft_used: bool
    extra_draft_used: bool
    extra_approval_available: bool
    standard_daily_limit: int
    daily_maximum_with_approval: int


class LinkedInPostRegenerate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ai_consent: bool
    output_language: LinkedInPostOutputLanguage = "english"
    focus_commit_hash: str | None = Field(
        default=None,
        pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$",
    )
    user_context: str = Field(default="", max_length=2000)


class LinkedInPostUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=160)
    content: str | None = Field(default=None, min_length=1, max_length=3000)


class LinkedInPostStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: LinkedInPostStatus


class LinkedInPostResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    project_id: int | None
    project_name: str
    title: str
    category: LinkedInPostCategory
    output_language: LinkedInPostLanguage | None
    focus_commit_hash: str | None
    focus_subject: str | None
    focus_changed_files: list[str] = Field(default_factory=list)
    content: str
    markdown_path: str
    markdown_absolute_path: str
    markdown_url: str
    can_regenerate: bool
    status: LinkedInPostStatus
    posted_at: datetime | None
    created_at: datetime
    updated_at: datetime
