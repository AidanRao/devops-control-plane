__all__ = ["ContainerRuntimeService"]


def __getattr__(name: str):
    if name == "ContainerRuntimeService":
        from .service import ContainerRuntimeService

        return ContainerRuntimeService
    raise AttributeError(name)
