"""
Feature 1: Adaptive Productivity Insights.

Combines statistical task-history analysis with Isolation Forest anomaly detection
on daily activity vectors. Generates strictly metric-grounded insights without
fabricating unsupported claims or substituting updated_at for completed_at.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from app.ml.feature_engineering import (
    HistoryRecord,
    TaskRecord,
    is_postponement,
    normalize_history,
    normalize_tasks,
)


MIN_TASKS_FOR_INSIGHTS = 3
MIN_DAYS_FOR_ANOMALY_DETECTION = 7


def _compute_daily_activity(
    tasks: list[TaskRecord],
    postponements: list[HistoryRecord],
    ref_date: date,
    has_completion_ts: bool,
) -> list[dict[str, Any]]:
    """Build daily activity vectors across the user's observed timeline."""
    all_dates = [t.created_at.date() for t in tasks]
    if has_completion_ts:
        all_dates.extend(t.completed_at.date() for t in tasks if t.completed_at is not None)
    all_dates.extend(h.changed_at.date() for h in postponements)

    start_date = min(all_dates)
    end_date = max(max(all_dates), ref_date)

    # Cap lookback to 180 days so long-dormant accounts don't dilute with hundreds of empty days
    if (end_date - start_date).days > 180:
        start_date = end_date - timedelta(days=180)

    created_by_day: dict[date, list[TaskRecord]] = {}
    for t in tasks:
        created_by_day.setdefault(t.created_at.date(), []).append(t)

    completed_by_day: dict[date, int] = {}
    if has_completion_ts:
        for t in tasks:
            if t.completed_at is not None:
                d = t.completed_at.date()
                completed_by_day[d] = completed_by_day.get(d, 0) + 1

    postponements_by_day: dict[date, int] = {}
    for h in postponements:
        d = h.changed_at.date()
        postponements_by_day[d] = postponements_by_day.get(d, 0) + 1

    due_overdue_by_day: dict[date, int] = {}
    for t in tasks:
        if t.status == "pending" and t.due_date is not None and t.due_date < ref_date:
            due_overdue_by_day[t.due_date] = due_overdue_by_day.get(t.due_date, 0) + 1

    daily_rows: list[dict[str, Any]] = []
    cur = start_date
    while cur <= end_date:
        day_tasks = created_by_day.get(cur, [])
        created_count = len(day_tasks)
        high_prio_count = sum(1 for t in day_tasks if t.priority == "high")
        completed_count = completed_by_day.get(cur, 0) if has_completion_ts else 0
        postpone_count = postponements_by_day.get(cur, 0)
        overdue_due = due_overdue_by_day.get(cur, 0)

        daily_rows.append(
            {
                "date": cur.isoformat(),
                "tasks_created": created_count,
                "tasks_completed": completed_count,
                "postponements": postpone_count,
                "high_priority_created": high_prio_count,
                "overdue_due_on_day": overdue_due,
            }
        )
        cur += timedelta(days=1)

    return daily_rows


