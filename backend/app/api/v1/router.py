from fastapi import APIRouter, Depends

from app.api.dependencies import require_staff
from app.api.v1 import (
    public_interviews,
    feedback,
    applications,
    auth,
    candidates,
    dashboard,
    jobs,
    interviews,
    resumes,
)

router = APIRouter(prefix="/api/v1")
router.include_router(auth.router)
router.include_router(public_interviews.router)
for module in (feedback, jobs, candidates, applications, dashboard, interviews, resumes):
    router.include_router(module.router, dependencies=[Depends(require_staff)])
