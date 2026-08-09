from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from ...shared.utils import utcnow
from ...shared.transaction_context import read_session_scope, transaction_scope
from ..deployments.models import deployments
from ..services.models import services
from ..workflows.domain import TERMINAL_WORKFLOW_STATUSES
from ..workflows.models import workflow_runs
from .domain import (
    DeliveryRecord,
    DeliveryRecordPage,
    DeliveryRun,
    DeliverySource,
    DeliveryTarget,
    GitDeliverySource,
    ImageDeliverySource,
    normalize_github_metadata,
)
from .models import delivery_leases, delivery_runs, delivery_targets


delivery_workflows = workflow_runs.alias("delivery_workflows")
deployment_workflows = workflow_runs.alias("deployment_workflows")


class DeliveryRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_runs(self, project_id: str, service_id: str) -> list[DeliveryRun]:
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(
                select(delivery_runs, services.c.project_id.label("project_id"))
                .join(services, delivery_runs.c.service_id == services.c.id)
                .where(services.c.project_id == project_id)
                .where(delivery_runs.c.service_id == service_id)
                .order_by(delivery_runs.c.created_at.desc())
            ).mappings().all()
            return [self._from_row(session, row) for row in rows]

    def list_recent_branches(self, service_id: str, limit: int = 3) -> list[str]:
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(
                select(delivery_runs.c.git_branch)
                .where(delivery_runs.c.service_id == service_id)
                .where(delivery_runs.c.source_kind == "git")
                .where(delivery_runs.c.git_reference_type == "branch")
                .where(func.trim(delivery_runs.c.git_branch) != "")
                .order_by(
                    delivery_runs.c.pushed_at.desc(),
                    delivery_runs.c.created_at.desc(),
                )
            ).scalars()
            branches: list[str] = []
            for branch in rows:
                if branch not in branches:
                    branches.append(branch)
                if len(branches) >= max(0, limit):
                    break
            return branches

    def get(self, delivery_run_id: str) -> Optional[DeliveryRun]:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(delivery_runs, services.c.project_id.label("project_id"))
                .join(services, delivery_runs.c.service_id == services.c.id)
                .where(delivery_runs.c.id == delivery_run_id)
            ).mappings().first()
            return self._from_row(session, row) if row else None

    def find_by_trigger(self, trigger_id: str, service_id: str) -> Optional[DeliveryRun]:
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(delivery_runs, services.c.project_id.label("project_id"))
                .join(services, delivery_runs.c.service_id == services.c.id)
                .where(delivery_runs.c.trigger_id == trigger_id)
                .where(delivery_runs.c.service_id == service_id)
            ).mappings().first()
            return self._from_row(session, row) if row else None

    def create(
        self,
        *,
        project_id: str,
        service_id: str,
        trigger_id: str,
        source: DeliverySource,
        trigger_payload: dict,
        environment_names: list[str],
        pushed_at: datetime | None = None,
        service_config_snapshot: dict | None = None,
        environment_snapshots: dict[str, dict] | None = None,
    ) -> tuple[DeliveryRun, bool]:
        captured_at = pushed_at or utcnow()
        snapshots = environment_snapshots or {}
        run = DeliveryRun(
            id=str(uuid.uuid4()),
            project_id=project_id,
            service_id=service_id,
            trigger_id=trigger_id,
            source=source,
            pushed_at=captured_at,
            service_config_snapshot=dict(service_config_snapshot or {}),
            trigger_payload=dict(trigger_payload),
            targets=[
                DeliveryTarget(
                    id=str(uuid.uuid4()),
                    delivery_run_id="",
                    environment_name=name,
                    environment_config_snapshot=dict(snapshots.get(name) or {}),
                    snapshot_captured_at=captured_at if snapshots.get(name) else None,
                )
                for name in dict.fromkeys(environment_names)
            ],
        )
        for target in run.targets:
            target.delivery_run_id = run.id
        with transaction_scope(self.session_factory) as session:
            try:
                with session.begin_nested():
                    return self.save(run), True
            except IntegrityError:
                existing = self.find_by_trigger(trigger_id, service_id)
                if existing is None:
                    raise
                return existing, False

    def save(self, run: DeliveryRun) -> DeliveryRun:
        run.updated_at = utcnow()
        values = {
            "service_id": run.service_id,
            "trigger_id": run.trigger_id,
            **self._source_values(run.source),
            "pushed_at": run.pushed_at,
            "service_config_snapshot": dict(run.service_config_snapshot),
            "trigger_payload": dict(run.trigger_payload),
            "workflow_run_id": run.workflow_run_id,
            "image_build_id": run.image_build_id,
            "updated_at": run.updated_at,
        }
        with transaction_scope(self.session_factory) as session:
            existing = session.scalar(select(delivery_runs.c.id).where(delivery_runs.c.id == run.id))
            if existing:
                session.execute(update(delivery_runs).where(delivery_runs.c.id == run.id).values(**values))
                session.execute(delete(delivery_targets).where(delivery_targets.c.delivery_run_id == run.id))
            else:
                session.execute(delivery_runs.insert().values(id=run.id, created_at=run.created_at, **values))
            for target in run.targets:
                session.execute(
                    delivery_targets.insert().values(
                        id=target.id,
                        delivery_run_id=target.delivery_run_id,
                        environment_name=target.environment_name,
                        disposition=target.disposition,
                        deployment_id=target.deployment_id,
                        environment_config_snapshot=dict(
                            target.environment_config_snapshot
                        ),
                        snapshot_captured_at=target.snapshot_captured_at,
                        disposition_reason=target.disposition_reason,
                    )
                )
        return run

    def list_records(
        self,
        project_id: str,
        service_id: str,
        *,
        page: int = 1,
        page_size: int = 10,
        branches: list[str] | None = None,
        environments: list[str] | None = None,
        statuses: list[str] | None = None,
        pushed_from: datetime | None = None,
        pushed_to: datetime | None = None,
    ) -> DeliveryRecordPage:
        public_status = self._public_status_expression()
        statement = (
            select(
                delivery_targets.c.id.label("target_id"),
                public_status.label("public_status"),
            )
            .select_from(
                delivery_targets.join(
                    delivery_runs,
                    delivery_targets.c.delivery_run_id == delivery_runs.c.id,
                )
                .join(services, delivery_runs.c.service_id == services.c.id)
                .outerjoin(
                    delivery_workflows,
                    delivery_runs.c.workflow_run_id == delivery_workflows.c.id,
                )
                .outerjoin(
                    deployments,
                    delivery_targets.c.deployment_id == deployments.c.id,
                )
                .outerjoin(
                    deployment_workflows,
                    deployments.c.workflow_run_id == deployment_workflows.c.id,
                )
            )
            .where(services.c.project_id == project_id)
            .where(delivery_runs.c.service_id == service_id)
        )
        if branches:
            statement = (
                statement.where(delivery_runs.c.source_kind == "git")
                .where(delivery_runs.c.git_reference_type == "branch")
                .where(delivery_runs.c.git_branch.in_(branches))
            )
        if environments:
            statement = statement.where(
                delivery_targets.c.environment_name.in_(environments)
            )
        if statuses:
            statement = statement.where(public_status.in_(statuses))
        if pushed_from:
            statement = statement.where(delivery_runs.c.pushed_at >= pushed_from)
        if pushed_to:
            statement = statement.where(delivery_runs.c.pushed_at <= pushed_to)

        normalized_page = max(1, page)
        normalized_page_size = min(100, max(1, page_size))
        ordered = statement.order_by(
            delivery_runs.c.pushed_at.desc(),
            delivery_targets.c.id.desc(),
        )
        with read_session_scope(self.session_factory) as session:
            total = int(
                session.execute(
                    select(func.count()).select_from(statement.subquery())
                ).scalar_one()
            )
            rows = session.execute(
                ordered.offset((normalized_page - 1) * normalized_page_size).limit(
                    normalized_page_size
                )
            ).mappings().all()
            items = [
                self._record_from_target_id(
                    session,
                    row["target_id"],
                    row["public_status"],
                )
                for row in rows
            ]
            branches_facet = list(
                session.scalars(
                    select(delivery_runs.c.git_branch)
                    .join(services, delivery_runs.c.service_id == services.c.id)
                    .where(services.c.project_id == project_id)
                    .where(delivery_runs.c.service_id == service_id)
                    .where(delivery_runs.c.source_kind == "git")
                    .where(delivery_runs.c.git_reference_type == "branch")
                    .where(func.trim(delivery_runs.c.git_branch) != "")
                    .distinct()
                    .order_by(delivery_runs.c.git_branch)
                )
            )
            environments_facet = list(
                session.scalars(
                    select(delivery_targets.c.environment_name)
                    .select_from(
                        delivery_targets.join(
                            delivery_runs,
                            delivery_targets.c.delivery_run_id == delivery_runs.c.id,
                        ).join(
                            services,
                            delivery_runs.c.service_id == services.c.id,
                        )
                    )
                    .where(services.c.project_id == project_id)
                    .where(delivery_runs.c.service_id == service_id)
                    .distinct()
                    .order_by(delivery_targets.c.environment_name)
                )
            )
        return DeliveryRecordPage(
            items=items,
            total=total,
            page=normalized_page,
            page_size=normalized_page_size,
            branches=branches_facet,
            environments=environments_facet,
        )

    def get_record(self, target_id: str) -> DeliveryRecord | None:
        public_status = self._public_status_expression()
        with read_session_scope(self.session_factory) as session:
            row = session.execute(
                select(
                    delivery_targets.c.id.label("target_id"),
                    public_status.label("public_status"),
                )
                .select_from(
                    delivery_targets.join(
                        delivery_runs,
                        delivery_targets.c.delivery_run_id == delivery_runs.c.id,
                    )
                    .outerjoin(
                        delivery_workflows,
                        delivery_runs.c.workflow_run_id == delivery_workflows.c.id,
                    )
                    .outerjoin(
                        deployments,
                        delivery_targets.c.deployment_id == deployments.c.id,
                    )
                    .outerjoin(
                        deployment_workflows,
                        deployments.c.workflow_run_id == deployment_workflows.c.id,
                    )
                )
                .where(delivery_targets.c.id == target_id)
            ).mappings().first()
            if row is None:
                return None
            return self._record_from_target_id(
                session,
                row["target_id"],
                row["public_status"],
            )

    def find_current_record(
        self,
        project_id: str,
        service_id: str,
        environment_name: str,
        *,
        runtime_image: str,
        commit_sha: str,
    ) -> DeliveryRecord | None:
        statement = (
            select(
                delivery_targets.c.id.label("target_id"),
                deployments.c.resolved_image,
                deployments.c.image_tag,
                deployments.c.image_digest,
                delivery_runs.c.source_kind,
                delivery_runs.c.commit_sha,
            )
            .select_from(
                delivery_targets.join(
                    delivery_runs,
                    delivery_targets.c.delivery_run_id == delivery_runs.c.id,
                ).join(
                    services,
                    delivery_runs.c.service_id == services.c.id,
                ).join(
                    deployments,
                    delivery_targets.c.deployment_id == deployments.c.id,
                ).join(
                    deployment_workflows,
                    deployments.c.workflow_run_id == deployment_workflows.c.id,
                )
            )
            .where(services.c.project_id == project_id)
            .where(delivery_runs.c.service_id == service_id)
            .where(delivery_targets.c.environment_name == environment_name)
            .where(deployment_workflows.c.status == "Succeeded")
            .order_by(
                deployment_workflows.c.finished_at.desc(),
                deployments.c.created_at.desc(),
            )
        )
        normalized_image = str(runtime_image or "").strip()
        normalized_commit = str(commit_sha or "").strip().lower()
        with read_session_scope(self.session_factory) as session:
            rows = session.execute(statement).mappings().all()
            for row in rows:
                suffix = f":{row['image_tag']}"
                resolved_image = str(row["resolved_image"] or "")
                digest = str(row["image_digest"] or "")
                if not resolved_image.endswith(suffix) or not digest:
                    continue
                candidate_image = f"{resolved_image[:-len(suffix)]}@{digest}"
                candidate_commit = str(row["commit_sha"] or "").strip().lower()
                same_commit = (
                    bool(normalized_commit and candidate_commit)
                    and (
                        normalized_commit.startswith(candidate_commit)
                        or candidate_commit.startswith(normalized_commit)
                    )
                )
                source_matches = (
                    same_commit if row["source_kind"] == "git" else True
                )
                if candidate_image == normalized_image and source_matches:
                    return self._record_from_target_id(
                        session,
                        row["target_id"],
                        "Ready",
                    )
        return None

    def has_active_delivery(self, service_id: str) -> bool:
        with read_session_scope(self.session_factory) as session:
            return bool(
                session.scalar(
                    select(delivery_runs.c.id)
                    .join(
                        delivery_workflows,
                        delivery_runs.c.workflow_run_id == delivery_workflows.c.id,
                    )
                    .where(delivery_runs.c.service_id == service_id)
                    .where(
                        delivery_workflows.c.status.in_(
                            ["Queued", "Running", "Waiting", "Cancelling"]
                        )
                    )
                    .limit(1)
                )
            )

    def delete_record(self, target_id: str) -> bool:
        with transaction_scope(self.session_factory) as session:
            target = session.execute(
                select(
                    delivery_targets.c.delivery_run_id,
                    delivery_targets.c.deployment_id,
                ).where(delivery_targets.c.id == target_id)
            ).mappings().first()
            if target is None:
                return False

            deployment_id = target["deployment_id"]
            if deployment_id:
                session.execute(
                    delete(deployments).where(deployments.c.id == deployment_id)
                )

            delivery_run_id = target["delivery_run_id"]
            session.execute(
                delete(delivery_targets).where(delivery_targets.c.id == target_id)
            )
            remaining_targets = session.scalar(
                select(func.count())
                .select_from(delivery_targets)
                .where(delivery_targets.c.delivery_run_id == delivery_run_id)
            )
            if not remaining_targets:
                session.execute(
                    delete(delivery_runs).where(
                        delivery_runs.c.id == delivery_run_id
                    )
                )
            return True

    def supersede_queued(
        self,
        service_id: str,
        git_branch: str,
        *,
        exclude_id: str | None = None,
    ) -> list[str]:
        with read_session_scope(self.session_factory) as session:
            statement = (
                select(delivery_workflows.c.id)
                .join(
                    delivery_workflows,
                    delivery_runs.c.workflow_run_id == delivery_workflows.c.id,
                )
                .where(delivery_runs.c.service_id == service_id)
                .where(delivery_runs.c.source_kind == "git")
                .where(delivery_runs.c.git_branch == git_branch)
                .where(delivery_workflows.c.status == "Queued")
            )
            if exclude_id:
                statement = statement.where(delivery_runs.c.id != exclude_id)
            return list(session.scalars(statement))

    def try_acquire_lease(
        self, service_id: str, workflow_run_id: str
    ) -> bool:
        now = utcnow()
        with transaction_scope(self.session_factory) as session:
            existing = session.execute(
                select(delivery_leases, workflow_runs.c.status)
                .join(
                    workflow_runs,
                    delivery_leases.c.workflow_run_id == workflow_runs.c.id,
                )
                .where(delivery_leases.c.service_id == service_id)
                .with_for_update()
            ).mappings().one_or_none()
            if existing is not None:
                if existing["workflow_run_id"] == workflow_run_id:
                    return True
                if str(existing["status"]) not in {
                    status.value for status in TERMINAL_WORKFLOW_STATUSES
                }:
                    return False
                session.execute(
                    delete(delivery_leases).where(
                        delivery_leases.c.service_id == service_id
                    )
                )
            session.execute(
                delivery_leases.insert().values(
                    service_id=service_id,
                    workflow_run_id=workflow_run_id,
                    acquired_at=now,
                )
            )
            return True

    def release_lease(self, service_id: str, workflow_run_id: str) -> None:
        with transaction_scope(self.session_factory) as session:
            session.execute(
                delete(delivery_leases)
                .where(delivery_leases.c.service_id == service_id)
                .where(delivery_leases.c.workflow_run_id == workflow_run_id)
            )

    def release_lease_for_workflow(self, workflow_run_id: str) -> None:
        """Idempotently clean up a delivery lease at any workflow terminal state."""

        with transaction_scope(self.session_factory) as session:
            session.execute(
                delete(delivery_leases).where(
                    delivery_leases.c.workflow_run_id == workflow_run_id
                )
            )

    @staticmethod
    def _from_row(session, row) -> DeliveryRun:
        execution = DeliveryRepository._execution(
            session, row.get("workflow_run_id")
        )
        targets = session.execute(
            select(delivery_targets)
            .where(delivery_targets.c.delivery_run_id == row["id"])
            .order_by(delivery_targets.c.environment_name)
        ).mappings().all()
        if row["source_kind"] == "image":
            source: DeliverySource = ImageDeliverySource(
                repository_id=row.get("image_repository_id") or "",
                repository=row.get("image_repository") or "",
                tag=row.get("image_tag") or "",
                digest=row.get("image_digest") or "",
            )
        else:
            source = GitDeliverySource(
                reference_type=row.get("git_reference_type") or "branch",
                branch=row.get("git_branch") or None,
                commit_sha=row.get("commit_sha") or "",
                message=row.get("commit_message") or "",
                github_metadata=normalize_github_metadata(row.get("github_metadata")),
            )
        return DeliveryRun(
            id=row["id"], project_id=row["project_id"], service_id=row["service_id"],
            trigger_id=row["trigger_id"], source=source,
            pushed_at=row.get("pushed_at") or row["created_at"],
            service_config_snapshot=dict(row.get("service_config_snapshot") or {}),
            trigger_payload=dict(row["trigger_payload"] or {}),
            status=DeliveryRepository._run_status(execution),
            workflow_run_id=row.get("workflow_run_id"),
            image_build_id=row["image_build_id"],
            error_message=str(
                execution.get("error_message")
                or dict(execution.get("output") or {}).get("error_message")
                or ""
            ),
            targets=[
                DeliveryRepository._target_from_row(session, target)
                for target in targets
            ],
            created_at=row["created_at"], updated_at=row["updated_at"],
            started_at=execution.get("started_at") if execution else None,
            finished_at=execution.get("finished_at") if execution else None,
        )

    @staticmethod
    def _source_values(source: DeliverySource) -> dict[str, object | None]:
        if isinstance(source, GitDeliverySource):
            return {
                "source_kind": "git",
                "git_reference_type": source.reference_type,
                "git_branch": source.branch,
                "commit_sha": source.commit_sha,
                "commit_message": source.message,
                "github_metadata": normalize_github_metadata(source.github_metadata),
                "image_repository_id": None,
                "image_repository": None,
                "image_tag": None,
                "image_digest": None,
            }
        return {
            "source_kind": "image",
            "git_reference_type": None,
            "git_branch": None,
            "commit_sha": None,
            "commit_message": None,
            "github_metadata": None,
            "image_repository_id": source.repository_id,
            "image_repository": source.repository,
            "image_tag": source.tag,
            "image_digest": source.digest,
        }

    @staticmethod
    def _public_status_expression():
        return case(
            (deployment_workflows.c.status == "Succeeded", "Ready"),
            (
                or_(
                    deployment_workflows.c.status.in_(["Failed", "TimedOut"]),
                    delivery_workflows.c.status.in_(["Failed", "TimedOut"]),
                ),
                "Error",
            ),
            (
                or_(
                    delivery_targets.c.disposition == "Skipped",
                    delivery_workflows.c.status == "Cancelled",
                ),
                "Canceled",
            ),
            (
                or_(
                    deployment_workflows.c.status.in_(
                        ["Running", "Waiting", "Cancelling"]
                    ),
                    delivery_workflows.c.status.in_(
                        ["Running", "Waiting", "Cancelling"]
                    ),
                ),
                "Running",
            ),
            else_="Pending",
        )

    @staticmethod
    def _execution(session, workflow_run_id: str | None) -> dict:
        if not workflow_run_id:
            return {}
        row = session.execute(
            select(workflow_runs).where(workflow_runs.c.id == workflow_run_id)
        ).mappings().one_or_none()
        return dict(row or {})

    @staticmethod
    def _run_status(execution: dict) -> str:
        status = str(execution.get("status") or "")
        if (
            status == "Cancelled"
            and execution.get("cancellation_reason") == "Superseded"
        ):
            return "Superseded"
        if status == "Succeeded":
            code = str(dict(execution.get("output") or {}).get("code") or "")
            if code == "DELIVERY_PARTIALLY_SUCCEEDED":
                return "PartiallyFailed"
            if code == "DELIVERY_SUPERSEDED":
                return "Superseded"
        return status or "Queued"

    @staticmethod
    def _target_from_row(session, row) -> DeliveryTarget:
        execution = {}
        if row.get("deployment_id"):
            workflow_id = session.scalar(
                select(deployments.c.workflow_run_id).where(
                    deployments.c.id == row["deployment_id"]
                )
            )
            execution = DeliveryRepository._execution(session, workflow_id)
        disposition = row.get("disposition")
        status = "Skipped" if disposition == "Skipped" else str(
            execution.get("status") or "Pending"
        )
        if status in {"Queued"}:
            status = "Pending"
        elif status in {"Waiting", "Cancelling"}:
            status = "Running"
        reason = str(row.get("disposition_reason") or "")
        return DeliveryTarget(
            id=row["id"],
            delivery_run_id=row["delivery_run_id"],
            environment_name=row["environment_name"],
            status=status,
            disposition=disposition,
            deployment_id=row.get("deployment_id"),
            environment_config_snapshot=dict(
                row.get("environment_config_snapshot") or {}
            ),
            snapshot_captured_at=row.get("snapshot_captured_at"),
            error_message=reason or str(execution.get("error_message") or ""),
            disposition_reason=reason,
        )

    def _record_from_target_id(
        self,
        session,
        target_id: str,
        public_status: str,
    ) -> DeliveryRecord:
        target_row = session.execute(
            select(delivery_targets).where(delivery_targets.c.id == target_id)
        ).mappings().one()
        run_row = session.execute(
            select(delivery_runs, services.c.project_id.label("project_id"))
            .join(services, delivery_runs.c.service_id == services.c.id)
            .where(
                delivery_runs.c.id == target_row["delivery_run_id"]
            )
        ).mappings().one()
        run = self._from_row(session, run_row)
        target = next(item for item in run.targets if item.id == target_id)
        return DeliveryRecord(run=run, target=target, public_status=public_status)
