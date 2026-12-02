"""
Feature 2: Completion Time Estimation.

Offline training + evaluation pipeline (RandomForestRegressor & GradientBoostingRegressor
vs median baseline using chronological train/test split and MAE) and isolated inference
loading a persisted .joblib artifact.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from app.ml.feature_engineering import (
    TaskRecord,
    extract_task_creation_features,
    normalize_tasks,
)


ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
DEFAULT_MODEL_PATH = ARTIFACTS_DIR / "completion_estimator.joblib"

FEATURE_ORDER = [
    "priority_encoded",
    "has_due_date",
    "deadline_distance_days",
    "title_length_chars",
    "title_word_count",
    "has_description",
    "description_length_chars",
    "created_dayofweek",
    "created_hour",
    "open_workload_at_creation",
]

MIN_TRAINING_SAMPLES = 20


def prepare_completion_dataset(
    raw_tasks: list[Any],
) -> tuple[np.ndarray, np.ndarray, list[TaskRecord]]:
    """
    Build leakage-free feature matrix X and target vector y (completion_hours)
    sorted chronologically by created_at.
    """
    tasks = normalize_tasks(raw_tasks)
    completed_with_ts = [
        t
        for t in tasks
        if t.status == "completed"
        and t.completed_at is not None
        and t.completed_at >= t.created_at
    ]
    completed_with_ts.sort(key=lambda t: t.created_at)

    if not completed_with_ts:
        return np.empty((0, len(FEATURE_ORDER))), np.empty((0,)), []

    rows: list[list[float]] = []
    targets: list[float] = []
    for task in completed_with_ts:
        feats = extract_task_creation_features(task, tasks)
        rows.append([feats[name] for name in FEATURE_ORDER])
        hours = (task.completed_at - task.created_at).total_seconds() / 3600.0  # type: ignore[operator]
        targets.append(round(max(0.05, hours), 4))

    return np.array(rows, dtype=float), np.array(targets, dtype=float), completed_with_ts


def train_and_evaluate_completion_model(
    raw_tasks: list[Any],
    model_path: Path = DEFAULT_MODEL_PATH,
    trained_on_synthetic: bool = False,
) -> dict[str, Any]:
    """
    Train RandomForest & GradientBoosting regressors vs Median baseline
    using a strict chronological 80/20 split and MAE evaluation.
    """
    X, y, valid_tasks = prepare_completion_dataset(raw_tasks)
    n_samples = len(valid_tasks)

    if n_samples < MIN_TRAINING_SAMPLES:
        return {
            "status": "insufficient_data",
            "message": (
                f"At least {MIN_TRAINING_SAMPLES} completed tasks with reliable "
                f"created_at and completed_at timestamps are required (found {n_samples})."
            ),
            "samples_found": n_samples,
        }

    split_idx = max(1, min(n_samples - 1, int(n_samples * 0.8)))
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]

    baseline = DummyRegressor(strategy="median")
    rf = RandomForestRegressor(n_estimators=120, max_depth=8, random_state=42)
    gbr = GradientBoostingRegressor(
        n_estimators=120, max_depth=4, learning_rate=0.08, random_state=42
    )

    candidates = {
        "median_baseline": baseline,
        "random_forest": rf,
        "gradient_boosting": gbr,
    }

    metrics: dict[str, dict[str, float]] = {}
    best_name = ""
    best_model = None
    best_mae = float("inf")

    for name, model in candidates.items():
        model.fit(X_train, y_train)
        preds = np.clip(model.predict(X_test), 0.05, None)
        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(root_mean_squared_error(y_test, preds))
        metrics[name] = {
            "mae_hours": round(mae, 3),
            "rmse_hours": round(rmse, 3),
        }
        if name != "median_baseline" and mae < best_mae:
            best_mae = mae
            best_name = name
            best_model = model

    # Refit the selected best model on the full dataset before persisting artifact
    assert best_model is not None
    best_model.fit(X, y)

    baseline_mae = metrics["median_baseline"]["mae_hours"]
    improvement_pct = (
        round(((baseline_mae - best_mae) / baseline_mae) * 100.0, 2)
        if baseline_mae > 0
        else 0.0
    )

    artifact = {
        "model": best_model,
        "model_name": best_name,
        "feature_order": FEATURE_ORDER,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "trained_on_synthetic": trained_on_synthetic,
        "n_samples": n_samples,
        "train_size": len(X_train),
        "test_size": len(X_test),
        "evaluation": metrics,
        "best_mae_hours": round(best_mae, 3),
        "baseline_mae_hours": baseline_mae,
        "mae_improvement_vs_baseline_pct": improvement_pct,
    }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, model_path)

    return {
        "status": "trained",
        "model_path": str(model_path),
        "selected_model": best_name,
        "trained_on_synthetic": trained_on_synthetic,
        "n_samples": n_samples,
        "train_size": len(X_train),
        "test_size": len(X_test),
        "evaluation": metrics,
        "mae_improvement_vs_baseline_pct": improvement_pct,
    }


def load_completion_artifact(model_path: Path = DEFAULT_MODEL_PATH) -> Optional[dict[str, Any]]:
    """Load persisted completion-time model artifact safely if available."""
    if not model_path.exists():
        return None
    try:
        artifact = joblib.load(model_path)
        if not isinstance(artifact, dict) or "model" not in artifact:
            return None
        return artifact
    except Exception:
        return None


def estimate_completion_time(
    task_input: dict[str, Any],
    user_raw_tasks: list[Any],
    model_path: Path = DEFAULT_MODEL_PATH,
    require_real_history: bool = False,
) -> dict[str, Any]:
    """
    Predict completion time (in hours) for a task using the persisted ML artifact.
    Never trains during inference.
    """
    artifact = load_completion_artifact(model_path)
    if artifact is None:
        return {
            "status": "model_unavailable",
            "message": (
                "Completion time estimation model artifact is not available. "
                "Run the offline training script first."
            ),
            "estimated_hours": None,
            "estimated_days": None,
            "model_info": None,
            "warnings": ["No trained .joblib model artifact found on disk."],
        }

    user_tasks = normalize_tasks(user_raw_tasks)
    reliable_user_completed = sum(
        1 for t in user_tasks if t.status == "completed" and t.completed_at is not None
    )

    if require_real_history and reliable_user_completed < 5:
        return {
            "status": "insufficient_data",
            "message": (
                "Reliable user completion timestamps (tasks.completed_at) are unavailable "
                "for personalized completion-time estimation."
            ),
            "estimated_hours": None,
            "estimated_days": None,
            "model_info": {
                "model_name": artifact["model_name"],
                "trained_on_synthetic": bool(artifact.get("trained_on_synthetic", False)),
                "reliable_user_completed_tasks": reliable_user_completed,
            },
            "warnings": [
                "Database tasks currently lack a completed_at timestamp column."
            ],
        }

    created_at = task_input.get("created_at") or datetime.now(timezone.utc).replace(tzinfo=None)
    candidate_list = normalize_tasks(
        [
            {
                "id": -1,
                "title": task_input.get("title", ""),
                "description": task_input.get("description"),
                "status": "pending",
                "priority": task_input.get("priority", "medium"),
                "due_date": task_input.get("due_date"),
                "created_at": created_at,
                "completed_at": None,
            }
        ]
    )
    if not candidate_list:
        return {
            "status": "invalid_input",
            "message": "Invalid task input: non-empty title is required.",
            "estimated_hours": None,
            "estimated_days": None,
            "model_info": None,
            "warnings": [],
        }

    candidate = candidate_list[0]
    features = extract_task_creation_features(candidate, user_tasks)
    feature_order = artifact.get("feature_order", FEATURE_ORDER)
    X_pred = np.array([[features[name] for name in feature_order]], dtype=float)

    model = artifact["model"]
    pred_hours = float(max(0.25, model.predict(X_pred)[0]))
    pred_days = round(pred_hours / 24.0, 2)

    warnings: list[str] = []
    if artifact.get("trained_on_synthetic", False):
        warnings.append(
            "Model artifact was trained on synthetic benchmark fixtures because "
            "tasks.completed_at is not yet present in the production database."
        )
    if reliable_user_completed == 0:
        warnings.append(
            "No completed_at timestamps found in your task history; open_workload_at_creation "
            "was computed from currently pending tasks."
        )

    return {
        "status": "ok",
        "message": "Completion time estimated using persisted ML regression model.",
        "estimated_hours": round(pred_hours, 2),
        "estimated_days": pred_days,
        "features_used": features,
        "model_info": {
            "model_name": artifact["model_name"],
            "trained_on_synthetic": bool(artifact.get("trained_on_synthetic", False)),
            "test_mae_hours": artifact.get("best_mae_hours"),
            "baseline_mae_hours": artifact.get("baseline_mae_hours"),
            "mae_improvement_vs_baseline_pct": artifact.get("mae_improvement_vs_baseline_pct"),
            "reliable_user_completed_tasks": reliable_user_completed,
        },
        "warnings": warnings,
    }
