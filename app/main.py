"""ASGI compatibility entrypoint.

Application composition lives in :mod:`app.bootstrap.application`.
"""

from .bootstrap.application import create_app


app = create_app()


def get_app():
    return app
