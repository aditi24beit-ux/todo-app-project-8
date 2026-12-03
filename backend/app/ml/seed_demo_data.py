"""
Reproducible synthetic demo-data seeder for TaskFlow ML Analytics.

Creates a dedicated demo user (default: ml-demo@taskflow.local) and seeds ~77 days
(11 weeks) of realistic, varied task activity so all ML endpoints can be demonstrated
when real user history is unavailable.

SAFETY GUARANTEES:
- Never seeds an ordinary personal account that already has non-demo tasks.
- Tags every generated task with '[ML-DEMO] ' so cleanup removes ONLY demo records.
- Idempotent by default (skips if demo records already exist unless --reset is passed).
- Does NOT create fake TaskHistory or TaskEvent rows.

Usage (from backend/ directory):
    python -m app.ml.seed_demo_data
    python -m app.ml.seed_demo_data --reset
    python -m app.ml.seed_demo_data --cleanup
"""

from __future__ import annotations

import argparse
import json
import os
import random
from datetime import date, datetime, time, timedelta
from typing import Any, Optional
from urllib.parse import urlparse

from app.database.session import SessionLocal
from app.models.task import Task
from app.models.user import User
from app.utils.security import hash_password


DEMO_TASK_PREFIX = "[ML-DEMO] "
DEFAULT_DEMO_EMAIL = "ml-demo@taskflow.local"
DEFAULT_DEMO_NAME = "ML Demo User"
DEFAULT_DEMO_PASSWORD = "MlDemoUser!2026"
DEFAULT_SEED = 42


def _assert_safe_dev_environment(allow_non_local: bool = False) -> None:
    """Block execution against production/staging environments or non-local DB hosts."""
    env = (
        os.getenv("APP_ENV")
        or os.getenv("ENVIRONMENT")
        or os.getenv("FASTAPI_ENV")
        or "development"
    ).strip().lower()
    if env in ("production", "prod", "staging"):
        raise RuntimeError(
            f"Refusing to run demo seeder in '{env}' environment. Development only."
        )

    db_url = os.getenv("DATABASE_URL") or ""
    if db_url and not db_url.startswith("sqlite"):
        host = (urlparse(db_url).hostname or "").lower()
        if host and host not in ("localhost", "127.0.0.1", "::1") and not allow_non_local:
            raise RuntimeError(
                f"Refusing to run demo seeder against non-local database host '{host}'."
            )


