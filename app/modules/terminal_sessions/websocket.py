import base64
import secrets
import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey

from ...core.config import settings
from ..agents.schemas import CommandResultSummary
from .schemas import (
    EventFrame,
    RequestFrame,
    ResponseFrame,
    TerminalSessionAttachParams,
    TerminalSessionClosePayload,
    TerminalSessionResizePayload,
    TerminalSessionSignalPayload,
    TerminalStdinWritePayload,
)
from ..agents.service import update_result
from ..agents.service import agent_registry
from ..agents.runtime_operations import RuntimeOperationService
from ..auth.service import get_current_user
from ..agents.connection_manager import manager
from .service import terminal_sessions

router = APIRouter()

@router.websocket("/ws/terminal")
async def terminal_websocket_endpoint(websocket: WebSocket) -> None:
    if settings.SSO_AUTH_ENABLED and get_current_user(websocket) is None:
        await websocket.close(code=1008)
        return

    await websocket.accept()

    try:
        while True:
            raw = await websocket.receive_json()
            await _handle_terminal_browser_message(websocket, raw)
    except WebSocketDisconnect:
        manager.detach_terminal_client(websocket)



async def _handle_terminal_browser_message(websocket: WebSocket, raw: Any) -> None:
    try:
        req = RequestFrame.model_validate(raw)
    except Exception:
        await websocket.send_json(
            ResponseFrame(
                id=str(raw.get("id", "")) if isinstance(raw, dict) else "",
                ok=False,
                error={"code": "BAD_REQUEST", "message": "invalid terminal request"},
            ).model_dump()
        )
        return

    try:
        if req.method == "terminal.session.attach":
            params = TerminalSessionAttachParams.model_validate(req.params)
            session = terminal_sessions.get_session(params.sessionId)
            if session is None:
                await websocket.send_json(
                    ResponseFrame(
                        id=req.id,
                        ok=False,
                        error={"code": "SESSION_NOT_FOUND", "message": "session not found"},
                    ).model_dump()
                )
                return

            manager.attach_terminal_client(params.sessionId, websocket)
            replay = terminal_sessions.replay_after(params.sessionId, params.afterSeq)
            snapshot = terminal_sessions.get_snapshot(params.sessionId)
            if snapshot:
                snapshot.connectedClients = manager.count_terminal_clients(params.sessionId)

            await websocket.send_json(
                ResponseFrame(
                    id=req.id,
                    ok=True,
                    payload={
                        "sessionId": params.sessionId,
                        "status": session.status,
                        "seq": snapshot.seq if snapshot else 0,
                        "replayFrom": params.afterSeq + 1,
                    },
                ).model_dump()
            )
            if snapshot is not None:
                await websocket.send_json(
                    EventFrame(
                        event="terminal.session.state",
                        payload={
                            "sessionId": session.sessionId,
                            "status": session.status,
                            "title": session.title,
                            "cwd": session.cwd or "",
                            "cols": session.cols,
                            "rows": session.rows,
                            "seq": snapshot.seq,
                            "updatedAt": session.updatedAt,
                        },
                    ).model_dump()
                )
            for item in replay:
                await websocket.send_json(
                    EventFrame(event="terminal.stdout.chunk", payload=item).model_dump()
                )
            return

        if req.method == "terminal.stdin.write":
            params = TerminalStdinWritePayload.model_validate(req.params)
            await _forward_terminal_event(params.sessionId, "terminal.stdin.write", params.model_dump())
            await websocket.send_json(
                ResponseFrame(id=req.id, ok=True, payload={"accepted": True}).model_dump()
            )
            return

        if req.method == "terminal.session.resize":
            params = TerminalSessionResizePayload.model_validate(req.params)
            await _forward_terminal_event(
                params.sessionId, "terminal.session.resize", params.model_dump()
            )
            await websocket.send_json(
                ResponseFrame(id=req.id, ok=True, payload={"accepted": True}).model_dump()
            )
            return

        if req.method == "terminal.session.signal":
            params = TerminalSessionSignalPayload.model_validate(req.params)
            await _forward_terminal_event(
                params.sessionId, "terminal.session.signal", params.model_dump()
            )
            await websocket.send_json(
                ResponseFrame(id=req.id, ok=True, payload={"accepted": True}).model_dump()
            )
            return

        if req.method == "terminal.session.close":
            params = TerminalSessionClosePayload.model_validate(req.params)
            terminal_sessions.mark_closing(params.sessionId, params.reason)
            await _forward_terminal_event(
                params.sessionId, "terminal.session.close", params.model_dump()
            )
            await websocket.send_json(
                ResponseFrame(id=req.id, ok=True, payload={"accepted": True}).model_dump()
            )
            return
    except KeyError:
        await websocket.send_json(
            ResponseFrame(
                id=req.id,
                ok=False,
                error={"code": "SESSION_NOT_FOUND", "message": "session not found"},
            ).model_dump()
        )
        return
    except ValueError as exc:
        await websocket.send_json(
            ResponseFrame(
                id=req.id,
                ok=False,
                error={"code": "BAD_REQUEST", "message": str(exc)},
            ).model_dump()
        )
        return

    await websocket.send_json(
        ResponseFrame(
            id=req.id,
            ok=False,
            error={"code": "METHOD_NOT_SUPPORTED", "message": f"unsupported method: {req.method}"},
        ).model_dump()
    )


async def _forward_terminal_event(session_id: str, event: str, payload: dict) -> None:
    session = terminal_sessions.get_session(session_id)
    if session is None:
        raise KeyError(session_id)
    if not manager.has_connection(session.deviceId):
        raise ValueError("agent is offline")
    await manager.send_event(session.deviceId, event, payload)
