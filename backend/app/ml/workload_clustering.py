"""
Feature 3: Workload Pattern Clustering.

Aggregates task and postponement history into weekly profiles, scales numeric
workload features, selects optimal cluster count k via Silhouette Score, fits KMeans,
and derives human-readable cluster interpretations strictly from centroid values.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Any, Optional

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from app.ml.feature_engineering import (
    WeeklyProfile,
    build_weekly_profiles,
    normalize_history,
    normalize_tasks,
)


CLUSTER_FEATURES = [
    "tasks_created",
    "tasks_completed",
    "pending_tasks",
    "overdue_tasks",
    "completion_rate",
    "avg_backlog_age_days",
    "postponement_frequency",
]

MIN_WEEKS_FOR_CLUSTERING = 4


def _interpret_centroid(
    centroid: dict[str, float],
    overall_means: dict[str, float],
) -> tuple[str, str]:
    """
    Derive an objective label and description from a cluster's actual centroid
    compared against the user's overall weekly averages.
    """
    traits: list[str] = []

    high_volume = centroid["tasks_created"] >= max(1.0, overall_means["tasks_created"] * 1.15)
    low_volume = centroid["tasks_created"] <= max(0.5, overall_means["tasks_created"] * 0.75)
    high_completion = centroid["completion_rate"] >= 0.7
    low_completion = centroid["completion_rate"] < 0.45
    high_overdue = centroid["overdue_tasks"] >= max(1.0, overall_means["overdue_tasks"] * 1.2)
    high_postpone = centroid["postponement_frequency"] >= max(1.0, overall_means["postponement_frequency"] * 1.25)

    if high_volume and high_completion and not high_overdue:
        label = "High-Output Balanced Weeks"
    elif high_overdue or (high_postpone and low_completion):
        label = "Overloaded / Slippage Weeks"
    elif low_completion and centroid["pending_tasks"] > overall_means["pending_tasks"]:
        label = "Backlog-Accumulating Weeks"
    elif low_volume and high_completion:
        label = "Light Maintenance Weeks"
    elif high_completion:
        label = "Steady Execution Weeks"
    else:
        label = "Moderate Mixed-Workload Weeks"

    traits.append(f"avg {centroid['tasks_created']:.1f} created/wk")
    traits.append(f"{centroid['completion_rate'] * 100:.0f}% completion rate")
    if centroid["overdue_tasks"] > 0:
        traits.append(f"avg {centroid['overdue_tasks']:.1f} overdue")
    if centroid["postponement_frequency"] > 0:
        traits.append(f"avg {centroid['postponement_frequency']:.1f} postponements")
    if centroid["avg_backlog_age_days"] > 0:
        traits.append(f"{centroid['avg_backlog_age_days']:.1f}d backlog age")

    description = f"Characterized by {', '.join(traits)}."
    return label, description


def analyze_workload_patterns(
    raw_tasks: list[Any],
    raw_history: list[Any],
    reference_date: Optional[date] = None,
) -> dict[str, Any]:
    """
    Cluster a user's weekly workload profiles using StandardScaler + KMeans.
    """
    tasks = normalize_tasks(raw_tasks)
    history = normalize_history(raw_history)
    profiles, has_completion_ts = build_weekly_profiles(
        tasks, history, reference_date=reference_date
    )

    serialized_profiles = [
        {
            **asdict(p),
            "week_start": p.week_start.isoformat(),
            "week_end": p.week_end.isoformat(),
            "cluster_id": None,
            "cluster_label": None,
        }
        for p in profiles
    ]

    if len(profiles) < MIN_WEEKS_FOR_CLUSTERING:
        return {
            "status": "insufficient_data",
            "message": (
                f"At least {MIN_WEEKS_FOR_CLUSTERING} active weeks are required for "
                f"workload pattern clustering (currently {len(profiles)} week(s))."
            ),
            "completion_timestamps_available": has_completion_ts,
            "weeks_analyzed": len(profiles),
            "optimal_k": None,
            "silhouette_score": None,
            "clusters": [],
            "weekly_profiles": serialized_profiles,
        }

    X = np.array(
        [[getattr(p, feat) for feat in CLUSTER_FEATURES] for p in profiles],
        dtype=float,
    )

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    unique_rows = len(np.unique(np.round(X_scaled, 6), axis=0))
    if unique_rows < 2:
        return {
            "status": "insufficient_variance",
            "message": "All observed weeks have identical workload metrics; clustering is not meaningful.",
            "completion_timestamps_available": has_completion_ts,
            "weeks_analyzed": len(profiles),
            "optimal_k": 1,
            "silhouette_score": None,
            "clusters": [],
            "weekly_profiles": serialized_profiles,
        }

    max_k = min(5, unique_rows - 1, len(profiles) - 1)
    if max_k < 2:
        max_k = 2

    best_k = 2
    best_score = -1.0
    best_model: Optional[KMeans] = None

    for k in range(2, max_k + 1):
        km = KMeans(n_clusters=k, n_init=10, random_state=42)
        labels = km.fit_predict(X_scaled)
        if len(set(labels)) < 2:
            continue
        score = float(silhouette_score(X_scaled, labels))
        if score > best_score:
            best_score = score
            best_k = k
            best_model = km

    if best_model is None:
        best_model = KMeans(n_clusters=2, n_init=10, random_state=42).fit(X_scaled)
        labels = best_model.labels_
        best_score = float(silhouette_score(X_scaled, labels)) if len(set(labels)) > 1 else 0.0
    else:
        labels = best_model.labels_

    # Inverse-transform centroids to original units for transparent interpretation
    centroids_orig = scaler.inverse_transform(best_model.cluster_centers_)
    overall_means = {
        feat: float(np.mean(X[:, idx])) for idx, feat in enumerate(CLUSTER_FEATURES)
    }

    clusters_summary: list[dict[str, Any]] = []
    label_by_cluster: dict[int, str] = {}

    for c_idx in range(best_k):
        member_indices = [i for i, lbl in enumerate(labels) if int(lbl) == c_idx]
        if not member_indices:
            continue
        centroid_dict = {
            feat: round(float(max(0.0, centroids_orig[c_idx, f_idx])), 3)
            for f_idx, feat in enumerate(CLUSTER_FEATURES)
        }
        c_label, c_desc = _interpret_centroid(centroid_dict, overall_means)
        label_by_cluster[c_idx] = c_label

        clusters_summary.append(
            {
                "cluster_id": c_idx,
                "label": c_label,
                "description": c_desc,
                "week_count": len(member_indices),
                "weeks": [profiles[i].week_label for i in member_indices],
                "centroid": centroid_dict,
            }
        )

    for idx, prof_dict in enumerate(serialized_profiles):
        cid = int(labels[idx])
        prof_dict["cluster_id"] = cid
        prof_dict["cluster_label"] = label_by_cluster.get(cid, f"Cluster {cid}")

    return {
        "status": "ok",
        "message": f"Grouped {len(profiles)} weekly workload profiles into {len(clusters_summary)} pattern(s).",
        "completion_timestamps_available": has_completion_ts,
        "weeks_analyzed": len(profiles),
        "optimal_k": len(clusters_summary),
        "silhouette_score": round(best_score, 4),
        "clusters": clusters_summary,
        "weekly_profiles": serialized_profiles,
    }
