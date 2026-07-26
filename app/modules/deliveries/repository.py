from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError

from ...shared.utils import utcnow
from .domain import DeliveryRun, DeliveryTarget
from .models import delivery_runs, delivery_targets


class DeliveryRepository:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def list_runs(self, project_id: str, service_id: str) -> list[DeliveryRun]:
        with self.session_factory() as session:
            rows = session.execute(
                select(delivery_runs)
                .where(delivery_runs.c.project_id == project_id)
                .where(delivery_runs.c.service_id == service_id)
                .order_by(delivery_runs.c.created_at.desc())
            ).mappings().all()
            return [self._from_row(session, row) for row in rows]

    def get(self, delivery_run_id: str) -> Optional[DeliveryRun]:
        with self.session_factory() as session:
            row = session.execute(
                select(delivery_runs).where(delivery_runs.c.id == delivery_run_id)
            ).mappings().first()
            return self._from_row(session, row) if row else None

    def find_by_github_delivery(self, delivery_id: str, service_id: str) -> Optional[DeliveryRun]:
        with self.session_factory() as session:
            row = session.execute(
                select(delivery_runs)
                .where(delivery_runs.c.github_delivery_id == delivery_id)
                .where(delivery_runs.c.service_id == service_id)
            ).mappings().first()
            return self._from_row(session, row) if row else None

    def create(
        self,
        *,
        project_id: str,
        service_id: str,
        github_delivery_id: str,
        git_branch: str,
        commit_sha: str,
        trigger_payload: dict,
        environment_names: list[str],
    ) -> tuple[DeliveryRun, bool]:
        run = DeliveryRun(
            id=str(uuid.uuid4()),
            project_id=project_id,
            service_id=service_id,
            github_delivery_id=github_delivery_id,
            git_branch=git_branch,
            commit_sha=commit_sha,
            trigger_payload=dict(trigger_payload),
            targets=[
                DeliveryTarget(
                    id=str(uuid.uuid4()),
                    delivery_run_id="",
                    environment_name=name,
                )
                for name in dict.fromkeys(environment_names)
            ],
        )
        for target in run.targets:
            target.delivery_run_id = run.id
        try:
            return self.save(run), True
        except IntegrityError:
            existing = self.find_by_github_delivery(github_delivery_id, service_id)
            if existing is None:
                raise
            return existing, False

    def save(self, run: DeliveryRun) -> DeliveryRun:
        run.updated_at = utcnow()
        values = {
            "project_id": run.project_id,
            "service_id": run.service_id,
            "github_delivery_id": run.github_delivery_id,
            "git_branch": run.git_branch,
            "commit_sha": run.commit_sha,
            "trigger_payload": dict(run.trigger_payload),
            "status": run.status,
            "image_build_id": run.image_build_id,
            "error_message": run.error_message,
            "updated_at": run.updated_at,
            "started_at": run.started_at,
            "finished_at": run.finished_at,
        }
        with self.session_factory.begin() as session:
            existing = session.scalar(select(delivery_runs.c.id).where(delivery_runs.c.id == run.id))
            if existing:
                session.execute(update(delivery_runs).where(delivery_runs.c.id == run.id).values(**values))
                session.execute(delete(delivery_targets).where(delivery_targets.c.delivery_run_id == run.id))
            else:
                session.execute(delivery_runs.insert().values(id=run.id, created_at=run.created_at, **values))
            for target in run.targets:
                session.execute(delivery_targets.insert().values(**vars(target)))
        return run

    def supersede_queued(
        self,
        service_id: str,
        git_branch: str,
        *,
        exclude_id: str | None = None,
    ) -> list[str]:
        now = utcnow()
        with self.session_factory.begin() as session:
            statement = (
                select(delivery_runs.c.id)
                .where(delivery_runs.c.service_id == service_id)
                .where(delivery_runs.c.git_branch == git_branch)
                .where(delivery_runs.c.status == "Queued")
            )
            if exclude_id:
                statement = statement.where(delivery_runs.c.id != exclude_id)
            ids = list(session.scalars(statement))
            if ids:
                session.execute(
                    update(delivery_runs)
                    .where(delivery_runs.c.id.in_(ids))
                    .values(status="Superseded", updated_at=now, finished_at=now)
                )
            return ids

    def try_start(self, delivery_run_id: str, service_id: str) -> bool:
        now = utcnow()
        with self.session_factory.begin() as session:
            if session.bind.dialect.name == "postgresql":
                session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtext(:service_id))"),
                    {"service_id": service_id},
                )
            running = session.scalar(
                select(delivery_runs.c.id)
                .where(delivery_runs.c.service_id == service_id)
                .where(delivery_runs.c.status == "Running")
                .where(delivery_runs.c.id != delivery_run_id)
                .limit(1)
            )
            if running:
                return False
            changed = session.execute(
                update(delivery_runs)
                .where(delivery_runs.c.id == delivery_run_id)
                .where(delivery_runs.c.status == "Queued")
                .values(status="Running", started_at=now, updated_at=now)
            )
            return changed.rowcount == 1

    @staticmethod
    def _from_row(session, row) -> DeliveryRun:
        targets = session.execute(
            select(delivery_targets)
            .where(delivery_targets.c.delivery_run_id == row["id"])
            .order_by(delivery_targets.c.environment_name)
        ).mappings().all()
        return DeliveryRun(
            id=row["id"], project_id=row["project_id"], service_id=row["service_id"],
            github_delivery_id=row["github_delivery_id"], git_branch=row["git_branch"],
            commit_sha=row["commit_sha"], trigger_payload=dict(row["trigger_payload"] or {}),
            status=row["status"], image_build_id=row["image_build_id"],
            error_message=row["error_message"] or "",
            targets=[DeliveryTarget(**dict(target)) for target in targets],
            created_at=row["created_at"], updated_at=row["updated_at"],
            started_at=row["started_at"], finished_at=row["finished_at"],
        )
