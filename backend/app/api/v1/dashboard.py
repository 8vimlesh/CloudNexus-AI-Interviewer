from fastapi import APIRouter

from app.api.dependencies import Hiring
from app.schemas.hiring import DashboardStats

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
async def stats(service: Hiring):
    """Current application counts. Pending reviews are applications under review."""
    return await service.stats()
