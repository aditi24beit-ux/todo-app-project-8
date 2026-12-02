
from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional

from app.database.session import get_db
from app.models.user import User
from app.models.task import Task
from app.models.task_event import TaskEvent
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
from app.dependencies.auth import get_current_user

router = APIRouter(prefix="/tasks", tags=["Tasks"])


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

    # Filter tasks by status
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

    return query.all()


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

    try:
        db.add(new_task)
        db.flush()

        # Record task creation
        creation_event = TaskEvent(
            task_id=new_task.id,
            user_id=current_user.id,
            event_type="created",
            old_value=None,
            new_value=new_task.title
        )

        db.add(creation_event)
        db.commit()
        db.refresh(new_task)

    except Exception:
        db.rollback()
        raise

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
        Task.user_id == current_user.id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    update_data = task_data.model_dump(exclude_unset=True)
    events = []

    try:
        # Track status changes
        if "status" in update_data:
            new_status = update_data["status"]
            old_status = task.status

            if old_status != new_status:

                if old_status == "pending" and new_status == "completed":
                    task.completed_at = func.now()

                    events.append(
                        TaskEvent(
                            task_id=task.id,
                            user_id=current_user.id,
                            event_type="completed",
                            old_value="pending",
                            new_value="completed"
                        )
                    )

                elif old_status == "completed" and new_status == "pending":
                    task.completed_at = None

                    events.append(
                        TaskEvent(
                            task_id=task.id,
                            user_id=current_user.id,
                            event_type="reopened",
                            old_value="completed",
                            new_value="pending"
                        )
                    )

        # Track deadline changes
        if "due_date" in update_data:
            old_date = task.due_date
            new_date = update_data["due_date"]

            if old_date != new_date:
                events.append(
                    TaskEvent(
                        task_id=task.id,
                        user_id=current_user.id,
                        event_type="deadline_changed",
                        old_value=old_date.isoformat() if old_date else None,
                        new_value=new_date.isoformat() if new_date else None
                    )
                )

        # Track priority changes
        if "priority" in update_data:
            old_priority = task.priority
            new_priority = update_data["priority"]

            if old_priority != new_priority:
                events.append(
                    TaskEvent(
                        task_id=task.id,
                        user_id=current_user.id,
                        event_type="priority_changed",
                        old_value=old_priority,
                        new_value=new_priority
                    )
                )

        # Apply all requested task updates
        for key, value in update_data.items():
            if key not in ("status", "due_date", "priority"):
                setattr(task, key, value)
            else:
                setattr(task, key, value)

        # Save task changes and events together
        if events:
            db.add_all(events)

        db.commit()
        db.refresh(task)

    except Exception:
        db.rollback()
        raise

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

    return task
