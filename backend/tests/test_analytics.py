"""Tests for the /analytics endpoints, using real records in the database.

Run from the backend folder (venv active):
    python -m pytest tests/test_analytics.py -v

Every test creates its own throw-away users and tasks and deletes them at the
end, so your real tasks are never touched or counted.
"""
import uuid
from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database.connection import SessionLocal
from app.database.session import get_db
from app.dependencies.auth import get_current_user
from app.models.task import Task
from app.models.user import User
from app.routes import analytics

TODAY = date.today()


def day(offset):
    return TODAY + timedelta(days=offset)


def at(offset, hour=12):
    return datetime.combine(day(offset), datetime.min.time()).replace(hour=hour)


# ---------------------------------------------------------------- fixtures
@pytest.fixture()
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture()
def make_user(db):
    created = []

    def _make():
        user = User(
            name="Analytics Test",
            email=f"analytics-{uuid.uuid4().hex[:10]}@test.com",
            password_hash="not-a-real-hash",
            role="user",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        created.append(user.id)
        return user.id

    yield _make

    db.rollback()
    for uid in created:
        db.query(Task).filter(Task.user_id == uid).delete(synchronize_session=False)
        db.query(User).filter(User.id == uid).delete(synchronize_session=False)
    db.commit()


@pytest.fixture()
def add_task(db):
    def _add(user_id, status="pending", priority="medium", due=None,
             created=None, completed=None, title="Test task"):
        task = Task(
            title=title,
            status=status,
            priority=priority,
            due_date=due,
            user_id=user_id,
            created_at=created or datetime.now(),
            completed_at=completed,
        )
        db.add(task)
        db.commit()
        return task

    return _add


def client_for(user_id):
    """Small app with only the analytics router, logged in as user_id."""
    app = FastAPI()
    app.include_router(analytics.router)

    def _get_db():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_current_user] = lambda: User(
        id=user_id, name="t", email="t@test.com", role="user", is_active=True
    )
    return TestClient(app)


# ----------------------------------------------------------------- summary
def test_summary_counts_and_overdue(make_user, add_task):
    uid = make_user()
    add_task(uid, status="completed", due=day(-3), completed=at(-4))  # done, not overdue
    add_task(uid, status="completed", due=day(2), completed=at(0))
    add_task(uid, status="pending", due=day(-2))                      # overdue
    add_task(uid, status="pending", due=day(3))                       # not overdue yet

    res = client_for(uid).get("/analytics/summary")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 4
    assert body["completed"] == 2
    assert body["pending"] == 2
    assert body["overdue"] == 1
    assert body["completion_percentage"] == 50.0


