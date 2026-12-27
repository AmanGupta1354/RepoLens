"""Tells which providers and scanners can be used. Reports reasons, never keys."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from repolens.review.workspace import installed_tools
from repolens.settings import Settings, get_settings

router = APIRouter()


class ProviderHealth(BaseModel):
    name: str
    enabled: bool
    usable: bool
    reason: str | None


class Health(BaseModel):
    status: str
    providers: list[ProviderHealth]
    scanners: list[str]  # the installed ones


@router.get("/api/health")
def health(settings: Settings = Depends(get_settings)) -> Health:
    reasons = {name: settings.why_unusable(name) for name in settings.config.providers}
    return Health(
        status="ok",
        providers=[
            ProviderHealth(name=n, enabled=settings.config.providers[n].enabled, usable=r is None, reason=r)
            for n, r in reasons.items()
        ],
        scanners=installed_tools(),
    )
