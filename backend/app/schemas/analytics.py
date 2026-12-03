from typing import List, Dict
from pydantic import BaseModel


class SummaryOut(BaseModel):
    total: int
    completed: int
    pending: int
    overdue: int
    completion_percentage: float


class DayCount(BaseModel):
    date: str
    completed: int
    created: int


class CountItem(BaseModel):
    label: str
    completed: int
    created: int


class TrendsOut(BaseModel):
    daily: List[DayCount]
    weekly: List[CountItem]
    monthly: List[CountItem]


class HeatmapItem(BaseModel):
    date: str
    count: int


class WorkloadOut(BaseModel):
    overdue: int
    upcoming_by_date: List[HeatmapItem]
    backlog_aging: Dict[str, int]


class PriorityOut(BaseModel):
    low: int
    medium: int
    high: int


class DeadlinePerformanceOut(BaseModel):
    on_time: int
    late: int
    overdue: int