def test_summary_date_filter_uses_completed_at_for_completed_tasks(make_user, add_task):
    uid = make_user()
    # Created 10 days ago, but completed today -> should count in today's summary
    add_task(uid, status="completed", created=at(-10), completed=at(0))
    # Created today, completed 5 days ago -> should NOT count in today's completed
    add_task(uid, status="completed", created=at(0), completed=at(-5))
    # Legacy completed task (completed_at=None) -> excluded from date-filtered completed
    add_task(uid, status="completed", created=at(0), completed=None)
    # Pending task created today -> counted in pending
    add_task(uid, status="pending", created=at(0), due=day(2))

    res = client_for(uid).get(
        "/analytics/summary",
        params={"start_date": day(0).isoformat(), "end_date": day(0).isoformat()},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["completed"] == 1
    assert body["pending"] == 1
    assert body["total"] == 2
    assert body["completion_percentage"] == 50.0


def test_pending_task_without_due_date_is_not_overdue(make_user, add_task):
    uid = make_user()
    add_task(uid, status="pending", due=None)

    body = client_for(uid).get("/analytics/summary").json()
    assert body["total"] == 1
    assert body["pending"] == 1
    assert body["overdue"] == 0


def test_new_user_with_no_tasks_gets_zeros(make_user):
    uid = make_user()
    client = client_for(uid)

    summary = client.get("/analytics/summary")
    assert summary.status_code == 200
    assert summary.json()["total"] == 0
    assert summary.json()["overdue"] == 0

    assert client.get("/analytics/priority-breakdown").json() == {"low": 0, "medium": 0, "high": 0}

    workload = client.get("/analytics/workload").json()
    assert workload["overdue"] == 0
    assert workload["upcoming_by_date"] == []

    for path in ("/analytics/trends", "/analytics/heatmap", "/analytics/deadline-performance"):
        assert client.get(path).status_code == 200


def test_user_never_sees_other_users_tasks(make_user, add_task):
    a = make_user()
    b = make_user()
    add_task(a)
    add_task(a)
    for _ in range(3):
        add_task(b, priority="high")

    assert client_for(a).get("/analytics/summary").json()["total"] == 2
    assert client_for(b).get("/analytics/summary").json()["total"] == 3
    assert client_for(a).get("/analytics/priority-breakdown").json()["high"] == 0


# ---------------------------------------------------------------- priority
def test_priority_breakdown_counts(make_user, add_task):
    uid = make_user()
    add_task(uid, priority="low")
    add_task(uid, priority="low")
    add_task(uid, priority="medium")
    add_task(uid, priority="high", status="completed", completed=at(0))
    add_task(uid, priority="high")
    add_task(uid, priority="high")

    body = client_for(uid).get("/analytics/priority-breakdown").json()
    assert body == {"low": 2, "medium": 1, "high": 3}


# ---------------------------------------------------------------- workload
def test_workload_overdue_and_upcoming(make_user, add_task):
    uid = make_user()
    add_task(uid, status="pending", due=day(-4), created=at(-6))      # overdue
    add_task(uid, status="completed", due=day(-4), completed=at(-5))  # done: not overdue
    add_task(uid, status="pending", due=day(2))
    add_task(uid, status="pending", due=day(2))
    add_task(uid, status="pending", created=at(-20))                  # 15+ days bucket

    body = client_for(uid).get("/analytics/workload").json()
    assert body["overdue"] == 1
    upcoming = {item["date"]: item["count"] for item in body["upcoming_by_date"]}
    assert upcoming.get(day(2).isoformat()) == 2
    assert set(body["backlog_aging"].keys()) == {"0-2 days", "3-7 days", "8-14 days", "15+ days"}
    assert body["backlog_aging"]["15+ days"] == 1


# ------------------------------------------------------ deadline performance
def test_deadline_performance_on_time_late_overdue(make_user, add_task):
    uid = make_user()
    add_task(uid, status="completed", due=day(-5), completed=at(-6))  # on time
    add_task(uid, status="completed", due=day(-5), completed=at(-1))  # late
    add_task(uid, status="completed", due=day(-5), completed=None)    # legacy: excluded
    add_task(uid, status="pending", due=day(-2))                      # overdue

    res = client_for(uid).get("/analytics/deadline-performance")
    assert res.status_code == 200
    body = res.json()
    assert body["on_time"] == 1
    assert body["late"] == 1
    assert body["overdue"] == 1


# --------------------------------------------------------- trends / heatmap
def test_trends_daily_created_for_today(make_user, add_task):
    uid = make_user()
    add_task(uid, created=at(0, 9))
    add_task(uid, created=at(0, 15))
    add_task(uid, status="completed", created=at(-3), completed=None)  # legacy: excluded from completed

    res = client_for(uid).get(
        "/analytics/trends",
        params={"start_date": day(0).isoformat(), "end_date": day(0).isoformat()},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["daily"]) == 1
    assert body["daily"][0]["date"] == day(0).isoformat()
    assert body["daily"][0]["created"] == 2
    assert body["daily"][0]["completed"] == 0
    assert "weekly" in body and "monthly" in body


def test_heatmap_shape_and_legacy_exclusion(make_user, add_task):
    uid = make_user()
    add_task(uid, status="completed", completed=at(0), created=at(-1))
    add_task(uid, status="completed", completed=None, created=at(0))  # legacy: excluded

    res = client_for(uid).get(
        "/analytics/heatmap",
        params={"start_date": day(-1).isoformat(), "end_date": day(0).isoformat()},
    )
    assert res.status_code == 200
    items = res.json()
    assert isinstance(items, list)
    assert len(items) == 2
    assert all(set(item.keys()) == {"date", "count"} for item in items)
    by_date = {item["date"]: item["count"] for item in items}
    assert by_date[day(0).isoformat()] == 1


# --------------------------------------------------------------- bad ranges
@pytest.mark.parametrize(
    "path",
    [
        "/analytics/summary",
        "/analytics/trends",
        "/analytics/heatmap",
        "/analytics/deadline-performance",
    ],
)
def test_start_after_end_returns_400(make_user, path):
    uid = make_user()
    res = client_for(uid).get(
        path, params={"start_date": day(5).isoformat(), "end_date": day(1).isoformat()}
    )
    assert res.status_code == 400


def test_start_after_end_error_message(make_user):
    uid = make_user()
    res = client_for(uid).get(
        "/analytics/summary",
        params={"start_date": day(5).isoformat(), "end_date": day(1).isoformat()},
    )
    assert "start_date must be on or before end_date" in res.json()["detail"]


@pytest.mark.parametrize(
    "params",
    [
        {"start_date": day(-400).isoformat(), "end_date": day(0).isoformat()},
        {"start_date": day(-400).isoformat()},
        {"end_date": day(400).isoformat()},
    ],
)
def test_range_longer_than_366_days_is_rejected(make_user, params):
    uid = make_user()
    res = client_for(uid).get("/analytics/trends", params=params)
    assert res.status_code == 400