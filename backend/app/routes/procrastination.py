import time
from datetime import date
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.models.task import Task
from app.models.task_history import TaskHistory
from app.services.gemini_service import generate_procrastination_insight
from app.services.groq_service import generate_productivity_insight


router = APIRouter(
    prefix="/ai",
    tags=["AI"],
)


@router.get("/procrastination")
def analyze_procrastination(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    today = date.today()

    tasks = (
        db.query(Task)
        .filter(Task.user_id == current_user.id)
        .all()
    )

    all_history = (
        db.query(TaskHistory)
        .filter(TaskHistory.user_id == current_user.id)
        .order_by(TaskHistory.changed_at.asc())
        .all()
    )

    history_by_task: dict[int, list[TaskHistory]] = {}
    for entry in all_history:
        history_by_task.setdefault(entry.task_id, []).append(entry)

    analyzed_tasks = []
    total_postponements = 0
    repeatedly_postponed_count = 0
    overdue_tasks_count = 0
    total_days_pushed_all = 0
    push_events_count = 0
    last_minute_slippage_tasks: list[str] = []
    high_priority_delayed_tasks: list[str] = []
    repeated_task_titles: list[str] = []
    overdue_task_titles: list[str] = []
    max_days_overdue = 0

    completed_tasks = sum(1 for t in tasks if t.status == "completed")
    pending_tasks = sum(1 for t in tasks if t.status == "pending")
    total_high_priority = sum(1 for t in tasks if t.priority == "high")

    for task in tasks:
        task_histories = history_by_task.get(task.id, [])
        postponement_history = [
            history
            for history in task_histories
            if history.old_due_date is not None
            and history.new_due_date is not None
            and history.new_due_date > history.old_due_date
        ]
        postponement_count = len(postponement_history)
        total_postponements += postponement_count

        is_overdue = (
            task.status == "pending"
            and task.due_date is not None
            and task.due_date < today
        )
        days_overdue = (today - task.due_date).days if is_overdue else 0
        if is_overdue:
            overdue_tasks_count += 1
            overdue_task_titles.append(task.title)
            if days_overdue > max_days_overdue:
                max_days_overdue = days_overdue

        is_repeatedly_postponed = postponement_count >= 2
        if is_repeatedly_postponed:
            repeatedly_postponed_count += 1
            repeated_task_titles.append(task.title)

        task_days_pushed = 0
        history_items = []
        had_last_minute_slip = False

        for h in task_histories:
            days_shifted = None
            if h.old_due_date and h.new_due_date:
                days_shifted = (h.new_due_date - h.old_due_date).days
                if days_shifted > 0:
                    task_days_pushed += days_shifted
                    total_days_pushed_all += days_shifted
                    push_events_count += 1

            if (
                h.old_due_date
                and h.new_due_date
                and h.new_due_date > h.old_due_date
                and h.changed_at
            ):
                changed_date = h.changed_at.date()
                if (h.old_due_date - changed_date).days <= 1:
                    had_last_minute_slip = True

            history_items.append(
                {
                    "old_due_date": h.old_due_date.isoformat() if h.old_due_date else None,
                    "new_due_date": h.new_due_date.isoformat() if h.new_due_date else None,
                    "days_shifted": days_shifted,
                    "changed_at": h.changed_at.isoformat() if h.changed_at else None,
                }
            )

        if had_last_minute_slip:
            last_minute_slippage_tasks.append(task.title)

        is_delayed_or_postponed = postponement_count > 0 or is_overdue
        if is_delayed_or_postponed and task.priority == "high":
            high_priority_delayed_tasks.append(task.title)

        if is_delayed_or_postponed:
            latest = task_histories[-1] if task_histories else None
            analyzed_tasks.append(
                {
                    "task_id": task.id,
                    "title": task.title,
                    "description": task.description,
                    "priority": task.priority,
                    "status": task.status,
                    "due_date": task.due_date.isoformat() if task.due_date else None,
                    "postponement_count": postponement_count,
                    "is_repeatedly_postponed": is_repeatedly_postponed,
                    "is_overdue": is_overdue,
                    "days_overdue": days_overdue,
                    "total_days_pushed": task_days_pushed,
                    "latest_old_due_date": (
                        latest.old_due_date.isoformat()
                        if latest and latest.old_due_date
                        else None
                    ),
                    "latest_new_due_date": (
                        latest.new_due_date.isoformat()
                        if latest and latest.new_due_date
                        else None
                    ),
                    "history": history_items,
                }
            )

    # Sort most severely delayed/postponed tasks first
    analyzed_tasks.sort(
        key=lambda item: (item["postponement_count"], item["days_overdue"], item["total_days_pushed"]),
        reverse=True,
    )

    avg_delay_days = (
        round(total_days_pushed_all / push_events_count, 1)
        if push_events_count > 0
        else 0.0
    )

    # Build deterministic pattern detections from real DB history
    detected_patterns: list[dict] = []

    if repeatedly_postponed_count > 0:
        detected_patterns.append(
            {
                "pattern_key": "repeated_postponement",
                "title": "Repeatedly Postponed Tasks",
                "severity": "high" if repeatedly_postponed_count >= 2 else "medium",
                "description": (
                    f"{repeatedly_postponed_count} task(s) had their due date changed 2 or more times."
                ),
                "affected_count": repeatedly_postponed_count,
                "affected_tasks": repeated_task_titles,
            }
        )

    if overdue_tasks_count > 0:
        detected_patterns.append(
            {
                "pattern_key": "overdue_backlog",
                "title": "Overdue Task Backlog",
                "severity": "high" if max_days_overdue >= 3 or overdue_tasks_count >= 3 else "medium",
                "description": (
                    f"{overdue_tasks_count} pending task(s) are past their due date "
                    f"(up to {max_days_overdue} day(s) overdue)."
                ),
                "affected_count": overdue_tasks_count,
                "affected_tasks": overdue_task_titles,
            }
        )

    if high_priority_delayed_tasks:
        detected_patterns.append(
            {
                "pattern_key": "priority_avoidance",
                "title": "High-Priority Avoidance",
                "severity": "high" if len(high_priority_delayed_tasks) >= 2 else "medium",
                "description": (
                    f"{len(high_priority_delayed_tasks)} of {total_high_priority} high-priority task(s) "
                    f"have been delayed or postponed."
                ),
                "affected_count": len(high_priority_delayed_tasks),
                "affected_tasks": high_priority_delayed_tasks,
            }
        )

    if last_minute_slippage_tasks:
        detected_patterns.append(
            {
                "pattern_key": "last_minute_slippage",
                "title": "Last-Minute Deadline Slippage",
                "severity": "medium",
                "description": (
                    f"{len(last_minute_slippage_tasks)} task(s) were rescheduled within 24 hours of "
                    f"or after their due date."
                ),
                "affected_count": len(last_minute_slippage_tasks),
                "affected_tasks": last_minute_slippage_tasks,
            }
        )

    if avg_delay_days >= 3.0:
        detected_patterns.append(
            {
                "pattern_key": "deadline_creep",
                "title": "Large Deadline Shifts",
                "severity": "medium" if avg_delay_days < 7.0 else "high",
                "description": (
                    f"Postponed tasks are pushed back by an average of {avg_delay_days} days per change."
                ),
                "affected_count": push_events_count,
                "affected_tasks": [t["title"] for t in analyzed_tasks if t["total_days_pushed"] > 0],
            }
        )

    # Calculate score (0-100) and risk level from real data
    if len(tasks) == 0:
        procrastination_score = 0
        risk_level = "low"
        message = "No tasks found yet. Add tasks with due dates to start analyzing patterns."
    elif total_postponements == 0 and overdue_tasks_count == 0:
        procrastination_score = 0
        risk_level = "low"
        message = "No delayed or postponed tasks detected yet. Great follow-through!"
    else:
        raw_score = (
            total_postponements * 12
            + repeatedly_postponed_count * 15
            + overdue_tasks_count * 15
            + len(high_priority_delayed_tasks) * 10
        )
        procrastination_score = min(100, raw_score)

        if procrastination_score >= 60:
            risk_level = "high"
            message = (
                "Strong procrastination patterns detected across delayed or repeatedly postponed tasks."
            )
        elif procrastination_score >= 25:
            risk_level = "medium"
            message = (
                "Some tasks are slipping or being rescheduled. Addressing root causes early will help."
            )
        else:
            risk_level = "low"
            message = (
                "Minor task rescheduling detected, overall deadline control remains healthy."
            )

    gemini_start = time.perf_counter()
    gemini_result = generate_procrastination_insight(
        risk_level=risk_level,
        procrastination_score=procrastination_score,
        total_tasks=len(tasks),
        total_postponements=total_postponements,
        overdue_tasks_count=overdue_tasks_count,
        repeatedly_postponed_count=repeatedly_postponed_count,
        detected_patterns=detected_patterns,
        postponed_tasks=analyzed_tasks,
    )
    gemini_response_time_ms = round((time.perf_counter() - gemini_start) * 1000)

    groq_start = time.perf_counter()
    groq_insight = generate_productivity_insight(
        risk_level=risk_level,
        procrastination_score=procrastination_score,
        total_tasks=len(tasks),
        total_postponements=total_postponements,
        overdue_tasks_count=overdue_tasks_count,
        detected_patterns=detected_patterns,
        postponed_tasks=analyzed_tasks,
    )
    groq_response_time_ms = round((time.perf_counter() - groq_start) * 1000)

    return {
        "user_id": current_user.id,
        "total_tasks": len(tasks),
        "completed_tasks": completed_tasks,
        "pending_tasks": pending_tasks,
        "total_postponements": total_postponements,
        "repeatedly_postponed_count": repeatedly_postponed_count,
        "overdue_tasks_count": overdue_tasks_count,
        "avg_delay_days": avg_delay_days,
        "procrastination_score": procrastination_score,
        "risk_level": risk_level,
        "message": message,
        "detected_patterns": detected_patterns,
        "possible_causes": gemini_result["possible_causes"],
        "recommendations": gemini_result["recommendations"],
        "gemini_insight": gemini_result["summary"],
        "groq_insight": groq_insight,
        "gemini_response_time_ms": gemini_response_time_ms,
        "groq_response_time_ms": groq_response_time_ms,
        "tasks": analyzed_tasks,
    }
