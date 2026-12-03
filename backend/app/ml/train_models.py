"""
Offline training and evaluation script for TaskFlow Completion Time Estimation.

Usage (from backend/ directory):
    python -m app.ml.train_models --synthetic
    python -m app.ml.train_models --from-db

Never invoked automatically during API requests.
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from app.ml.completion_estimator import (
    REAL_MODEL_PATH,
    SYNTHETIC_MODEL_PATH,
    train_and_evaluate_completion_model,
)


def generate_synthetic_benchmark_tasks(n_tasks: int = 160, seed: int = 42) -> list[dict[str, Any]]:
    """
    Generate a deterministic synthetic benchmark dataset for offline model testing
    and development while tasks.completed_at is absent from the production schema.
    """
    rng = random.Random(seed)
    base_time = datetime(2026, 7, 1, 9, 0, 0)
    priorities = ["low", "medium", "high"]
    tasks: list[dict[str, Any]] = []

    for i in range(n_tasks):
        created_at = base_time + timedelta(hours=i * 11 + rng.randint(0, 6))
        priority = rng.choices(priorities, weights=[0.25, 0.45, 0.30])[0]
        has_due = rng.random() > 0.15
        deadline_days = rng.randint(1, 14) if has_due else None
        due_date = (created_at + timedelta(days=deadline_days)).date() if deadline_days else None

        desc_len = rng.choice([0, 40, 120, 220])
        description = ("Detailed task scope " * (desc_len // 20))[:desc_len] or None
        title = f"Benchmark task #{i + 1} " + ("review" if i % 2 == 0 else "implementation")

        # Realistic underlying relationship + noise
        base_hours = {"high": 6.0, "medium": 16.0, "low": 30.0}[priority]
        deadline_effect = (deadline_days * 1.4) if deadline_days is not None else 18.0
        scope_effect = (desc_len / 40.0) * 2.5
        open_recent = sum(
            1 for prev in tasks[-10:] if prev["completed_at"] > created_at
        )
        workload_effect = open_recent * 1.8
        noise = rng.gauss(0.0, 2.2)

        duration_hours = max(1.0, base_hours + 0.4 * deadline_effect + scope_effect + workload_effect + noise)
        completed_at = created_at + timedelta(hours=duration_hours)

        tasks.append(
            {
                "id": i + 1,
                "title": title,
                "description": description,
                "status": "completed",
                "priority": priority,
                "due_date": due_date,
                "created_at": created_at,
                "completed_at": completed_at,
            }
        )

    return tasks


def load_tasks_from_db() -> list[Any]:
    """
    Load all historical tasks from the configured database so pending tasks
    also contribute to per-user open_workload_at_creation context.
    """
    from app.database.session import SessionLocal
    from app.models.task import Task

    if not hasattr(Task, "completed_at"):
        raise RuntimeError(
            "Task model does not yet define a 'completed_at' column. "
            "Coordinate with Member 1 to add tasks.completed_at, or run with --synthetic for benchmark training."
        )

    db = SessionLocal()
    try:
        return db.query(Task).all()
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Train TaskFlow Completion Time Estimator")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--synthetic",
        action="store_true",
        help="Train and evaluate on synthetic benchmark fixtures (clearly tagged as synthetic).",
    )
    group.add_argument(
        "--from-db",
        action="store_true",
        help="Train and evaluate on real PostgreSQL tasks (requires Task.completed_at).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional output path for serialized .joblib artifact.",
    )
    args = parser.parse_args()

    if args.synthetic:
        raw_tasks = generate_synthetic_benchmark_tasks()
        out_path = args.output or SYNTHETIC_MODEL_PATH
        result = train_and_evaluate_completion_model(
            raw_tasks, model_path=out_path, trained_on_synthetic=True
        )
    else:
        raw_tasks = load_tasks_from_db()
        out_path = args.output or REAL_MODEL_PATH
        result = train_and_evaluate_completion_model(
            raw_tasks, model_path=out_path, trained_on_synthetic=False
        )

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
