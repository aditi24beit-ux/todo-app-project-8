from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.user import User
from app.dependencies.auth import get_current_user
from app.schemas import analytics as schemas
from app.services import analytics_service as svc

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/summary", response_model=schemas.SummaryOut)
def summary(start_date: Optional[date] = None, end_date: Optional[date] = None,
            db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return svc.get_summary(db, current_user.id, start_date, end_date)


@router.get("/trends", response_model=schemas.TrendsOut)
def trends(start_date: Optional[date] = None, end_date: Optional[date] = None,
           db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return svc.get_trends(db, current_user.id, start_date, end_date)


@router.get("/heatmap", response_model=list[schemas.HeatmapItem])
def heatmap(start_date: Optional[date] = None, end_date: Optional[date] = None,
            db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return svc.get_heatmap(db, current_user.id, start_date, end_date)


@router.get("/workload", response_model=schemas.WorkloadOut)
def workload(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return svc.get_workload(db, current_user.id)


@router.get("/priority-breakdown", response_model=schemas.PriorityOut)
def priority_breakdown(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return svc.get_priority_breakdown(db, current_user.id)


@router.get("/deadline-performance", response_model=schemas.DeadlinePerformanceOut)
def deadline_performance(start_date: Optional[date] = None, end_date: Optional[date] = None,
                         db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return svc.get_deadline_performance(db, current_user.id, start_date, end_date)