def generate_demo_tasks(
    anchor_date: Optional[date] = None,
    seed: int = DEFAULT_SEED,
) -> list[dict[str, Any]]:
    """
    Deterministically generate 11 weeks (~77 days) of synthetic tasks spanning
    multiple workload regimes (high-output, overloaded, light maintenance,
    anomaly spike day, and recent mixed activity).
    """
    rng = random.Random(seed)
    end_date = anchor_date or date.today()
    start_date = end_date - timedelta(days=76)  # 77-day inclusive span (11 weeks)
    end_dt_limit = datetime.combine(end_date, time(23, 59, 0))

    priorities = ["low", "medium", "high"]
    sample_topics = [
        ("Audit sprint backlog", "Review open items and reprioritize deliverables."),
        ("Prepare weekly status brief", "Summarize completed milestones and blockers."),
        ("Refactor API validation", "Ensure input schemas reject malformed payloads."),
        ("Database index review", "Inspect query plans for task lookup endpoints."),
        ("Write integration tests", "Cover edge cases for task lifecycle transitions."),
        ("Update project documentation", "Keep setup and usage instructions accurate."),
        ("Review teammate pull request", "Check code quality and test coverage."),
        ("Organize study notes", "Consolidate lecture summaries for weekly review."),
    ]

    records: list[dict[str, Any]] = []
    idx = 0

    for week_idx in range(11):
        wk_start = start_date + timedelta(days=week_idx * 7)

        if week_idx in (0, 1, 2):
            # Regime 1: High-output balanced weeks (6-7 tasks, ~85% completed quickly)
            n_tasks = 6 + (week_idx % 2)
            completion_prob = 0.86
            min_hours, max_hours = 3.0, 20.0
            prio_weights = [0.25, 0.50, 0.25]
        elif week_idx in (3, 4, 5):
            # Regime 2: Overloaded / backlog-accumulating weeks (10-11 tasks, low completion)
            n_tasks = 10 + (week_idx % 2)
            completion_prob = 0.36
            min_hours, max_hours = 28.0, 72.0
            prio_weights = [0.15, 0.35, 0.50]
        elif week_idx in (6, 7):
            # Regime 3: Light maintenance weeks (2-3 tasks, 100% completed)
            n_tasks = 2 + (week_idx % 2)
            completion_prob = 1.0
            min_hours, max_hours = 2.0, 9.0
            prio_weights = [0.40, 0.50, 0.10]
        elif week_idx == 8:
            # Regime 4: Anomaly spike week (7 high-priority tasks on a single day + 2 normal)
            n_tasks = 9
            completion_prob = 0.55
            min_hours, max_hours = 10.0, 48.0
            prio_weights = [0.10, 0.20, 0.70]
        else:
            # Regime 5: Recent mixed weeks (completed + current pending/overdue)
            n_tasks = 6
            completion_prob = 0.50
            min_hours, max_hours = 4.0, 30.0
            prio_weights = [0.20, 0.45, 0.35]

        for j in range(n_tasks):
            if week_idx == 8 and j < 7:
                # Cluster 7 tasks on day 2 of week 8 to create a clear daily anomaly
                day_offset = 2
            else:
                day_offset = rng.randint(0, 6)

            created_day = min(end_date, wk_start + timedelta(days=day_offset))
            created_hour = rng.randint(8, 18)
            created_minute = rng.randint(0, 59)
            created_at = datetime.combine(created_day, time(created_hour, created_minute))

            topic_title, topic_desc = sample_topics[(idx + j) % len(sample_topics)]
            priority = (
                "high"
                if (week_idx == 8 and j < 7)
                else rng.choices(priorities, weights=prio_weights)[0]
            )

            deadline_days = rng.randint(1, 7)
            due_date = created_day + timedelta(days=deadline_days)
            if week_idx in (3, 4, 5, 9, 10) and j % 3 == 0:
                # Tighter deadline so some pending tasks become overdue
                due_date = created_day + timedelta(days=1)

            is_completed = rng.random() < completion_prob
            completed_at: Optional[datetime] = None
            status = "pending"

            if is_completed:
                duration_hours = rng.uniform(min_hours, max_hours)
                candidate_completed = created_at + timedelta(hours=duration_hours)
                if candidate_completed <= end_dt_limit:
                    completed_at = candidate_completed
                    status = "completed"

            idx += 1
            records.append(
                {
                    "title": f"{DEMO_TASK_PREFIX}{topic_title} #{idx}",
                    "description": f"{topic_desc} [ml-demo-seed]",
                    "status": status,
                    "priority": priority,
                    "due_date": due_date,
                    "created_at": created_at,
                    "completed_at": completed_at,
                }
            )

    return records


def _get_or_create_demo_user(
    db: Any,
    email: str,
    name: str,
    password: str,
) -> tuple[User, bool]:
    """Fetch dedicated demo user or create it. Refuses personal accounts with non-demo tasks."""
    user = db.query(User).filter(User.email == email).first()
    if user is not None:
        non_demo_count = (
            db.query(Task)
            .filter(Task.user_id == user.id, ~Task.title.startswith(DEMO_TASK_PREFIX))
            .count()
        )
        if non_demo_count > 0:
            raise RuntimeError(
                f"Refusing to modify account '{email}': it contains {non_demo_count} non-demo task(s). "
                "Use a dedicated demo email such as ml-demo@taskflow.local."
            )
        return user, False

    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        role="user",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, True