def _detect_anomalies(
    daily_rows: list[dict[str, Any]],
    has_completion_ts: bool,
) -> tuple[list[dict[str, Any]], str]:
    """Run Isolation Forest on daily activity vectors if enough days exist."""
    if len(daily_rows) < MIN_DAYS_FOR_ANOMALY_DETECTION:
        return [], f"Need at least {MIN_DAYS_FOR_ANOMALY_DETECTION} days of timeline span for anomaly detection."

    feature_keys = ["tasks_created", "postponements", "high_priority_created", "overdue_due_on_day"]
    if has_completion_ts:
        feature_keys.append("tasks_completed")

    matrix = np.array([[row[k] for k in feature_keys] for row in daily_rows], dtype=float)

    # Check if all rows are identical (zero variance across every feature)
    if np.all(np.std(matrix, axis=0) == 0):
        return [], "Activity has zero variance across the observed period; no anomalies detected."

    scaler = StandardScaler()
    scaled = scaler.fit_transform(matrix)

    model = IsolationForest(
        n_estimators=100,
        contamination=0.15,
        random_state=42,
    )
    preds = model.fit_predict(scaled)
    scores = model.decision_function(scaled)

    means = np.mean(matrix, axis=0)
    anomalies: list[dict[str, Any]] = []

    for idx, pred in enumerate(preds):
        if pred != -1:
            continue
        row = daily_rows[idx]
        # Identify which features drove the anomaly relative to the user's daily mean
        reasons: list[str] = []
        for f_idx, key in enumerate(feature_keys):
            val = matrix[idx, f_idx]
            avg = means[f_idx]
            if val > 0 and val >= max(2.0, avg * 1.75):
                readable = key.replace("_", " ")
                reasons.append(f"{readable}={int(val)} (daily avg {avg:.1f})")

        if not reasons:
            if np.all(matrix[idx] == 0):
                reasons.append("Zero recorded task activity on this day compared to active baseline")
            else:
                reasons.append("Unusual combination of daily task creation, deadlines, or postponements")

        anomalies.append(
            {
                "date": row["date"],
                "anomaly_score": round(float(scores[idx]), 4),
                "tasks_created": row["tasks_created"],
                "tasks_completed": row["tasks_completed"] if has_completion_ts else None,
                "postponements": row["postponements"],
                "reason": "; ".join(reasons),
            }
        )

    # Sort most anomalous first (lowest decision_function score)
    anomalies.sort(key=lambda x: x["anomaly_score"])
    return anomalies[:5], "IsolationForest executed on daily activity vectors."


