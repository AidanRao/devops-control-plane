from ...infrastructure.database import SessionLocal
from .domain import TaskStatus
from .repository import PostgresTaskRepository, TaskConflictError

task_repository = PostgresTaskRepository(SessionLocal)

def _start_task(task_id: str):
    task = task_repository.get(task_id)
    if task is None:
        raise ValueError("task not found")
    try:
        return task_repository.transition(
            task_id,
            {TaskStatus.PENDING, TaskStatus.RUNNING},
            TaskStatus.RUNNING,
        )
    except TaskConflictError:
        current = task_repository.get(task_id)
        if current is None or current.status in {
            TaskStatus.CANCELLED,
            TaskStatus.SUCCEEDED,
        }:
            return current
        raise


def _finish(task_id: str, status: str, result: dict) -> None:
    task_repository.transition(
        task_id,
        {TaskStatus.RUNNING},
        TaskStatus.SUCCEEDED if status == "Succeeded" else TaskStatus.FAILED,
        result=result,
        error_code=None if status == "Succeeded" else "TASK_FAILED",
        error_message=None if status == "Succeeded" else str(result.get("error_message") or "task failed"),
    )


def _fail(task_id: str, exc: Exception) -> None:
    task = task_repository.get(task_id)
    if task is None or task.status != TaskStatus.RUNNING:
        return
    task_repository.transition(
        task_id,
        {TaskStatus.RUNNING},
        TaskStatus.FAILED,
        error_code="TASK_EXCEPTION",
        error_message=str(exc),
    )

