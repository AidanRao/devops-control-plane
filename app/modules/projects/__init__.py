__all__ = ["ProjectEnvironmentService", "ProjectNetworkService", "ProjectService"]


def __getattr__(name: str):
    if name in __all__:
        from . import service

        return getattr(service, name)
    raise AttributeError(name)
