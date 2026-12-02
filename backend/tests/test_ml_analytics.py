"""
Comprehensive unit and API integration tests for TaskFlow ML Analytics.

Uses clearly labeled synthetic fixtures and an isolated in-memory test FastAPI app
with mocked DB/auth overrides so shared files (main.py, models, production DB)
are never modified or touched during testing.
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException

from app.dependencies.auth import get_current_user
from app.ml.completion_estimator import (
    estimate_completion_time,
    prepare_completion_dataset,
    train_and_evaluate_completion_model,
)
from app.ml.feature_engineering import extract_task_creation_features, normalize_tasks
from app.ml.insights_engine import analyze_productivity_insights
from app.ml.train_models import generate_synthetic_benchmark_tasks
from app.ml.workload_clustering import CLUSTER_FEATURES, analyze_workload_patterns
from app.models.task import Task
from app.models.user import User

try:
    from app.models.task_history import TaskHistory
except ImportError:
    TaskHistory = None  # type: ignore[assignment,misc]
from app.routes.ml_analytics import (
    get_ml_productivity_insights,
    get_workload_patterns,
    post_completion_estimate,
)
from app.schemas.ml_analytics import (
    CompletionEstimateRequest,
    CompletionEstimateResponse,
    MLInsightsResponse,
    WorkloadPatternsResponse,
)


class _FakeQuery:
    """Minimal SQLAlchemy-like query stub for isolated API router testing."""

    def __init__(self, items):
        self._items = list(items)

    def filter(self, *expressions):
        filtered = self._items
        for expr in expressions:
            # Handle simple BinaryExpression: Column == value
            left = getattr(expr, "left", None)
            right = getattr(expr, "right", None)
            if left is not None and right is not None:
                col_name = getattr(left, "key", None)
                val = getattr(right, "value", None)
                if col_name is not None:
                    filtered = [x for x in filtered if getattr(x, col_name, None) == val]
        return _FakeQuery(filtered)

    def order_by(self, *args):
        return self

    def all(self):
        return list(self._items)


class _FakeSession:
    def __init__(self, tasks, histories):
        self._tasks = tasks
        self._histories = histories

    def query(self, model):
        if model is Task:
            return _FakeQuery(self._tasks)
        if TaskHistory is not None and model is TaskHistory:
            return _FakeQuery(self._histories)
        return _FakeQuery([])


class TestMLAnalyticsCore(unittest.TestCase):
    def test_empty_task_history(self):
        insights = analyze_productivity_insights([], [])
        self.assertEqual(insights["status"], "insufficient_data")
        self.assertEqual(insights["metrics"]["total_tasks"], 0)
        self.assertEqual(insights["anomalies"], [])

        clusters = analyze_workload_patterns([], [])
        self.assertEqual(clusters["status"], "insufficient_data")
        self.assertEqual(clusters["weeks_analyzed"], 0)
        self.assertEqual(clusters["clusters"], [])

    def test_insufficient_data_thresholds(self):
        few_tasks = [
            {
                "id": 1,
                "title": "Task 1",
                "status": "pending",
                "priority": "medium",
                "created_at": datetime(2026, 11, 1, 10, 0),
            },
            {
                "id": 2,
                "title": "Task 2",
                "status": "completed",
                "priority": "low",
                "created_at": datetime(2026, 11, 2, 10, 0),
            },
        ]
        insights = analyze_productivity_insights(few_tasks, [])
        self.assertEqual(insights["status"], "insufficient_data")

        train_res = train_and_evaluate_completion_model(few_tasks)
        self.assertEqual(train_res["status"], "insufficient_data")

    def test_missing_timestamps_not_fabricated_with_updated_at(self):
        # Even if updated_at is present on ORM-like objects, completed_at must remain None
        orm_like_tasks = [
            SimpleNamespace(
                id=i + 1,
                user_id=1,
                title=f"DB Task {i + 1}",
                description="No completed_at column yet",
                status="completed" if i % 2 == 0 else "pending",
                priority="medium",
                due_date=date(2026, 11, 10),
                created_at=datetime(2026, 11, 1 + i, 9, 0),
                updated_at=datetime(2026, 11, 2 + i, 15, 0),
            )
            for i in range(5)
        ]
        normalized = normalize_tasks(orm_like_tasks)
        self.assertTrue(all(t.completed_at is None for t in normalized))

        insights = analyze_productivity_insights(orm_like_tasks, [], reference_date=date(2026, 11, 20))
        self.assertEqual(insights["status"], "ok")
        self.assertFalse(insights["completion_timestamps_available"])

        X, y, valid = prepare_completion_dataset(orm_like_tasks)
        self.assertEqual(len(valid), 0)
        self.assertEqual(X.shape[0], 0)
        self.assertEqual(y.shape[0], 0)

    def test_invalid_task_records_filtered_safely(self):
        bad_tasks = [
            {"id": 1, "title": "", "status": "pending", "created_at": datetime(2026, 11, 1, 9, 0)},
            {"id": 2, "title": "No created_at", "status": "pending", "created_at": None},
            {"id": 3, "title": "Bad status", "status": "unknown", "created_at": datetime(2026, 11, 1, 9, 0)},
            {
                "id": 4,
                "title": "Completed before created",
                "status": "completed",
                "created_at": datetime(2026, 11, 5, 10, 0),
                "completed_at": datetime(2026, 11, 4, 10, 0),
            },
        ]
        normalized = normalize_tasks(bad_tasks)
        self.assertEqual(len(normalized), 1)
        self.assertEqual(normalized[0].id, 4)
        self.assertIsNone(normalized[0].completed_at)

    def test_anomaly_detection_flags_unusual_spike_day(self):
        base = datetime(2026, 10, 1, 9, 0)
        tasks = []
        history = []
        tid = 1
        # 14 normal days: 1 task/day
        for day_offset in range(14):
            dt = base + timedelta(days=day_offset)
            tasks.append(
                {
                    "id": tid,
                    "title": f"Routine {tid}",
                    "status": "completed",
                    "priority": "low",
                    "due_date": (dt + timedelta(days=2)).date(),
                    "created_at": dt,
                    "completed_at": dt + timedelta(hours=3),
                }
            )
            tid += 1

        # Day 10: unusual spike of 9 high-priority tasks + 5 postponements
        spike_day = base + timedelta(days=10)
        for j in range(9):
            tasks.append(
                {
                    "id": tid,
                    "title": f"Spike task {j}",
                    "status": "pending",
                    "priority": "high",
                    "due_date": (spike_day + timedelta(days=1)).date(),
                    "created_at": spike_day + timedelta(minutes=j),
                }
            )
            if j < 5:
                history.append(
                    {
                        "task_id": tid,
                        "old_due_date": (spike_day + timedelta(days=1)).date(),
                        "new_due_date": (spike_day + timedelta(days=5)).date(),
                        "changed_at": spike_day + timedelta(hours=2),
                    }
                )
            tid += 1

        res = analyze_productivity_insights(tasks, history, reference_date=date(2026, 10, 20))
        self.assertEqual(res["status"], "ok")
        self.assertGreaterEqual(len(res["anomalies"]), 1)
        anomaly_dates = [a["date"] for a in res["anomalies"]]
        self.assertIn(spike_day.date().isoformat(), anomaly_dates)

    def test_completion_time_training_evaluation_and_leakage_prevention(self):
        synth_tasks = generate_synthetic_benchmark_tasks(n_tasks=100, seed=7)
        with tempfile.TemporaryDirectory() as tmpdir:
            model_path = Path(tmpdir) / "test_completion.joblib"
            train_res = train_and_evaluate_completion_model(
                synth_tasks, model_path=model_path, trained_on_synthetic=True
            )
            self.assertEqual(train_res["status"], "trained")
            self.assertTrue(model_path.exists())
            self.assertGreater(train_res["mae_improvement_vs_baseline_pct"], 0.0)

            # Inference with persisted artifact
            est = estimate_completion_time(
                task_input={
                    "title": "Prepare quarterly ML report",
                    "description": "Summarize metrics and charts",
                    "priority": "high",
                    "due_date": date(2026, 12, 5),
                    "created_at": datetime(2026, 12, 2, 10, 0),
                },
                user_raw_tasks=synth_tasks[:10],
                model_path=model_path,
            )
            self.assertEqual(est["status"], "ok")
            self.assertGreater(est["estimated_hours"], 0.0)
            self.assertTrue(est["model_info"]["trained_on_synthetic"])

            # Verify require_real_history=True rejects user with 0 completed_at rows
            no_ts_tasks = [
                {
                    "id": 1,
                    "title": "Pending only",
                    "status": "completed",
                    "priority": "medium",
                    "created_at": datetime(2026, 11, 1, 9, 0),
                }
            ]
            strict_est = estimate_completion_time(
                task_input={"title": "Test", "priority": "medium"},
                user_raw_tasks=no_ts_tasks,
                model_path=model_path,
                require_real_history=True,
            )
            self.assertEqual(strict_est["status"], "insufficient_data")

        # Verify leakage prevention: future tasks must NOT affect open_workload_at_creation
        t_early = normalize_tasks([synth_tasks[5]])[0]
        feats_full = extract_task_creation_features(t_early, normalize_tasks(synth_tasks))
        feats_past_only = extract_task_creation_features(t_early, normalize_tasks(synth_tasks[:6]))
        self.assertEqual(feats_full["open_workload_at_creation"], feats_past_only["open_workload_at_creation"])

    def test_missing_model_artifact_handled_cleanly(self):
        missing_path = Path(tempfile.gettempdir()) / "nonexistent_taskflow_ml_model_12345.joblib"
        if missing_path.exists():
            missing_path.unlink()
        res = estimate_completion_time(
            task_input={"title": "Any task", "priority": "low"},
            user_raw_tasks=[],
            model_path=missing_path,
        )
        self.assertEqual(res["status"], "model_unavailable")
        self.assertIsNone(res["estimated_hours"])

    def test_workload_pattern_clustering_and_privacy(self):
        base = datetime(2026, 9, 7, 9, 0)  # Monday
        tasks = []
        history = []
        tid = 1
        # Create 8 distinct weeks: alternating light-productive and heavy-overloaded weeks
        for wk in range(8):
            wk_start = base + timedelta(weeks=wk)
            if wk % 2 == 0:
                # Light, high-completion week
                for j in range(3):
                    dt = wk_start + timedelta(days=j)
                    tasks.append(
                        {
                            "id": tid,
                            "title": f"Private secret title {tid}",
                            "status": "completed",
                            "priority": "medium",
                            "due_date": (dt + timedelta(days=2)).date(),
                            "created_at": dt,
                            "completed_at": dt + timedelta(hours=5),
                        }
                    )
                    tid += 1
            else:
                # Heavy, overloaded week with postponements
                for j in range(7):
                    dt = wk_start + timedelta(days=j % 5)
                    tasks.append(
                        {
                            "id": tid,
                            "title": f"Heavy task {tid}",
                            "status": "pending",
                            "priority": "high",
                            "due_date": (dt + timedelta(days=1)).date(),
                            "created_at": dt,
                        }
                    )
                    history.append(
                        {
                            "task_id": tid,
                            "old_due_date": (dt + timedelta(days=1)).date(),
                            "new_due_date": (dt + timedelta(days=6)).date(),
                            "changed_at": dt + timedelta(hours=4),
                        }
                    )
                    tid += 1

        res = analyze_workload_patterns(
            tasks, history, reference_date=(base + timedelta(weeks=7, days=6)).date()
        )
        self.assertEqual(res["status"], "ok")
        self.assertGreaterEqual(res["optimal_k"], 2)
        self.assertIsNotNone(res["silhouette_score"])
        self.assertEqual(len(res["weekly_profiles"]), 8)
        for cluster in res["clusters"]:
            self.assertNotIn("user_id", cluster["centroid"])
            self.assertEqual(set(cluster["centroid"].keys()), set(CLUSTER_FEATURES))


class TestMLAnalyticsAPIIsolation(unittest.TestCase):
    def setUp(self):
        self.user_a = User(id=1, name="Alice", email="alice@example.com", password_hash="x", role="user", is_active=True)
        self.user_b = User(id=2, name="Bob", email="bob@example.com", password_hash="x", role="user", is_active=True)

        self.tasks = [
            SimpleNamespace(
                id=101,
                user_id=1,
                title="Alice Task 1",
                description="Scope",
                status="completed",
                priority="high",
                due_date=date(2026, 11, 10),
                created_at=datetime(2026, 11, 1, 9, 0),
                updated_at=datetime(2026, 11, 2, 9, 0),
            ),
            SimpleNamespace(
                id=102,
                user_id=1,
                title="Alice Task 2",
                description=None,
                status="pending",
                priority="medium",
                due_date=date(2026, 11, 12),
                created_at=datetime(2026, 11, 3, 9, 0),
                updated_at=datetime(2026, 11, 3, 9, 0),
            ),
            SimpleNamespace(
                id=103,
                user_id=1,
                title="Alice Task 3",
                description=None,
                status="pending",
                priority="low",
                due_date=date(2026, 11, 15),
                created_at=datetime(2026, 11, 5, 9, 0),
                updated_at=datetime(2026, 11, 5, 9, 0),
            ),
            SimpleNamespace(
                id=201,
                user_id=2,
                title="Bob Private Task",
                description="Secret",
                status="pending",
                priority="high",
                due_date=date(2026, 11, 20),
                created_at=datetime(2026, 11, 6, 9, 0),
                updated_at=datetime(2026, 11, 6, 9, 0),
            ),
        ]
        self.histories = []
        self.db = _FakeSession(self.tasks, self.histories)

    def test_requires_authentication(self):
        with self.assertRaises(HTTPException) as ctx:
            get_current_user(token="invalid.jwt.token", db=self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_user_data_isolation_across_endpoints(self):
        insights_resp = get_ml_productivity_insights(db=self.db, current_user=self.user_a)
        # Alice has 3 tasks; Bob's task must NOT be included
        self.assertEqual(insights_resp["metrics"]["total_tasks"], 3)

        # Alice cannot request completion estimate for Bob's task_id=201
        with self.assertRaises(HTTPException) as ctx:
            post_completion_estimate(
                payload=CompletionEstimateRequest(task_id=201),
                db=self.db,
                current_user=self.user_a,
            )
        self.assertEqual(ctx.exception.status_code, 404)

        # Alice can request estimate for her own task_id=102
        own_resp = post_completion_estimate(
            payload=CompletionEstimateRequest(task_id=102),
            db=self.db,
            current_user=self.user_a,
        )
        self.assertIn(own_resp["status"], ("ok", "model_unavailable"))

        # Workload patterns scoped to Alice (only Alice's 3 tasks created, never Bob's)
        patterns_resp = get_workload_patterns(db=self.db, current_user=self.user_a)
        self.assertIn(patterns_resp["status"], ("ok", "insufficient_data", "insufficient_variance"))
        total_created_for_alice = sum(w["tasks_created"] for w in patterns_resp["weekly_profiles"])
        self.assertEqual(total_created_for_alice, 3)

        # Validate all three endpoint outputs strictly against Pydantic response_model schemas
        MLInsightsResponse.model_validate(insights_resp)
        CompletionEstimateResponse.model_validate(own_resp)
        WorkloadPatternsResponse.model_validate(patterns_resp)

    def test_whitespace_title_rejected_422(self):
        with self.assertRaises(HTTPException) as ctx:
            post_completion_estimate(
                payload=CompletionEstimateRequest(title="   "),
                db=self.db,
                current_user=self.user_a,
            )
        self.assertEqual(ctx.exception.status_code, 422)

    def test_corrupted_model_artifact_handled_safely(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = Path(tmpdir) / "corrupted.joblib"
            bad_path.write_text("not-a-valid-joblib-pickle", encoding="utf-8")
            res = estimate_completion_time(
                task_input={"title": "Test task", "priority": "medium"},
                user_raw_tasks=[],
                model_path=bad_path,
            )
            self.assertEqual(res["status"], "model_unavailable")
            CompletionEstimateResponse.model_validate(res)

    def test_identical_weekly_profiles_insufficient_variance(self):
        base = datetime(2026, 9, 7, 9, 0)
        tasks = []
        for wk in range(4):
            dt = base + timedelta(weeks=wk)
            tasks.append(
                {
                    "id": wk + 1,
                    "title": f"Identical weekly task {wk}",
                    "status": "completed",
                    "priority": "medium",
                    "due_date": (dt + timedelta(days=1)).date(),
                    "created_at": dt,
                    "completed_at": dt + timedelta(hours=2),
                }
            )
        res = analyze_workload_patterns(
            tasks, [], reference_date=(base + timedelta(weeks=3, days=6)).date()
        )
        self.assertEqual(res["status"], "insufficient_variance")
        WorkloadPatternsResponse.model_validate(res)


if __name__ == "__main__":
    unittest.main()
