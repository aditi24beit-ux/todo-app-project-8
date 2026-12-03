"""Pydantic schemas for ML Analytics endpoints (/analytics/ml/*)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


# --- Feature 1: Adaptive Productivity Insights ---


class ProductivityMetrics(BaseModel):
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
    overdue_tasks: int
    completion_rate: float
    total_postponements: int
    postponement_rate: float
    avg_backlog_age_days: float
    backlog_growth_7d: int
    consistency_score: float


class ProductivityAnomaly(BaseModel):
    date: str
    anomaly_score: float
    tasks_created: int
    tasks_completed: Optional[int] = None
    postponements: int
    reason: str


class ProductivityInsightItem(BaseModel):
    category: str
    severity: str
    message: str


class MLInsightsResponse(BaseModel):
    status: Literal["ok", "insufficient_data"]
    message: str
    completion_timestamps_available: bool
    metrics: ProductivityMetrics
    anomalies: list[ProductivityAnomaly]
    anomaly_detection_note: str
    insights: list[ProductivityInsightItem]


# --- Feature 2: Completion Time Estimation ---


class CompletionEstimateRequest(BaseModel):
    task_id: Optional[int] = Field(
        default=None,
        description="Optional existing task ID owned by the authenticated user.",
    )
    title: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    priority: Literal["low", "medium", "high"] = "medium"
    due_date: Optional[date] = None
    created_at: Optional[datetime] = None
    require_real_history: bool = Field(
        default=False,
        description="If true, return insufficient_data unless user has >=5 tasks with completed_at.",
    )


class CompletionModelInfo(BaseModel):
    model_name: str
    trained_on_synthetic: bool
    evaluation_scope: Literal["synthetic_benchmark", "real_database"] = "synthetic_benchmark"
    task_data_source: Literal["real_user", "synthetic_demo", "mixed", "none"] = "none"
    test_mae_hours: Optional[float] = None
    baseline_mae_hours: Optional[float] = None
    mae_improvement_vs_baseline_pct: Optional[float] = None
    reliable_user_completed_tasks: int
    demo_completed_task_count: int = 0


class CompletionEstimateResponse(BaseModel):
    status: Literal["ok", "insufficient_data", "model_unavailable", "invalid_input"]
    message: str
    estimated_hours: Optional[float] = None
    estimated_days: Optional[float] = None
    features_used: Optional[dict[str, float]] = None
    model_info: Optional[CompletionModelInfo] = None
    warnings: list[str] = Field(default_factory=list)


# --- Feature 3: Workload Pattern Clustering ---


class WeeklyWorkloadProfileOut(BaseModel):
    week_label: str
    week_start: str
    week_end: str
    tasks_created: int
    tasks_completed: int
    pending_tasks: int
    overdue_tasks: int
    completion_rate: float
    avg_backlog_age_days: float
    postponement_frequency: int
    cluster_id: Optional[int] = None
    cluster_label: Optional[str] = None


class WorkloadClusterSummary(BaseModel):
    cluster_id: int
    label: str
    description: str
    week_count: int
    weeks: list[str]
    centroid: dict[str, float]


class WorkloadPatternsResponse(BaseModel):
    status: Literal["ok", "insufficient_data", "insufficient_variance"]
    message: str
    completion_timestamps_available: bool
    weeks_analyzed: int
    optimal_k: Optional[int] = None
    silhouette_score: Optional[float] = None
    clusters: list[WorkloadClusterSummary]
    weekly_profiles: list[WeeklyWorkloadProfileOut]
