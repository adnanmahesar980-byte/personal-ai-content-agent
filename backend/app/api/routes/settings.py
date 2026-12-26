from fastapi import APIRouter, Depends

from app.api.dependencies import get_ai_provider_settings
from app.schemas.workspaces import AIProviderSettingsResponse


router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/ai-provider", response_model=AIProviderSettingsResponse)
def get_ai_settings(
    settings: AIProviderSettingsResponse = Depends(get_ai_provider_settings),
) -> AIProviderSettingsResponse:
    return settings
