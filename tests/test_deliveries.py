from __future__ import annotations

import pytest
from datetime import datetime, timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.infrastructure.database.base import metadata
from app.infrastructure.database import model_registry as _model_registry
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.domain import ImageDeliverySource
from app.modules.services.domain import BranchTracking
from app.modules.services.schemas import BranchTrackingPayload
from app.modules.services.models import services


@pytest.mark.parametrize(
    ("operator", "values", "branch", "matches"),
    [
        ("is", ["main"], "main", True),
        ("is", ["Main"], "main", False),
        ("is_not", ["main"], "feature", True),
        ("in", ["main", "release"], "release", True),
        ("not_in", ["main", "release"], "feature", True),
        ("not_in", ["main", "release"], "main", False),
    ],
)
def test_branch_tracking_exact_match(operator, values, branch, matches):
    tracking = BranchTracking(enabled=True, operator=operator, branches=values)
    assert tracking.matches(branch) is matches


def test_branch_tracking_payload_normalizes_and_validates():
    payload = BranchTrackingPayload(enabled=True, operator="in", branches=[" main ", "main", "release"])
    assert payload.branches == ["main", "release"]
    with pytest.raises(ValueError, match="exactly one"):
        BranchTrackingPayload(enabled=True, operator="is", branches=["main", "release"])
    with pytest.raises(ValueError, match="at least one"):
        BranchTrackingPayload(enabled=True, operator="not_in", branches=[])
    with pytest.raises(ValueError, match="refs/heads"):
        BranchTrackingPayload(enabled=True, operator="is", branches=["refs/heads/main"])


def test_delivery_repository_deduplicates_trigger_and_persists_disposition():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    metadata.create_all(engine)
    factory = sessionmaker(bind=engine, future=True)
    now = datetime.now(timezone.utc)
    with factory.begin() as session:
        session.execute(
            services.insert().values(
                id="service-1", project_id="project-1", name="api",
                image_repository_id="repository-1", build_enabled=False,
                build_agent_id=None, github_installation_id=None,
                github_repository_id=None, github_repository_full_name=None,
                github_repository_connected_at=None, dockerfile_path="Dockerfile",
                build_context_dir=".", multi_platform_build_enabled=False,
                build_platforms=[], build_timeout_minutes=10,
                health_check_enabled=False, health_check_port=None,
                health_check_path="/", health_check_timeout_seconds=5,
                health_check_interval_seconds=2, health_check_retries=5,
                created_at=now, updated_at=now,
            )
        )
    repository = DeliveryRepository(factory)
    source = ImageDeliverySource(
        repository_id="repository-1",
        repository="registry.example/api",
        tag="release-42",
        digest="sha256:" + ("a" * 64),
    )

    first, created = repository.create(
        project_id="project-1",
        service_id="service-1",
        trigger_id="manual-image:1",
        source=source,
        trigger_payload={},
        environment_names=["production"],
    )
    duplicate, duplicate_created = repository.create(
        project_id="project-1",
        service_id="service-1",
        trigger_id="manual-image:1",
        source=source,
        trigger_payload={},
        environment_names=["production"],
    )
    first.targets[0].disposition = "Skipped"
    first.targets[0].disposition_reason = "branch tracking does not match"
    repository.save(first)

    persisted = repository.get(first.id)
    assert created is True
    assert duplicate_created is False
    assert duplicate.id == first.id
    assert persisted.targets[0].status == "Skipped"
    assert persisted.targets[0].error_message == "branch tracking does not match"
    engine.dispose()
