__all__ = ["terminal_sessions"]


def __getattr__(name: str):
    if name == "terminal_sessions":
        from .service import terminal_sessions

        return terminal_sessions
    raise AttributeError(name)
