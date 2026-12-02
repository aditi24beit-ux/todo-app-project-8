from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import Optional

from app.database.session import get_db
from app.models.user import User
from app.models.task import Task
from app.models.task_history import TaskHistory
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
from app.dependencies.auth import get_current_user

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def _attach_postponement_counts(db: Session, user_id: int, tasks: list[Task]) -> list[Task]:
    if not tasks:
        return tasks

    task_ids = [t.id for t in tasks]
    counts = dict(
        db.query(TaskHistory.task_id, func.count(TaskHistory.id))
        .filter(TaskHistory.user_id == user_id, TaskHistory.task_id.in_(task_ids))
        .filter(
            TaskHistory.old_due_date.isnot(None),
            TaskHistory.new_due_date.isnot(None),
            TaskHistory.new_due_date > TaskHistory.old_due_date
        )
        .group_by(TaskHistory.task_id)
        .all()
    )
    for task in tasks:
        setattr(task, "postponement_count", counts.get(task.id, 0))
    return tasks


@router.get("/", response_model=list[TaskResponse])
def get_tasks(
    status_filter: Optional[str] = None,
    q: Optional[str] = None,
    sort: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Task).filter(
        Task.user_id == current_user.id
    )

    # Filter by task status
    if status_filter:
        query = query.filter(Task.status == status_filter)

    # Search tasks by title
    if q:
        query = query.filter(Task.title.ilike(f"%{q}%"))

    # Sort tasks
    if sort == "created_at":
        query = query.order_by(Task.created_at.desc())

    elif sort == "due_date":
        query = query.order_by(Task.due_date.asc())

    tasks = query.all()
    return _attach_postponement_counts(db, current_user.id, tasks)


@router.post(
    "/",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED
)
def create_task(
    task_data: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    new_task = Task(
        user_id=current_user.id,
        title=task_data.title,
        description=task_data.description,
        priority=task_data.priority,
        due_date=task_data.due_date
    )

    db.add(new_task)
    db.commit()
    db.refresh(new_task)

    return new_task


@router.patch("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: int,
    task_data: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(Task).filter(
        Task.id == task_id,
        Task.user_id == current_user.id,
    ).first()

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    # Save the old due date before making changes
    old_due_date = task.due_date

    # Get only the fields that the user actually sent
    update_data = task_data.model_dump(exclude_unset=True)

    # Update the task
    for key, values in update_data.items():
        setattr(task, key, values)

    # Record the due-date change
    if "due_date" in update_data and old_due_date != task.due_date:
        history = TaskHistory(
            task_id=task.id,
            user_id=current_user.id,
            old_due_date=old_due_date,
            new_due_date=task.due_date
        )

        db.add(history)

    db.commit()
    db.refresh(task)
    _attach_postponement_counts(db, current_user.id, [task])

    return task


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(Task).filter(
        Task.id == task_id,
        Task.user_id == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    db.delete(task)
    db.commit()

    return {
        "message": "Task deleted successfully"
    }


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(Task).filter(
        Task.id == task_id,
        Task.user_id == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    _attach_postponement_counts(db, current_user.id, [task])
    return task