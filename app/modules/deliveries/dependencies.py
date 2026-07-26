from dataclasses import dataclass

from fastapi import Request

from .service import DeliveryService


@dataclass(frozen=True)
class DeliveryDependencies:
    delivery_service: DeliveryService


def get_delivery_dependencies(request: Request) -> DeliveryDependencies:
    return DeliveryDependencies(delivery_service=request.app.state.container.get(DeliveryService))
