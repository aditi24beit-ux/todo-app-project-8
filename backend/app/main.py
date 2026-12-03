
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from app.database.connection import Base, engine
from app.models import User, Task, TaskEvent, TaskHistory
from app.routes import (
    auth,
    tasks,
    admin,
    insights,
    procrastination,
    ml_analytics,
    analytics,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create database tables if they do not exist
    Base.metadata.create_all(bind=engine)

    # Ensure completed_at column exists on pre-existing tasks tables
    inspector = inspect(engine)
    if inspector.has_table("tasks"):
        existing_cols = {
            col["name"] for col in inspector.get_columns("tasks")
        }
        if "completed_at" not in existing_cols:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE tasks "
                        "ADD COLUMN completed_at TIMESTAMP NULL"
                    )
                )

    yield


app = FastAPI(
    title="TaskFlow AI Procrastination Analyzer API",
    lifespan=lifespan,
)

cors_origins_env = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
)

allowed_origins = [
    origin.strip()
    for origin in cors_origins_env.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(admin.router)
app.include_router(insights.router)
app.include_router(procrastination.router)
app.include_router(ml_analytics.router)
app.include_router(analytics.router)


@app.get("/")
def index():
    return {"message": "This is a todo-app"}
