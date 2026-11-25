from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import User
from app.schemas.analytics import (
    ApplicationAnalytics,
    InterviewAnalytics,
    MatchingAnalytics,
    OverviewStats,
    TrendsBundle,
)
from app.schemas.common import ApiResponse
from app.services.analytics_service import AnalyticsService


router = APIRouter()


@router.get("/overview", response_model=ApiResponse[OverviewStats])
def overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AnalyticsService(db).overview(current_user))


@router.get("/applications", response_model=ApiResponse[ApplicationAnalytics])
def application_analytics(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AnalyticsService(db).applications(current_user, date_from, date_to))


@router.get("/matching", response_model=ApiResponse[MatchingAnalytics])
def matching_analytics(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AnalyticsService(db).matching(current_user, date_from, date_to))


@router.get("/interviews", response_model=ApiResponse[InterviewAnalytics])
def interview_analytics(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AnalyticsService(db).interviews(current_user, date_from, date_to))


@router.get("/trends", response_model=ApiResponse[TrendsBundle])
def trends(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=AnalyticsService(db).trends(current_user, date_from, date_to))
