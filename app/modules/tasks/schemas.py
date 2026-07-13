from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CreateTaskResponse(BaseModel):
    id: str
    taskId: Optional[str] = None


class UnifiedTaskView(BaseModel):
    id: str
    type: str
    status: str
    celeryTaskId: str
    resourceType: str
    resourceId: str
    attempt: int
    errorCode: Optional[str] = None
    errorMessage: Optional[str] = None
    input: Dict[str, Any] = Field(default_factory=dict)
    result: Dict[str, Any] = Field(default_factory=dict)
    createdAt: datetime
    updatedAt: datetime
    startedAt: Optional[datetime] = None
    finishedAt: Optional[datetime] = None


class TaskBacklogByTypeView(BaseModel):
    type: str
    pending: int
    running: int
    cancelling: int
    active: int


class TaskBacklogView(BaseModel):
    pending: int
    running: int
    cancelling: int
    active: int
    oldestPendingAt: Optional[datetime] = None
    generatedAt: datetime
    byType: List[TaskBacklogByTypeView] = Field(default_factory=list)