def analyze_productivity_insights(
    raw_tasks: list[Any],
    raw_history: list[Any],
    reference_date: Optional[date] = None,
) -> dict[str, Any]:
    """
    Compute Adaptive Productivity Insights for a single user's tasks & history.
    """
    ref_date = reference_date or date.today()
    tasks = normalize_tasks(raw_tasks)
    history = normalize_history(raw_history)
    postponements = [h for h in history if is_postponement(h)]

    total_tasks = len(tasks)
    if total_tasks < MIN_TASKS_FOR_INSIGHTS:
        return {
            "status": "insufficient_data",
            "message": (
                f"At least {MIN_TASKS_FOR_INSIGHTS} valid tasks are required to generate "
                f"adaptive productivity insights (currently {total_tasks})."
            ),
            "completion_timestamps_available": any(t.completed_at is not None for t in tasks),
            "metrics": {
                "total_tasks": total_tasks,
                "completed_tasks": sum(1 for t in tasks if t.status == "completed"),
                "pending_tasks": sum(1 for t in tasks if t.status == "pending"),
                "overdue_tasks": 0,
                "completion_rate": 0.0,
                "total_postponements": len(postponements),
                "postponement_rate": 0.0,
                "avg_backlog_age_days": 0.0,
                "backlog_growth_7d": 0,
                "consistency_score": 0.0,
            },
            "anomalies": [],
            "anomaly_detection_note": "Skipped due to insufficient task history.",
            "insights": [],
        }

    has_completion_ts = any(t.completed_at is not None for t in tasks)
    completed_tasks = sum(1 for t in tasks if t.status == "completed")
    pending_list = [t for t in tasks if t.status == "pending"]
    pending_tasks = len(pending_list)

    overdue_list = [
        t for t in pending_list if t.due_date is not None and t.due_date < ref_date
    ]
    overdue_tasks = len(overdue_list)

    completion_rate = round((completed_tasks / total_tasks) * 100.0, 2)

    postponed_task_ids = {h.task_id for h in postponements}
    postponement_rate = round((len(postponed_task_ids) / total_tasks) * 100.0, 2)

    if pending_list:
        ages = [max(0, (ref_date - t.created_at.date()).days) for t in pending_list]
        avg_backlog_age_days = round(sum(ages) / len(ages), 2)
    else:
        avg_backlog_age_days = 0.0

    week_ago = ref_date - timedelta(days=7)
    created_last_7d = sum(1 for t in tasks if t.created_at.date() >= week_ago)
    if has_completion_ts:
        completed_last_7d = sum(
            1 for t in tasks if t.completed_at is not None and t.completed_at.date() >= week_ago
        )
        backlog_growth_7d = created_last_7d - completed_last_7d
    else:
        # Honest measure without completed_at: pending tasks added in the last 7 days
        backlog_growth_7d = sum(
            1 for t in pending_list if t.created_at.date() >= week_ago
        )

    daily_rows = _compute_daily_activity(tasks, postponements, ref_date, has_completion_ts)
    daily_totals = [
        r["tasks_created"] + r["tasks_completed"] + r["postponements"]
        for r in daily_rows
    ]
    active_days = sum(1 for v in daily_totals if v > 0)
    span_days = max(len(daily_rows), 1)
    if active_days >= 2 and np.mean(daily_totals) > 0:
        cv = float(np.std(daily_totals) / np.mean(daily_totals))
        activity_ratio = active_days / span_days
        consistency_score = round(max(0.0, min(100.0, (1.0 / (1.0 + cv)) * 100.0 * (0.5 + 0.5 * activity_ratio))), 2)
    else:
        consistency_score = round((active_days / span_days) * 50.0, 2)

    anomalies, anomaly_note = _detect_anomalies(daily_rows, has_completion_ts)

    # Generate strictly metric-grounded insights
    insights: list[dict[str, str]] = []

    if completion_rate >= 75.0:
        insights.append({
            "category": "completion",
            "severity": "positive",
            "message": f"Strong execution: {completed_tasks} of {total_tasks} tasks ({completion_rate}%) are completed.",
        })
    elif completion_rate < 40.0:
        insights.append({
            "category": "completion",
            "severity": "warning",
            "message": f"Low completion rate: only {completed_tasks} of {total_tasks} tasks ({completion_rate}%) are completed.",
        })
    else:
        insights.append({
            "category": "completion",
            "severity": "info",
            "message": f"Moderate progress: {completion_rate}% of tasks ({completed_tasks}/{total_tasks}) are completed.",
        })

    if overdue_tasks > 0:
        high_overdue = sum(1 for t in overdue_list if t.priority == "high")
        detail = f" ({high_overdue} high-priority)" if high_overdue > 0 else ""
        insights.append({
            "category": "overdue",
            "severity": "warning",
            "message": f"{overdue_tasks} pending task(s) are past their due date{detail}.",
        })

    if len(postponements) > 0:
        insights.append({
            "category": "postponement",
            "severity": "warning" if postponement_rate >= 25.0 else "info",
            "message": (
                f"{len(postponements)} due-date postponement(s) recorded across "
                f"{len(postponed_task_ids)} task(s) ({postponement_rate}% of tasks)."
            ),
        })

    if pending_tasks > 0 and avg_backlog_age_days >= 14.0:
        insights.append({
            "category": "backlog",
            "severity": "warning",
            "message": f"Pending backlog averages {avg_backlog_age_days} days old across {pending_tasks} open task(s).",
        })

    if backlog_growth_7d > 0:
        label = "net backlog growth" if has_completion_ts else "new pending tasks added"
        insights.append({
            "category": "workload_trend",
            "severity": "info",
            "message": f"Last 7 days show +{backlog_growth_7d} {label}.",
        })

    if anomalies:
        top = anomalies[0]
        insights.append({
            "category": "anomaly",
            "severity": "info",
            "message": f"Unusual activity detected on {top['date']}: {top['reason']}.",
        })

    return {
        "status": "ok",
        "message": "Adaptive productivity insights generated from historical task activity.",
        "completion_timestamps_available": has_completion_ts,
        "metrics": {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "pending_tasks": pending_tasks,
            "overdue_tasks": overdue_tasks,
            "completion_rate": completion_rate,
            "total_postponements": len(postponements),
            "postponement_rate": postponement_rate,
            "avg_backlog_age_days": avg_backlog_age_days,
            "backlog_growth_7d": backlog_growth_7d,
            "consistency_score": consistency_score,
        },
        "anomalies": anomalies,
        "anomaly_detection_note": anomaly_note,
        "insights": insights,
    }
