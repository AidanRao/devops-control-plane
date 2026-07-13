__all__ = ["ServiceService"]


def __getattr__(name: str):
    if name == "ServiceService":
        from .service import ServiceService

        return ServiceService
    raise AttributeError(name)
