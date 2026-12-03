# TaskFlow ML Analytics — Development & Demo Setup

> **Note:** All synthetic datasets, demo records, and synthetic model artifacts are strictly for **academic demonstration and testing**. They do **not** represent real user behaviour or validated real-world model accuracy.

---

## 1. Prerequisites

From `backend/`, ensure your virtual environment is active and dependencies are installed:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

Make sure `backend/.env` contains `DATABASE_URL`, `SECRET_KEY`, `GEMINI_API_KEY`, and `GROQ_API_KEY`.

---

## 2. Create the Dedicated Demo Account & Generate Synthetic Tasks

Run the reproducible demo seeder (fixed seed `42`, ~77 days / 11 weeks of varied task history):

```powershell
cd backend
.\venv\Scripts\python.exe -m app.ml.seed_demo_data
```

- Creates (or reuses) the dedicated demo account:
  - **Email:** `ml-demo@taskflow.local`
  - **Password:** `MlDemoUser!2026`
- Refuses to modify any existing account that contains non-demo tasks.
- Idempotent: re-running skips insertion unless `--reset` is passed.

---

## 3. Train the Synthetic Completion Time Estimator

Train and evaluate the offline regression model on the isolated synthetic benchmark dataset (never mixes with real user training):

```powershell
.\venv\Scripts\python.exe -m app.ml.train_models --synthetic
```

This writes `backend/app/ml/artifacts/completion_estimator_synthetic.joblib` with `trained_on_synthetic: true`.

When real `tasks.completed_at` records (`>= 20` completed tasks) exist in PostgreSQL, train the real model separately:

```powershell
.\venv\Scripts\python.exe -m app.ml.train_models --from-db
```

---

## 4. Test the ML Endpoints

Start the FastAPI server from `backend/`:

```powershell
.\venv\Scripts\uvicorn.exe app.main:app --reload
```

1. Obtain a JWT access token via `POST /auth/login` using `username=ml-demo@taskflow.local` and `password=MlDemoUser!2026`.
2. Call the ML endpoints with `Authorization: Bearer <token>`:
   - `GET /analytics/ml/insights` — Adaptive Productivity Insights & IsolationForest anomaly detection
   - `POST /analytics/ml/completion-estimate` — Completion Time Estimation (`{ "title": "Prepare weekly status brief", "priority": "high", "due_date": "2026-12-08" }`)
   - `GET /analytics/ml/workload-patterns` — Weekly Workload Pattern Clustering (`KMeans` + Silhouette selection)

---

## 5. Clean Up Only Generated Demo Records

To remove only the `[ML-DEMO]` tasks created by the seeder without touching any other user's data:

```powershell
.\venv\Scripts\python.exe -m app.ml.seed_demo_data --cleanup
```

To regenerate fresh demo tasks for the demo account:

```powershell
.\venv\Scripts\python.exe -m app.ml.seed_demo_data --reset
```
