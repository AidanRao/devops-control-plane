from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.infrastructure.database import model_registry as _model_registry
from app.infrastructure.database.base import metadata
from app.modules.auth.service import AuthenticatedUser
from app.modules.projects.access import ProjectAccessService, ProjectMembershipConflict
from app.modules.projects.domain import ProjectPermission, ProjectRole
from app.modules.projects.models import project_members
from app.modules.projects.repository import (
    PostgresProjectEnvironmentRepository,
    PostgresProjectRepository,
)
from app.modules.projects.service import ProjectService
from app.modules.users.repository import PostgresUserRepository
from app.modules.users.service import UserService


@pytest.fixture
def access_context():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, future=True)
    users = UserService(PostgresUserRepository(sessions))
    projects = ProjectService(
        PostgresProjectRepository(sessions),
        PostgresProjectEnvironmentRepository(sessions),
    )
    access = ProjectAccessService(sessions)
    yield sessions, users, projects, access
    engine.dispose()


def _login(users: UserService, sso_user_id: str, username: str):
    return users.sync_login(
        AuthenticatedUser(
            sso_user_id=sso_user_id,
            email=f"{username}@example.test",
            username=username,
            avatar_url=f"https://example.test/{username}.png",
        )
    )


def test_sso_identity_uses_stable_internal_id_and_refreshes_profile(access_context):
    _sessions, users, _projects, _access = access_context

    first = _login(users, "sso-123", "before")
    refreshed = _login(users, "sso-123", "after")
    another = _login(users, "sso-456", "another")

    assert first.id == refreshed.id
    assert refreshed.username == "after"
    assert refreshed.sso_user_id == "sso-123"
    assert another.id != first.id
    assert first.id not in {first.sso_user_id, another.sso_user_id}


def test_project_membership_roles_and_owner_transfer_use_internal_ids(access_context):
    sessions, users, projects, access = access_context
    owner = _login(users, "external-owner", "owner")
    developer = _login(users, "external-developer", "developer")
    reporter = _login(users, "external-reporter", "reporter")
    project = projects.create_project("RBAC", owner_user_id=owner.id)

    owner_access = access.require(project.id, owner.id, ProjectPermission.MANAGE_MEMBERS)
    assert owner_access.role is ProjectRole.OWNER
    access.add_member(project.id, developer.id, ProjectRole.DEVELOPER)
    access.add_member(project.id, reporter.id, ProjectRole.REPORTER)

    assert access.require(project.id, reporter.id, ProjectPermission.READ).role is ProjectRole.REPORTER
    with pytest.raises(HTTPException) as forbidden:
        access.require(project.id, reporter.id, ProjectPermission.WRITE)
    assert forbidden.value.status_code == 403

    with pytest.raises(ProjectMembershipConflict):
        access.add_member(project.id, developer.id, ProjectRole.REPORTER)
    with pytest.raises(ValueError, match="OWNER"):
        access.update_member(project.id, developer.id, ProjectRole.OWNER)
    with pytest.raises(ValueError, match="owner"):
        access.remove_member(project.id, owner.id)

    with pytest.raises(IntegrityError):
        with sessions.begin() as session:
            session.execute(
                project_members.update()
                .where(project_members.c.project_id == project.id)
                .where(project_members.c.user_id == reporter.id)
                .values(role=ProjectRole.OWNER.value)
            )

    access.transfer_ownership(project.id, owner.id, developer.id)
    assert access.access_for(project.id, developer.id).role is ProjectRole.OWNER
    assert access.access_for(project.id, owner.id).role is ProjectRole.DEVELOPER

    with sessions() as session:
        stored_user_ids = set(
            session.scalars(
                select(project_members.c.user_id).where(
                    project_members.c.project_id == project.id
                )
            )
        )
    assert stored_user_ids == {owner.id, developer.id, reporter.id}
    assert "external-owner" not in stored_user_ids


def test_candidates_only_include_logged_in_non_members(access_context):
    _sessions, users, projects, access = access_context
    owner = _login(users, "sso-owner", "owner")
    candidate = _login(users, "sso-candidate", "candidate")
    project = projects.create_project("Candidates", owner_user_id=owner.id)

    assert [user.id for user in access.candidate_users(project.id, "candidate")] == [candidate.id]
    access.add_member(project.id, candidate.id, ProjectRole.REPORTER)
    assert access.candidate_users(project.id, "candidate") == []
