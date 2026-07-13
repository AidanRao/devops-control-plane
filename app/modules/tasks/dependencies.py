from fastapi import Request

from .repository import PostgresTaskRepository
from .service import TaskService


def get_task_repository(request: Request) -> PostgresTaskRepository:
    return request.app.state.container.get(PostgresTaskRepository)


def get_task_service(request: Request) -> TaskService:
    return request.app.state.container.get(TaskService)
