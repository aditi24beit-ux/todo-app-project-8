"""
Leakage-free feature engineering for TaskFlow ML analytics.

Works uniformly with SQLAlchemy Task/TaskHistory ORM objects and plain dict/dataclass
test fixtures without modifying database models or fabricating missing timestamps.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional


PRIORITY_MAP = {"low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True)
class TaskRecord:
    """Normalized immutable representation of a task for ML processing."""

    id: int
    title: str
    description: Optional[str]
    status: str
    priority: str
    due_date: Optional[date]
    created_at: datetime
    completed_at: Optional[datetime] = None
    user_id: Optional[int] = None


@dataclass(frozen=True)
class HistoryRecord:
    """Normalized immutable representation of a due-date change event."""

    task_id: int
    old_due_date: Optional[date]
    new_due_date: Optional[date]
    changed_at: datetime


@dataclass
class WeeklyProfile:
    """Aggregated weekly workload metrics (contains no user IDs or private text)."""

    week_label: str
    week_start: date
    week_end: date
    tasks_created: int
    tasks_completed: int
    pending_tasks: int
    overdue_tasks: int
    completion_rate: float
    avg_backlog_age_days: float
    postponement_frequency: int


def _to_date(val: Any) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        return date.fromisoformat(val[:10])
    return None


def _to_datetime(val: Any) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=None) if val.tzinfo else val
    if isinstance(val, date):
        return datetime(val.year, val.month, val.day)
    if isinstance(val, str):
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    return None


def normalize_tasks(raw_tasks: Iterable[Any]) -> list[TaskRecord]:
    """Convert ORM Task objects or dicts into validated TaskRecord instances."""
    records: list[TaskRecord] = []
    for item in raw_tasks:
        if isinstance(item, TaskRecord):
            records.append(item)
            continue

        getter = item.get if isinstance(item, dict) else lambda k, d=None: getattr(item, k, d)
        created_at = _to_datetime(getter("created_at"))
        if created_at is None:
            # Skip invalid records lacking creation timestamp
            continue

        title = str(getter("title") or "").strip()
        if not title:
            continue

        status = str(getter("status") or "pending").lower()
        if status not in ("pending", "completed"):
            continue

        priority = str(getter("priority") or "medium").lower()
        if priority not in PRIORITY_MAP:
            priority = "medium"

        # Strictly read completed_at if present; NEVER substitute updated_at.
        completed_at = _to_datetime(getter("completed_at"))
        if completed_at is not None and completed_at < created_at:
            # Invalid timestamp ordering; ignore unreliable completion timestamp
            completed_at = None

        raw_user_id = getter("user_id")
        user_id = int(raw_user_id) if raw_user_id is not None else None

        records.append(
            TaskRecord(
                id=int(getter("id") or 0),
                title=title,
                description=getter("description"),
                status=status,
                priority=priority,
                due_date=_to_date(getter("due_date")),
                created_at=created_at,
                completed_at=completed_at,
                user_id=user_id,
            )
        )
    return records


def normalize_history(raw_history: Iterable[Any]) -> list[HistoryRecord]:
    """Convert ORM TaskHistory objects or dicts into HistoryRecord instances."""
    records: list[HistoryRecord] = []
    for item in raw_history:
        if isinstance(item, HistoryRecord):
            records.append(item)
            continue

        getter = item.get if isinstance(item, dict) else lambda k, d=None: getattr(item, k, d)
        changed_at = _to_datetime(getter("changed_at"))
        if changed_at is None:
            continue

        records.append(
            HistoryRecord(
                task_id=int(getter("task_id") or 0),
                old_due_date=_to_date(getter("old_due_date")),
                new_due_date=_to_date(getter("new_due_date")),
                changed_at=changed_at,
            )
        )
    return records


def is_postponement(entry: HistoryRecord) -> bool:
    """Return True if a history entry represents pushing a due date forward."""
    return (
        entry.old_due_date is not None
        and entry.new_due_date is not None
        and entry.new_due_date > entry.old_due_date
    )


def extract_task_creation_features(
    task: TaskRecord,
    all_tasks: list[TaskRecord],
) -> dict[str, float]:
    """
    Extract strictly leakage-free features known at task creation time.

    Does NOT use completed_at, updated_at, postponement counts, or future outcomes.
    """
    priority_encoded = float(PRIORITY_MAP.get(task.priority, 1))
    has_due_date = 1.0 if task.due_date is not None else 0.0
    deadline_distance_days = (
        float((task.due_date - task.created_at.date()).days)
        if task.due_date is not None
        else -1.0
    )

    title_clean = task.title.strip()
    desc_clean = (task.description or "").strip()

    # Open workload at the exact moment this task was created (isolated per user)
    open_workload = 0
    for other in all_tasks:
        if task.user_id is not None and other.user_id is not None and other.user_id != task.user_id:
            continue
        if other.id == task.id and other.created_at == task.created_at:
            continue
        if other.created_at < task.created_at:
            if other.completed_at is not None:
                if other.completed_at > task.created_at:
                    open_workload += 1
            elif other.status == "pending":
                open_workload += 1

    return {
        "priority_encoded": priority_encoded,
        "has_due_date": has_due_date,
        "deadline_distance_days": deadline_distance_days,
        "title_length_chars": float(len(title_clean)),
        "title_word_count": float(len(title_clean.split())),
        "has_description": 1.0 if desc_clean else 0.0,
        "description_length_chars": float(len(desc_clean)),
        "created_dayofweek": float(task.created_at.weekday()),
        "created_hour": float(task.created_at.hour),
        "open_workload_at_creation": float(open_workload),
    }


def build_weekly_profiles(
    tasks: list[TaskRecord],
    history: list[HistoryRecord],
    reference_date: Optional[date] = None,
) -> tuple[list[WeeklyProfile], bool]:
    """
    Aggregate task and postponement history into chronological weekly profiles.

    Returns (profiles, completion_timestamps_available).
    """
    if not tasks:
        return [], False

    ref_date = reference_date or date.today()
    has_completion_ts = any(t.completed_at is not None for t in tasks)

    min_date = min(t.created_at.date() for t in tasks)
    max_date = max([ref_date] + [t.created_at.date() for t in tasks])

    # Align to Monday of the first week
    start_monday = min_date - timedelta(days=min_date.weekday())
    end_monday = max_date - timedelta(days=max_date.weekday())

    postponements = [h for h in history if is_postponement(h)]

    profiles: list[WeeklyProfile] = []
    cur_monday = start_monday
    while cur_monday <= end_monday:
        cur_sunday = cur_monday + timedelta(days=6)
        iso_year, iso_week, _ = cur_monday.isocalendar()
        week_label = f"{iso_year}-W{iso_week:02d}"

        created_in_week = [
            t for t in tasks if cur_monday <= t.created_at.date() <= cur_sunday
        ]
        tasks_created = len(created_in_week)

        if has_completion_ts:
            completed_in_week = [
                t
                for t in tasks
                if t.completed_at is not None
                and cur_monday <= t.completed_at.date() <= cur_sunday
            ]
            tasks_completed = len(completed_in_week)
        else:
            # Without completed_at, attribute cohort completions honestly without fabricating dates
            tasks_completed = sum(1 for t in created_in_week if t.status == "completed")

        # Tasks existing on or before cur_sunday that were not yet completed by cur_sunday
        pending_at_week_end: list[TaskRecord] = []
        for t in tasks:
            if t.created_at.date() > cur_sunday:
                continue
            if has_completion_ts:
                if t.completed_at is None or t.completed_at.date() > cur_sunday:
                    if t.status == "pending" or (
                        t.completed_at is not None and t.completed_at.date() > cur_sunday
                    ):
                        pending_at_week_end.append(t)
            else:
                if t.status == "pending":
                    pending_at_week_end.append(t)

        pending_count = len(pending_at_week_end)
        overdue_count = sum(
            1
            for t in pending_at_week_end
            if t.due_date is not None and t.due_date < cur_sunday
        )

        if pending_count > 0:
            ages = [max(0, (cur_sunday - t.created_at.date()).days) for t in pending_at_week_end]
            avg_backlog_age = round(sum(ages) / len(ages), 2)
        else:
            avg_backlog_age = 0.0

        postponement_freq = sum(
            1 for h in postponements if cur_monday <= h.changed_at.date() <= cur_sunday
        )

        denom = max(tasks_created, 1) if not has_completion_ts else max(tasks_created + pending_count, 1)
        completion_rate = round(min(1.0, tasks_completed / denom), 4) if (tasks_created > 0 or tasks_completed > 0) else 0.0

        # Include weeks with any activity or active backlog
        if tasks_created > 0 or tasks_completed > 0 or pending_count > 0 or postponement_freq > 0:
            profiles.append(
                WeeklyProfile(
                    week_label=week_label,
                    week_start=cur_monday,
                    week_end=cur_sunday,
                    tasks_created=tasks_created,
                    tasks_completed=tasks_completed,
                    pending_tasks=pending_count,
                    overdue_tasks=overdue_count,
                    completion_rate=completion_rate,
                    avg_backlog_age_days=avg_backlog_age,
                    postponement_frequency=postponement_freq,
                )
            )

        cur_monday += timedelta(days=7)

    return profiles, has_completion_ts
