from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import PlainTextResponse

from app.api.dependencies import get_linkedin_post_service
from app.schemas.linkedin_posts import (
    LinkedInPostCreate,
    LinkedInPostGenerate,
    LinkedInPostRegenerate,
    LinkedInPostResponse,
    LinkedInPostStatusUpdate,
    LinkedInPostUpdate,
    AutomaticDraftUsageResponse,
)
from app.services.linkedin_post_service import LinkedInPostService


router = APIRouter(prefix="/api/linkedin-posts", tags=["linkedin-posts"])
LinkedInPostServiceDependency = Annotated[
    LinkedInPostService,
    Depends(get_linkedin_post_service),
]


@router.get("", response_model=list[LinkedInPostResponse])
def list_linkedin_posts(service: LinkedInPostServiceDependency) -> list[dict]:
    return service.list()


@router.get(
    "/automatic-usage",
    response_model=AutomaticDraftUsageResponse,
)
def get_automatic_draft_usage(
    service: LinkedInPostServiceDependency,
) -> dict:
    return service.automatic_draft_usage()


@router.post(
    "",
    response_model=LinkedInPostResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_linkedin_post(
    payload: LinkedInPostCreate,
    service: LinkedInPostServiceDependency,
) -> dict:
    return service.create_manual(payload.title, payload.category, payload.content)


@router.post(
    "/generate",
    response_model=LinkedInPostResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_linkedin_post(
    payload: LinkedInPostGenerate,
    service: LinkedInPostServiceDependency,
) -> dict:
    return service.generate(
        payload.category,
        payload.output_language,
        payload.project_id,
        payload.focus_commit_hash,
        payload.ai_consent,
        payload.user_context,
        payload.force_approve,
        payload.approval_reason,
    )


@router.post("/{post_id}/regenerate", response_model=LinkedInPostResponse)
def regenerate_linkedin_post(
    post_id: int,
    payload: LinkedInPostRegenerate,
    service: LinkedInPostServiceDependency,
) -> dict:
    return service.regenerate(
        post_id,
        payload.ai_consent,
        payload.user_context,
        payload.output_language,
        payload.focus_commit_hash,
    )


@router.get("/{post_id}/markdown", response_class=PlainTextResponse)
def get_linkedin_post_markdown(
    post_id: int,
    service: LinkedInPostServiceDependency,
) -> PlainTextResponse:
    return PlainTextResponse(service.markdown(post_id), media_type="text/markdown")


@router.get("/{post_id}", response_model=LinkedInPostResponse)
def get_linkedin_post(
    post_id: int,
    service: LinkedInPostServiceDependency,
) -> dict:
    return service.get(post_id)


@router.patch("/{post_id}", response_model=LinkedInPostResponse)
def update_linkedin_post(
    post_id: int,
    payload: LinkedInPostUpdate,
    service: LinkedInPostServiceDependency,
) -> dict:
    return service.update_content(post_id, payload.title, payload.content)


@router.put("/{post_id}/status", response_model=LinkedInPostResponse)
def update_linkedin_post_status(
    post_id: int,
    payload: LinkedInPostStatusUpdate,
    service: LinkedInPostServiceDependency,
) -> dict:
    return service.update_status(post_id, payload.status)


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_linkedin_post(
    post_id: int,
    service: LinkedInPostServiceDependency,
) -> Response:
    service.delete(post_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
