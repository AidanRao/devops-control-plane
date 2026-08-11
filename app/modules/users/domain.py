from dataclasses import dataclass, field
from datetime import datetime

from ...shared.utils import utcnow


@dataclass(frozen=True)
class User:
    id: str
    sso_user_id: str
    email: str | None = None
    username: str | None = None
    avatar_url: str | None = None
    last_login_at: datetime = field(default_factory=utcnow)
    created_at: datetime = field(default_factory=utcnow)
    updated_at: datetime = field(default_factory=utcnow)
