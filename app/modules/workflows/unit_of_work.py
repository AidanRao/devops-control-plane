from __future__ import annotations

from types import TracebackType

from ...shared.transaction_context import current_database_session


class WorkflowUnitOfWork:
    """Explicit transaction boundary used by workflow state and outbox writes."""

    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory
        self._transaction = None
        self.session = None
        self._token = None

    def __enter__(self):
        self._transaction = self._session_factory.begin()
        self.session = self._transaction.__enter__()
        # pysqlite otherwise starts a SAVEPOINT before a physical BEGIN for
        # the first nested idempotency guard; releasing that savepoint commits
        # it independently and breaks the outer UoW rollback contract.
        if self.session.bind.dialect.name == "sqlite":
            self.session.connection().exec_driver_sql("BEGIN")
        self._token = current_database_session.set(self.session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        assert self._transaction is not None and self._token is not None
        try:
            return self._transaction.__exit__(exc_type, exc, traceback)
        finally:
            current_database_session.reset(self._token)
