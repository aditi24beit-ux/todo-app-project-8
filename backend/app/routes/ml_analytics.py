"""
ML Analytics API router (/analytics/ml/*).

Isolated router exposing Adaptive Productivity Insights, Completion Time Estimation,
and Workload Pattern Clustering. Uses existing database session and JWT user dependencies.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.dependencies.auth import get_current_user
from app.ml.completion_estimator import estimate_completion_time
from app.ml.insights_engine import analyze_productivity_insights
from app.ml.workload_clustering import analyze_workload_patterns
from app.models.task import Task
from app.models.user import User

try:
    from app.models.task_history import TaskHistory
except ImportError:
    TaskHistory = None  # type: ignore[assignment,misc]
from app.schemas.ml_analytics import (
    CompletionEstimateRequest,
    CompletionEstimateResponse,
    MLInsightsResponse,
    WorkloadPatternsResponse,
)


router = APIRouter(prefix="/analytics/ml", tags=["ML Analytics"])


@router.get("/insights", response_model=MLInsightsResponse)
def get_ml_productivity_insights(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tasks = db.query(Task).filter(Task.user_id == current_user.id).all()
    history = (
        db.query(TaskHistory)
        .filter(TaskHistory.user_id == current_user.id)
        .order_by(TaskHistory.changed_at.asc())
        .all()
        if TaskHistory is not None
        else []
    )
    return analyze_productivity_insights(tasks, history)


@router.post("/completion-estimate", response_model=CompletionEstimateResponse)
def post_completion_estimate(
    payload: CompletionEstimateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    user_tasks = db.query(Task).filter(Task.user_id == current_user.id).all()

    if payload.task_id is not None:
        target = next((t for t in user_tasks if t.id == payload.task_id), None)
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found",
            )
        task_input = {
            "user_id": current_user.id,
            "title": target.title,
            "description": target.description,
            "priority": target.priority,
            "due_date": target.due_date,
            "created_at": target.created_at,
        }
    else:
        if not payload.title or not payload.title.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Either task_id or a non-empty title must be provided.",
            )
        task_input = {
            "user_id": current_user.id,
            "title": payload.title,
            "description": payload.description,
            "priority": payload.priority,
            "due_date": payload.due_date,
            "created_at": payload.created_at,
        }

    return estimate_completion_time(
        task_input=task_input,
        user_raw_tasks=user_tasks,
        require_real_history=payload.require_real_history,
    )


@router.get("/workload-patterns", response_model=WorkloadPatternsResponse)
def get_workload_patterns(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tasks = db.query(Task).filter(Task.user_id == current_user.id).all()
    history = (
        db.query(TaskHistory)
        .filter(TaskHistory.user_id == current_user.id)
        .order_by(TaskHistory.changed_at.asc())
        .all()
        if TaskHistory is not None
        else []
    )
    return analyze_workload_patterns(tasks, history)
