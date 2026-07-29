from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ImageRegistryPayload(BaseModel):
    name: str = Field(..., max_length=120)
    registry_type: str = Field(default="aliyun_acr", max_length=60)
    registry_url: str = Field(..., max_length=500)
    auth_config: dict[str, str] = Field(default_factory=dict)


class ImageRegistryView(BaseModel):
    id: str
    name: str
    registry_type: str
    registry_url: str
    auth_config: dict[str, str] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ImageRegistriesResponse(BaseModel):
    items: List[ImageRegistryView] = Field(default_factory=list)


class ImageNamespacePayload(BaseModel):
    registry_id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=300)
    username: str = Field(default="", max_length=300)
    password: str = Field(default="", max_length=1000)
    api_client_id: str = Field(default="", max_length=300)
    api_client_secret: str = Field(default="", max_length=1000)
    remark: str = Field(default="", max_length=100)


class ImageNamespaceView(BaseModel):
    id: str
    registry_id: str
    name: str
    username: str = ""
    has_password: bool = False
    api_client_id: str = ""
    has_api_client_secret: bool = False
    remark: str = ""
    is_healthy: bool
    health_status: str = "unknown"
    last_checked_at: datetime
    repository_count: int = 0
    created_at: datetime
    updated_at: datetime


class ImageRepositoryPayload(BaseModel):
    namespace_id: str = Field(..., max_length=64)
    name: str = Field(..., max_length=300)
    remark: str = Field(default="", max_length=100)


class ImageRepositoryView(BaseModel):
    id: str
    registry_id: str
    namespace_id: str
    namespace: str
    name: str
    registry_url: str
    full_name: str
    remark: str = ""
    is_healthy: bool
    health_status: str = "unknown"
    last_checked_at: datetime
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class ImageRepositoriesResponse(BaseModel):
    items: List[ImageRepositoryView] = Field(default_factory=list)


class RemoteRepositoryCheckResponse(BaseModel):
    exists: bool


class NamespaceRepositorySyncResponse(BaseModel):
    items: List[ImageRepositoryView] = Field(default_factory=list)
    created_count: int = 0
    existing_count: int = 0


class ImageCatalogNamespaceView(ImageNamespaceView):
    repositories: List[ImageRepositoryView] = Field(default_factory=list)


class ImageCatalogRegistryView(ImageRegistryView):
    namespaces: List[ImageCatalogNamespaceView] = Field(default_factory=list)


class ImageRegistryCatalogResponse(BaseModel):
    items: List[ImageCatalogRegistryView] = Field(default_factory=list)


class AssociatedServiceView(BaseModel):
    id: str
    project_id: str
    project_name: str
    name: str


class ImageRepositoryDetailView(BaseModel):
    repository: ImageRepositoryView
    namespace: ImageNamespaceView
    registry: ImageRegistryView
    services: List[AssociatedServiceView] = Field(default_factory=list)


class ImagePlatformView(BaseModel):
    digest: str = ""
    platform: str = "-"
    size_bytes: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ImageTagView(BaseModel):
    id: str
    repository_id: str
    tag: str
    platforms: List[ImagePlatformView] = Field(default_factory=list)
    synced_at: datetime


class ImageTagsResponse(BaseModel):
    items: List[ImageTagView] = Field(default_factory=list)
