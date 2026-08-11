from __future__ import annotations

import uuid

from sqlalchemy import select

from ...shared.transaction_context import read_session_scope, transaction_scope
from ...shared.utils import utcnow
from .domain import User
from .models import users


class PostgresUserRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def get_by_id(self, user_id: str) -> User | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(users).where(users.c.id == user_id)
            ).mappings().one_or_none()
            return self._user(row) if row else None

    def get_by_sso_user_id(self, sso_user_id: str) -> User | None:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(users).where(users.c.sso_user_id == sso_user_id)
            ).mappings().one_or_none()
            return self._user(row) if row else None

    def sync_sso_user(
        self,
        *,
        sso_user_id: str,
        email: str | None,
        username: str | None,
        avatar_url: str | None,
        touch_login: bool,
    ) -> User:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            row = session.execute(
                select(users)
                .where(users.c.sso_user_id == sso_user_id)
                .with_for_update()
            ).mappings().one_or_none()
            if row is None:
                user_id = str(uuid.uuid4())
                values = {
                    "id": user_id,
                    "sso_user_id": sso_user_id,
                    "email": email,
                    "username": username,
                    "avatar_url": avatar_url,
                    "last_login_at": now,
                    "created_at": now,
                    "updated_at": now,
                }
                session.execute(users.insert().values(**values))
                return User(**values)

            values = {
                "email": email,
                "username": username,
                "avatar_url": avatar_url,
                "updated_at": now,
            }
            if touch_login:
                values["last_login_at"] = now
            session.execute(
                users.update().where(users.c.id == row["id"]).values(**values)
            )
            return User(
                id=row["id"],
                sso_user_id=row["sso_user_id"],
                email=email,
                username=username,
                avatar_url=avatar_url,
                last_login_at=values.get("last_login_at", row["last_login_at"]),
                created_at=row["created_at"],
                updated_at=now,
            )

    @staticmethod
    def _user(row) -> User:
        return User(
            id=row["id"],
            sso_user_id=row["sso_user_id"],
            email=row["email"],
            username=row["username"],
            avatar_url=row["avatar_url"],
            last_login_at=row["last_login_at"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
