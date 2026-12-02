
from typing import Optional

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.user import User
from app.models.task import Task
from app.models.task_event import TaskEvent
from app.models.task_history import TaskHistory
from app.schemas.task import TaskCreate, TaskResponse, TaskUpdate
from app.dependencies.auth import get_current_user

router = APIRouter(prefix="/tasks", tags=["Tasks"])


def _attach_postponement_counts(
    db: Session,
    user_id: int,
    tasks: list[Task]
) -> list[Task]:
    if not tasks:
        return tasks

    task_ids = [task.id for task in tasks]

    counts = dict(
        db.query(TaskHistory.task_id, func.count(TaskHistory.id))
        .filter(
            TaskHistory.user_id == user_id,
            TaskHistory.task_id.in_(task_ids)
        )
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
    query = db.query(Task).filter(Task.user_id == current_user.id)

    if status_filter:
        query = query.filter(Task.status == status_filter)

    if q:
        query = query.filter(Task.title.ilike(f"%{q}%"))

    if sort == "created_at":
        query = query.order_by(Task.created_at.desc())
    elif sort == "due_date":
        query = query.order_by(Task.due_date.asc())

    tasks = query.all()

    return _attach_postponement_counts(
        db, current_user.id, tasks
    )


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

    old_due_date = task.due_date

    try:
        # Track status changes
        if "status" in update_data:
            new_status = update_data["status"]
            old_status = task.status

            if old_status != new_status:
                if old_status == "pending" and new_status == "completed":
                    task.completed_at = func.now()

                    events.append(TaskEvent(
                        task_id=task.id,
                        user_id=current_user.id,
                        event_type="completed",
                        old_value="pending",
                        new_value="completed"
                    ))

                elif old_status == "completed" and new_status == "pending":
                    task.completed_at = None

                    events.append(TaskEvent(
                        task_id=task.id,
                        user_id=current_user.id,
                        event_type="reopened",
                        old_value="completed",
                        new_value="pending"
                    ))

        # Track deadline changes in both history systems
        if "due_date" in update_data:
            new_due_date = update_data["due_date"]

            if old_due_date != new_due_date:
                history = TaskHistory(
                    task_id=task.id,
                    user_id=current_user.id,
                    old_due_date=old_due_date,
                    new_due_date=new_due_date
                )
                db.add(history)

                events.append(TaskEvent(
                    task_id=task.id,
                    user_id=current_user.id,
                    event_type="deadline_changed",
                    old_value=(
                        old_due_date.isoformat()
                        if old_due_date else None
                    ),
                    new_value=(
                        new_due_date.isoformat()
                        if new_due_date else None
                    )
                ))

        # Track priority changes
        if "priority" in update_data:
            old_priority = task.priority
            new_priority = update_data["priority"]

            if old_priority != new_priority:
                events.append(TaskEvent(
                    task_id=task.id,
                    user_id=current_user.id,
                    event_type="priority_changed",
                    old_value=old_priority,
                    new_value=new_priority
                ))

        # Apply requested task updates
        for key, value in update_data.items():
            setattr(task, key, value)

        if events:
            db.add_all(events)

        db.commit()
        db.refresh(task)

    except Exception:
        db.rollback()
        raise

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

    return {"message": "Task deleted successfully"}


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
