__all__ = ["DeploymentService"]


def __getattr__(name: str):
    if name == "DeploymentService":
        from .service import DeploymentService

        return DeploymentService
    raise AttributeError(name)