def cleanup_demo_tasks(
    email: str = DEFAULT_DEMO_EMAIL,
    db: Optional[Any] = None,
    allow_non_local: bool = False,
) -> dict[str, Any]:
    """Delete ONLY [ML-DEMO] tasks belonging to the dedicated demo account."""
    if db is None:
        _assert_safe_dev_environment(allow_non_local=allow_non_local)
    own_session = db is None
    session = db or SessionLocal()
    try:
        user = session.query(User).filter(User.email == email).first()
        if user is None:
            return {
                "status": "not_found",
                "email": email,
                "deleted_tasks": 0,
                "message": f"No user found with email '{email}'.",
            }

        deleted = (
            session.query(Task)
            .filter(Task.user_id == user.id, Task.title.startswith(DEMO_TASK_PREFIX))
            .delete(synchronize_session=False)
        )
        session.commit()
        return {
            "status": "cleaned",
            "email": email,
            "user_id": user.id,
            "deleted_tasks": int(deleted),
        }
    finally:
        if own_session:
            session.close()


def seed_demo_data(
    email: str = DEFAULT_DEMO_EMAIL,
    name: str = DEFAULT_DEMO_NAME,
    password: str = DEFAULT_DEMO_PASSWORD,
    seed: int = DEFAULT_SEED,
    reset: bool = False,
    anchor_date: Optional[date] = None,
    db: Optional[Any] = None,
    allow_non_local: bool = False,
) -> dict[str, Any]:
    """
    Idempotently seed reproducible synthetic demo tasks for the dedicated demo user.
    """
    if db is None:
        _assert_safe_dev_environment(allow_non_local=allow_non_local)
    own_session = db is None
    session = db or SessionLocal()
    try:
        user, created_user = _get_or_create_demo_user(session, email, name, password)

        existing_demo_count = (
            session.query(Task)
            .filter(Task.user_id == user.id, Task.title.startswith(DEMO_TASK_PREFIX))
            .count()
        )

        if existing_demo_count > 0 and not reset:
            return {
                "status": "already_seeded",
                "email": email,
                "user_id": user.id,
                "created_user": created_user,
                "existing_demo_tasks": existing_demo_count,
                "inserted_tasks": 0,
                "message": "Demo tasks already exist for this account. Pass --reset to regenerate.",
            }

        deleted_before_seed = 0
        if existing_demo_count > 0 and reset:
            deleted_before_seed = (
                session.query(Task)
                .filter(Task.user_id == user.id, Task.title.startswith(DEMO_TASK_PREFIX))
                .delete(synchronize_session=False)
            )
            session.commit()

        generated = generate_demo_tasks(anchor_date=anchor_date, seed=seed)
        orm_tasks = [
            Task(
                user_id=user.id,
                title=item["title"],
                description=item["description"],
                status=item["status"],
                priority=item["priority"],
                due_date=item["due_date"],
                created_at=item["created_at"],
                completed_at=item["completed_at"],
            )
            for item in generated
        ]
        session.add_all(orm_tasks)
        session.commit()

        completed_count = sum(1 for t in generated if t["status"] == "completed")
        pending_count = len(generated) - completed_count
        min_created = min(t["created_at"].date() for t in generated).isoformat()
        max_created = max(t["created_at"].date() for t in generated).isoformat()

        return {
            "status": "seeded",
            "email": email,
            "user_id": user.id,
            "created_user": created_user,
            "deleted_previous_demo_tasks": int(deleted_before_seed),
            "inserted_tasks": len(orm_tasks),
            "completed_tasks": completed_count,
            "pending_tasks": pending_count,
            "date_range": {"start": min_created, "end": max_created},
            "seed": seed,
            "note": "Synthetic demo data only; does not represent real user behaviour.",
        }
    finally:
        if own_session:
            session.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed or clean up ML demo tasks.")
    parser.add_argument("--email", default=DEFAULT_DEMO_EMAIL, help="Dedicated demo user email.")
    parser.add_argument("--name", default=DEFAULT_DEMO_NAME, help="Demo user display name.")
    parser.add_argument("--password", default=DEFAULT_DEMO_PASSWORD, help="Demo user password.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Deterministic random seed.")
    parser.add_argument("--reset", action="store_true", help="Replace existing demo tasks for this user.")
    parser.add_argument("--cleanup", action="store_true", help="Remove ONLY [ML-DEMO] tasks for this user.")
    args = parser.parse_args()

    if args.cleanup:
        result = cleanup_demo_tasks(email=args.email)
    else:
        result = seed_demo_data(
            email=args.email,
            name=args.name,
            password=args.password,
            seed=args.seed,
            reset=args.reset,
        )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
