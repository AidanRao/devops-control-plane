from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ChallengePayload(BaseModel):
    nonce: str
    ts: int


class EventFrame(BaseModel):
    type: str = "event"
    event: str
    payload: Any


class ClientInfo(BaseModel):
    id: str
    version: str
    platform: str
    mode: str


class DeviceInfo(BaseModel):
    id: str
    publicKey: str
    signature: str
    signedAt: int
    nonce: str


class AuthInfo(BaseModel):
    token: str


class ConnectParams(BaseModel):
    minProtocol: int
    maxProtocol: int
    client: ClientInfo
    role: str
    scopes: List[str] = []
    device: DeviceInfo
    auth: AuthInfo


class RequestFrame(BaseModel):
    type: str = "req"
    id: str
    method: str
    params: Any
    idempotencyKey: Optional[str] = None


class HelloPolicy(BaseModel):
    tickIntervalMs: int


class HelloAuth(BaseModel):
    deviceToken: str
    role: str
    scopes: List[str] = []


class HelloOkPayload(BaseModel):
    type: str = "hello-ok"
    protocol: int
    policy: HelloPolicy
    auth: Optional[HelloAuth] = None


class ResponseFrame(BaseModel):
    type: str = "res"
    id: str
    ok: bool
    payload: Optional[Any] = None
    error: Optional[Dict[str, Any]] = None


class CommandPushPayload(BaseModel):
    task_uuid: str
    command: str
    correlationId: str
    timeoutSeconds: int = 30
    workDir: Optional[str] = None


class ResultChunkPayload(BaseModel):
    """Agent -> Server 的结果分片事件负载，对齐 Go 侧 ResultChunkPayload。"""

    task_uuid: str
    correlationId: str
    agentId: str
    seq: int
    stdoutChunk: Optional[str] = None
    stderrChunk: Optional[str] = None
    exitCode: Optional[int] = None
    isFinal: bool = False
    sentAt: Optional[int] = None  # Agent 发送时间（毫秒时间戳），MVP 可为空


class ResultAckPayload(BaseModel):
    """Server -> Agent 的结果分片确认事件负载。"""

    task_uuid: str
    agentId: str
    seq: int
    receivedAt: int


class RuntimeOperationPushPayload(BaseModel):
    protocolVersion: int
    operationId: str
    deploymentId: str
    stepId: str
    stepName: str
    runtime: str
    type: str
    timeoutSeconds: int
    spec: Dict[str, Any]
    requestedAt: int


class RuntimeOperationAcceptedPayload(BaseModel):
    operationId: str
    deploymentId: str
    stepId: str
    agentId: str
    acceptedAt: int


class RuntimeOperationProgressPayload(BaseModel):
    operationId: str
    deploymentId: str
    stepId: str
    agentId: str
    message: str = ""
    details: Dict[str, Any] = Field(default_factory=dict)
    sentAt: int


class RuntimeOperationResultPayload(BaseModel):
    operationId: str
    deploymentId: str
    stepId: str
    agentId: str
    status: str
    code: str
    message: str
    details: Dict[str, Any]
    startedAt: int
    finishedAt: int
    sentAt: int


class RuntimeOperationAckPayload(BaseModel):
    operationId: str
    deploymentId: str
    stepId: str
    agentId: str
    receivedAt: int


class MetricsSnapshot(BaseModel):
    """Agent 所在节点的资源快照，嵌入在心跳中上报。"""

    cpuPercent: float
    memPercent: float
    memUsed: int
    memTotal: int
    load1: float
    numGoroutine: int


class HeartbeatPayload(BaseModel):
    deviceId: str
    ts: int
    metrics: Optional[MetricsSnapshot] = None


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
