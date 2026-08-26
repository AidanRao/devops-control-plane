from fastapi import Depends
from .dependencies import (
    AgentDependencies as ApiDependencies,
    get_agent_dependencies as get_api_dependencies,
)
from ...bootstrap.presenters import *
from ...bootstrap.presenters import (
    _container_action_response,
    _container_logs_view,
    _container_resource_history_view,
    _container_status_view,
    _deployment_view,
    _image_build_view,
    _image_namespace_view,
    _image_registry_catalog_response,
    _image_registry_view,
    _image_repository_detail_view,
    _image_repository_view,
    _image_tag_view,
    _map_domain_error,
    _map_registry_client_error,
    _project_environment_view,
    _project_network_view,
    _project_view,
    _service_view,
)

router = APIRouter()

@router.post("/commands", response_model=CreateCommandResponse)
async def create_command_endpoint(body: CreateCommandRequest,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> CreateCommandResponse:
    """创建命令任务并通过 WS 向 Agent 广播 command.push。

    MVP 中不区分目标 Agent，仅做简单广播。
    """

    online_agents = set(deps.connection_manager.active_connections)
    targets = (
        [target for target in body.targets if target in online_agents]
        if body.targets
        else sorted(online_agents)
    )
    task_uuid = deps.create_command(body, targets)

    payload = CommandPushPayload(
        task_uuid=task_uuid,
        command=body.command,
        correlationId=str(uuid.uuid4()),
        timeoutSeconds=body.timeoutSeconds,
        workDir=body.workDir,
    )

    # 广播给所有在线 Agent。
    await deps.connection_manager.broadcast_command(payload, targets)

    return CreateCommandResponse(task_uuid=task_uuid)


@router.get("/commands/{task_uuid}", response_model=CommandStatusResponse)
async def get_command_status_endpoint(task_uuid: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> CommandStatusResponse:
    """按 task_uuid 查询命令状态与结果。"""

    status = deps.get_command_status(task_uuid)
    if status is None:
        raise HTTPException(status_code=404, detail="command not found")
    return status


@router.get("/agents", response_model=AgentsResponse)
async def list_agents(
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> AgentsResponse:
    """返回在线 + 已持久化离线 Agent 列表。"""

    agents = []
    persisted = {record.device_id: record for record in deps.agent_registry.list_agents()}
    all_device_ids = set(persisted.keys()) | set(deps.connection_manager.active_connections.keys())

    for device_id in sorted(all_device_ids):
        metrics = deps.connection_manager.get_last_metrics(device_id)
        record = persisted.get(device_id)
        agents.append(
            AgentInfo(
                device_id=device_id,
                online=device_id in deps.connection_manager.active_connections,
                hasDeviceToken=deps.connection_manager.has_valid_token(device_id),
                lastHeartbeat=deps.connection_manager.get_last_heartbeat(device_id),
                cpuPercent=metrics.cpuPercent if metrics else None,
                memPercent=metrics.memPercent if metrics else None,
                memUsed=metrics.memUsed if metrics else None,
                memTotal=metrics.memTotal if metrics else None,
                osFamily=record.os_family,
                osName=record.os_name,
                osVersion=record.os_version,
                kernelVersion=record.kernel_version,
                architecture=record.architecture,
                remark=record.remark if record else None,
            )
        )

    return AgentsResponse(agents=agents)


@router.put("/agents/{device_id}/remark", response_model=UpdateAgentRemarkResponse)
async def update_agent_remark(
    device_id: str, body: UpdateAgentRemarkRequest,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> UpdateAgentRemarkResponse:
    """更新某个 Agent 的备注（持久化到 agent registry）。"""

    saved = deps.agent_registry.set_remark(device_id, body.remark)
    return UpdateAgentRemarkResponse(device_id=device_id, remark=saved)



@router.get(
    "/agents/{device_id}/commands",
    response_model=AgentCommandHistoryResponse,
)
async def list_agent_commands(device_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> AgentCommandHistoryResponse:
    """返回某个 Agent 参与过的历史命令，按时间倒序。"""

    items = deps.list_commands_for_agent(device_id)
    return AgentCommandHistoryResponse(device_id=device_id, items=items)


@router.post(
    "/agents/{device_id}/terminal-sessions",
    response_model=CreateTerminalSessionResponse,
)
async def create_terminal_session(
    device_id: str, body: CreateTerminalSessionRequest,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> CreateTerminalSessionResponse:
    if not deps.connection_manager.has_connection(device_id):
        raise HTTPException(status_code=503, detail="agent is offline")

    session = deps.terminal_sessions.create_session(
        device_id=device_id,
        shell=body.shell,
        cwd=body.cwd,
        env=body.env,
        cols=body.cols,
        rows=body.rows,
        title=body.title or body.shell.rsplit("/", 1)[-1],
    )

    payload = TerminalSessionOpenPayload(
        requestId=str(uuid.uuid4()),
        sessionId=session.sessionId,
        deviceId=device_id,
        shell=body.shell,
        cwd=body.cwd,
        env=body.env,
        cols=body.cols,
        rows=body.rows,
        title=session.title,
    )
    await deps.connection_manager.send_event(device_id, "terminal.session.open", payload.model_dump())
    return CreateTerminalSessionResponse(session=session)


@router.get(
    "/agents/{device_id}/terminal-sessions",
    response_model=ListTerminalSessionsResponse,
)
async def list_terminal_sessions(device_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> ListTerminalSessionsResponse:
    return ListTerminalSessionsResponse(items=deps.terminal_sessions.list_sessions_for_device(device_id))


@router.get(
    "/agents/{device_id}/terminal-sessions/{session_id}",
    response_model=TerminalSessionSnapshot,
)
async def get_terminal_session(
    device_id: str, session_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> TerminalSessionSnapshot:
    snapshot = deps.terminal_sessions.get_snapshot(session_id)
    if snapshot is None or snapshot.session.deviceId != device_id:
        raise HTTPException(status_code=404, detail="terminal session not found")
    snapshot.connectedClients = deps.connection_manager.count_terminal_clients(session_id)
    return snapshot


@router.patch(
    "/agents/{device_id}/terminal-sessions/{session_id}",
    response_model=CreateTerminalSessionResponse,
)
async def update_terminal_session(
    device_id: str, session_id: str, body: UpdateTerminalSessionRequest,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> CreateTerminalSessionResponse:
    session = deps.terminal_sessions.get_session(session_id)
    if session is None or session.deviceId != device_id:
        raise HTTPException(status_code=404, detail="terminal session not found")
    updated = deps.terminal_sessions.update_session_title(session_id, body.title)
    return CreateTerminalSessionResponse(session=updated)


@router.delete(
    "/agents/{device_id}/terminal-sessions/{session_id}",
    response_model=DeleteTerminalSessionResponse,
)
async def delete_terminal_session(
    device_id: str, session_id: str,
    deps: ApiDependencies = Depends(get_api_dependencies),
) -> DeleteTerminalSessionResponse:
    session = deps.terminal_sessions.get_session(session_id)
    if session is None or session.deviceId != device_id:
        raise HTTPException(status_code=404, detail="terminal session not found")

    if deps.connection_manager.has_connection(device_id):
        deps.terminal_sessions.mark_closing(session_id, "client_closed")
        payload = TerminalSessionClosePayload(sessionId=session_id, reason="client_closed")
        await deps.connection_manager.send_event(device_id, "terminal.session.close", payload.model_dump())
    else:
        deps.terminal_sessions.mark_closed(session_id, exit_code=None, reason="agent_offline")

    return DeleteTerminalSessionResponse(ok=True)

