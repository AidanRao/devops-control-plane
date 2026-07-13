from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CreateTerminalSessionRequest(BaseModel):
    shell: str = Field(default="/bin/zsh", description="要启动的 shell 路径。")
    cwd: str = Field(default="", description="session 初始工作目录。")
    env: Optional[dict[str, str]] = Field(
        default=None,
        description="会话初始环境变量补丁。",
    )
    cols: int = Field(default=120, description="终端列数。")
    rows: int = Field(default=32, description="终端行数。")
    title: str = Field(default="", description="session 展示标题。")


class TerminalSession(BaseModel):
    sessionId: str
    deviceId: str
    status: str
    title: str
    shell: str
    cwd: Optional[str] = None
    envSummary: Optional[dict[str, str]] = None
    cols: int
    rows: int
    createdAt: str
    updatedAt: str
    lastActiveAt: str
    exitCode: Optional[int] = None
    closeReason: Optional[str] = None


class CreateTerminalSessionResponse(BaseModel):
    session: TerminalSession


class ListTerminalSessionsResponse(BaseModel):
    items: List[TerminalSession] = Field(default_factory=list)


class TerminalSessionSnapshot(BaseModel):
    session: TerminalSession
    capabilities: dict[str, bool]
    seq: int
    connectedClients: int = 0


class UpdateTerminalSessionRequest(BaseModel):
    title: str = Field(default="", description="更新后的会话标题。")


class DeleteTerminalSessionResponse(BaseModel):
    ok: bool


class EventFrame(BaseModel):
    type: str = "event"
    event: str
    payload: Any


class RequestFrame(BaseModel):
    type: str = "req"
    id: str
    method: str
    params: Any
    idempotencyKey: Optional[str] = None


class ResponseFrame(BaseModel):
    type: str = "res"
    id: str
    ok: bool
    payload: Optional[Any] = None
    error: Optional[Dict[str, Any]] = None


class TerminalSessionOpenPayload(BaseModel):
    requestId: str
    sessionId: str
    deviceId: str
    shell: str
    cwd: str
    env: Optional[Dict[str, str]] = None
    cols: int
    rows: int
    title: str


class TerminalSessionOpenedPayload(BaseModel):
    requestId: str
    sessionId: str
    agentSessionRef: str
    shellPid: int
    cwd: str
    title: str


class TerminalStdinWritePayload(BaseModel):
    sessionId: str
    data: str


class TerminalSessionResizePayload(BaseModel):
    sessionId: str
    cols: int
    rows: int


class TerminalSessionSignalPayload(BaseModel):
    sessionId: str
    signal: str


class TerminalSessionClosePayload(BaseModel):
    sessionId: str
    reason: Optional[str] = None


class TerminalStdoutChunkPayload(BaseModel):
    sessionId: str
    seq: int
    stream: str
    data: str
    cwd: Optional[str] = None
    title: Optional[str] = None
    isBinary: bool = False


class TerminalSessionStatePayload(BaseModel):
    sessionId: str
    status: str
    title: str
    cwd: Optional[str] = None
    cols: int
    rows: int
    seq: int
    updatedAt: str


class TerminalSessionClosedPayload(BaseModel):
    sessionId: str
    exitCode: Optional[int] = None
    reason: str


class TerminalSessionErrorPayload(BaseModel):
    sessionId: str
    code: str
    message: str


class TerminalSessionAttachParams(BaseModel):
    sessionId: str
    afterSeq: int = 0
