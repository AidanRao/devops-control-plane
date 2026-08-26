import asyncio
from types import SimpleNamespace

from pydantic import ValidationError
import pytest

from app.modules.agents.repository import AgentRecord
from app.modules.agents.schemas import ClientInfo


def _client(**overrides):
    payload = {
        "id": "devops-agent",
        "version": "1.0.0",
        "mode": "server",
        "system": {
            "osFamily": "linux",
            "osName": "Ubuntu",
            "osVersion": "24.04",
            "kernelVersion": "6.8.0-31-generic",
            "architecture": "amd64",
        },
    }
    payload.update(overrides)
    return payload


def test_client_info_accepts_required_system_info() -> None:
    client = ClientInfo.model_validate(_client())

    assert client.system.osName == "Ubuntu"
    assert client.system.architecture == "amd64"


@pytest.mark.parametrize(
    "payload",
    [
        _client(system=None),
        _client(platform="linux/amd64"),
        _client(system={
            "osFamily": "linux",
            "osName": "Ubuntu",
            "osVersion": "24.04",
            "kernelVersion": "6.8.0-31-generic",
            "architecture": "amd64",
            "platform": "linux/amd64",
        }),
        _client(system={
            "osFamily": "linux",
            "osName": "U" * 101,
            "osVersion": "24.04",
            "kernelVersion": "6.8.0-31-generic",
            "architecture": "amd64",
        }),
    ],
)
def test_client_info_rejects_missing_legacy_or_invalid_system_info(payload) -> None:
    with pytest.raises(ValidationError):
        ClientInfo.model_validate(payload)


def test_agents_api_returns_persisted_system_info_for_offline_agent() -> None:
    from app.modules.agents.dependencies import AgentDependencies
    from app.modules.agents.router import list_agents

    record = AgentRecord(
        device_id="agent-1",
        os_family="linux",
        os_name="Ubuntu",
        os_version="24.04",
        kernel_version="6.8.0-31-generic",
        architecture="amd64",
    )
    dependencies = AgentDependencies(
        agent_registry=SimpleNamespace(list_agents=lambda: [record]),
        connection_manager=SimpleNamespace(
            active_connections={},
            get_last_metrics=lambda _device_id: None,
            get_last_heartbeat=lambda _device_id: None,
            has_valid_token=lambda _device_id: False,
        ),
        terminal_sessions=None,
        create_command=None,
        get_command_status=None,
        list_commands_for_agent=None,
    )

    response = asyncio.run(list_agents(dependencies))

    assert response.agents[0].model_dump() == {
        "device_id": "agent-1",
        "online": False,
        "hasDeviceToken": False,
        "lastHeartbeat": None,
        "cpuPercent": None,
        "memPercent": None,
        "memUsed": None,
        "memTotal": None,
        "osFamily": "linux",
        "osName": "Ubuntu",
        "osVersion": "24.04",
        "kernelVersion": "6.8.0-31-generic",
        "architecture": "amd64",
        "remark": None,
    }
