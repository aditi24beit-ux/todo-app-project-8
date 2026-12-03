from collections import Counter
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.task import Task

MAX_RANGE_DAYS = 366


def _s(v):
    # Normalise text or enum values to a lowercase string
    return str(getattr(v, "value", v) or "").lower()


def _d(v):
    if v is None:
        return None
    return v.date() if isinstance(v, datetime) else v


def _is_done(t):
    return _s(t.status) == "completed"


def _done_date(t):
    # Use completed_at only; legacy tasks with completed_at=None return None
    return _d(getattr(t, "completed_at", None))


def _created(t):
    return _d(getattr(t, "created_at", None))


def _tasks(db: Session, user_id: int):
    return db.query(Task).filter(Task.user_id == user_id).all()


def _in_range(d, start, end):
    if d is None:
        return False
    if start and d < start:
        return False
    if end and d > end:
        return False
    return True


def _check_range(start, end):
    if start and end and start > end:
        raise HTTPException(
            status_code=400,
            detail="start_date must be on or before end_date",
        )
    if start or end:
        effective_start = start or date.today()
        effective_end = end or date.today()
        if abs((effective_end - effective_start).days) > MAX_RANGE_DAYS:
            raise HTTPException(
                status_code=400,
                detail=f"Date range cannot exceed {MAX_RANGE_DAYS} days",
            )


def _range(start, end, default_days):
    _check_range(start, end)
    end = end or date.today()
    start = start or (end - timedelta(days=default_days - 1))
    _check_range(start, end)
    return start, end


def get_summary(db, user_id, start=None, end=None):
    _check_range(start, end)
    tasks = _tasks(db, user_id)
    today = date.today()

    if start or end:
        completed = [
            t for t in tasks
            if _is_done(t) and _in_range(_done_date(t), start, end)
        ]
        pending = [
            t for t in tasks
            if not _is_done(t) and _in_range(_created(t), start, end)
        ]
    else:
        completed = [t for t in tasks if _is_done(t)]
        pending = [t for t in tasks if not _is_done(t)]

    overdue = [t for t in pending if _d(t.due_date) and _d(t.due_date) < today]
    total = len(completed) + len(pending)
    pct = round(len(completed) / total * 100, 1) if total else 0.0
    return {
        "total": total,
        "completed": len(completed),
        "pending": len(pending),
        "overdue": len(overdue),
        "completion_percentage": pct,
    }


def get_trends(db, user_id, start=None, end=None):
    start, end = _range(start, end, 30)
    tasks = _tasks(db, user_id)
    done = Counter(
        _done_date(t) for t in tasks
        if _is_done(t) and _done_date(t) is not None
    )
    made = Counter(_created(t) for t in tasks if _created(t) is not None)

    daily, weekly, monthly = [], {}, {}
    day = start
    while day <= end:
        c, m = done.get(day, 0), made.get(day, 0)
        daily.append({"date": day.isoformat(), "completed": c, "created": m})
        iso = day.isocalendar()
        wk = f"{iso[0]}-W{iso[1]:02d}"
        mo = day.strftime("%Y-%m")
        for key, store in ((wk, weekly), (mo, monthly)):
            s = store.setdefault(key, {"completed": 0, "created": 0})
            s["completed"] += c
            s["created"] += m
        day += timedelta(days=1)

    to_list = lambda d: [{"label": k, **v} for k, v in d.items()]
    return {"daily": daily, "weekly": to_list(weekly), "monthly": to_list(monthly)}


def get_heatmap(db, user_id, start=None, end=None):
    start, end = _range(start, end, 90)
    done = Counter(
        _done_date(t) for t in _tasks(db, user_id)
        if _is_done(t) and _done_date(t) is not None
    )
    out, day = [], start
    while day <= end:
        out.append({"date": day.isoformat(), "count": done.get(day, 0)})
        day += timedelta(days=1)
    return out


def get_workload(db, user_id):
    today = date.today()
    pending = [t for t in _tasks(db, user_id) if not _is_done(t)]
    overdue = sum(1 for t in pending if _d(t.due_date) and _d(t.due_date) < today)

    upcoming = Counter(
        _d(t.due_date) for t in pending
        if _d(t.due_date) and _d(t.due_date) >= today
    )
    upcoming_list = [{"date": d.isoformat(), "count": c} for d, c in sorted(upcoming.items())]

    aging = {"0-2 days": 0, "3-7 days": 0, "8-14 days": 0, "15+ days": 0}
    for t in pending:
        if not _created(t):
            continue
        age = (today - _created(t)).days
        key = (
            "0-2 days" if age <= 2
            else "3-7 days" if age <= 7
            else "8-14 days" if age <= 14
            else "15+ days"
        )
        aging[key] += 1
    return {"overdue": overdue, "upcoming_by_date": upcoming_list, "backlog_aging": aging}


def get_priority_breakdown(db, user_id):
    c = Counter(_s(t.priority) for t in _tasks(db, user_id))
    return {"low": c.get("low", 0), "medium": c.get("medium", 0), "high": c.get("high", 0)}


def get_deadline_performance(db: Session, user_id, start_date=None, end_date=None):
    _check_range(start_date, end_date)
    today = date.today()
    on_time = late = overdue = 0

    for t in _tasks(db, user_id):
        due = _d(t.due_date)
        if due is None:
            continue  # tasks without a due date are not counted
        if start_date and due < start_date:
            continue
        if end_date and due > end_date:
            continue
        if _is_done(t):
            done = _done_date(t)
            if done is None:
                continue  # exclude legacy completed tasks without completed_at
            if done <= due:
                on_time += 1
            else:
                late += 1
        elif due < today:
            overdue += 1

    return {"on_time": on_time, "late": late, "overdue": overdue}