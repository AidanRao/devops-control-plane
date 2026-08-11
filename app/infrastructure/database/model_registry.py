"""Import module-owned tables exactly once before schema initialization."""

from ...modules.agents import models as agent_models
from ...modules.container_runtime import models as runtime_models
from ...modules.deployments import models as deployment_models
from ...modules.deliveries import models as delivery_models
from ...modules.image_builds import models as image_build_models
from ...modules.image_registries import models as image_registry_models
from ...modules.projects import models as project_models
from ...modules.services import models as service_models
from ...modules.workflows import models as workflow_models
from ...modules.terminal_sessions import models as terminal_models
from ...modules.users import models as user_models

__all__ = [
    "agent_models",
    "deployment_models",
    "delivery_models",
    "image_build_models",
    "image_registry_models",
    "project_models",
    "runtime_models",
    "service_models",
    "terminal_models",
    "user_models",
    "workflow_models",
]
