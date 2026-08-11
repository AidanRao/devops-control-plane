from __future__ import annotations

from ..auth.service import AuthenticatedUser
from .domain import User
from .repository import PostgresUserRepository


class UserService:
    def __init__(self, repository: PostgresUserRepository) -> None:
        self.repository = repository

    def sync_login(self, identity: AuthenticatedUser) -> User:
        return self.repository.sync_sso_user(
            sso_user_id=identity.sso_user_id,
            email=identity.email,
            username=identity.username,
            avatar_url=identity.avatar_url,
            touch_login=True,
        )

    def resolve_identity(self, identity: AuthenticatedUser) -> User:
        user = self.repository.get_by_sso_user_id(identity.sso_user_id)
        if user is not None:
            return user
        return self.repository.sync_sso_user(
            sso_user_id=identity.sso_user_id,
            email=identity.email,
            username=identity.username,
            avatar_url=identity.avatar_url,
            touch_login=False,
        )
