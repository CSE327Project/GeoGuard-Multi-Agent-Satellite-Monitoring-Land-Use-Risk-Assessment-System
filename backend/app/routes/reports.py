from fastapi import APIRouter

from app.models.report import ReportRequest, ReportResponse
from app.services import report

router = APIRouter(prefix="/api", tags=["reports"])


@router.post("/reports", response_model=ReportResponse)
async def create_report(request: ReportRequest):
    return await report.build_report(request)
