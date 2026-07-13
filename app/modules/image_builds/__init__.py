__all__ = ["ImageBuildService"]


def __getattr__(name: str):
    if name == "ImageBuildService":
        from .service import ImageBuildService

        return ImageBuildService
    raise AttributeError(name)
