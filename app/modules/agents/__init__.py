__all__ = ["AgentRegistryService", "agent_registry"]


def __getattr__(name: str):
    if name in __all__:
        from . import service

        return getattr(service, name)
    raise AttributeError(name)
