__all__ = ["Task", "TaskService", "TaskStatus"]


def __getattr__(name: str):
    if name in {"Task", "TaskStatus"}:
        from . import domain

        return getattr(domain, name)
    if name == "TaskService":
        from .service import TaskService

        return TaskService
    raise AttributeError(name)
