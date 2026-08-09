from dotenv import load_dotenv
import os

load_dotenv()


class Settings:
    """最小配置对象，从 .env/环境变量中读取关键参数。

    TODO:
    - 后续可切换到 pydantic 的 Settings 管理，支持更多配置项与校验。
    """

    PORT: int = int(os.getenv("PORT", "8000"))
    STATIC_GATEWAY_TOKEN: str = os.getenv("STATIC_GATEWAY_TOKEN", "change_me")
    TICK_INTERVAL_MS: int = int(os.getenv("TICK_INTERVAL_MS", "15000"))
    IMAGE_REGISTRY_SYNC_INTERVAL_SECONDS: int = int(
        os.getenv("IMAGE_REGISTRY_SYNC_INTERVAL_SECONDS", "600")
    )

    # 设备令牌有效期（分钟），用于内存中的 deviceToken 过期控制。
    DEVICE_TOKEN_TTL_MINUTES: int = int(os.getenv("DEVICE_TOKEN_TTL_MINUTES", "1440"))

    # 允许的签名时间偏移窗口（秒），防止重放与时钟漂移导致的误判。
    MAX_SKEW_SECONDS: int = int(os.getenv("MAX_SKEW_SECONDS", "300"))

    # PostgreSQL connection string. Tests may override this with a SQLite URL.
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:123456@127.0.0.1:54350/devops_control_plane",
    )
    DATABASE_CONNECT_TIMEOUT_SECONDS: int = int(
        os.getenv("DATABASE_CONNECT_TIMEOUT_SECONDS", "5")
    )
    DATABASE_POOL_SIZE: int = int(os.getenv("DATABASE_POOL_SIZE", "5"))
    DATABASE_MAX_OVERFLOW: int = int(os.getenv("DATABASE_MAX_OVERFLOW", "5"))
    DATABASE_POOL_TIMEOUT_SECONDS: int = int(
        os.getenv("DATABASE_POOL_TIMEOUT_SECONDS", "5")
    )
    CELERY_BROKER_URL: str = os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:63790/0")
    CELERY_VISIBILITY_TIMEOUT_SECONDS: int = int(
        os.getenv("CELERY_VISIBILITY_TIMEOUT_SECONDS", "10800")
    )
    WORKFLOW_ATTEMPT_LEASE_SECONDS: int = max(
        15,
        int(os.getenv("WORKFLOW_ATTEMPT_LEASE_SECONDS", "60")),
    )
    # Agent command output arrives as many WebSocket chunks. Keep a bounded
    # diagnostic tail so long-running builds cannot grow a JSON row without
    # limit and make every subsequent chunk progressively more expensive.
    COMMAND_OUTPUT_MAX_CHARS: int = max(
        1024,
        int(os.getenv("COMMAND_OUTPUT_MAX_CHARS", "524288")),
    )
    GITHUB_WEBHOOK_DELIVERY_TTL_SECONDS: int = int(
        os.getenv("GITHUB_WEBHOOK_DELIVERY_TTL_SECONDS", "86400")
    )
    GITHUB_APP_ID: str = os.getenv("GITHUB_APP_ID", "")
    GITHUB_APP_SLUG: str = os.getenv("GITHUB_APP_SLUG", "")
    GITHUB_APP_PRIVATE_KEY: str = os.getenv("GITHUB_APP_PRIVATE_KEY", "")
    GITHUB_APP_WEBHOOK_SECRET: str = os.getenv("GITHUB_APP_WEBHOOK_SECRET", "")
    GITHUB_API_URL: str = os.getenv("GITHUB_API_URL", "https://api.github.com")
    DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY: str = os.getenv(
        "DEPLOYMENT_SNAPSHOT_ENCRYPTION_KEY",
        "",
    )

    # 浏览器访问本系统的公开根地址，用于 SSO 退出后的 redirect。
    APP_PUBLIC_BASE_URL: str = os.getenv("APP_PUBLIC_BASE_URL", "").rstrip("/")

    # SSO 登录鉴权。启用后，浏览器 UI、REST API 与浏览器终端 WS 均需要登录。
    SSO_AUTH_ENABLED: bool = os.getenv("SSO_AUTH_ENABLED", "false").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    SSO_BASE_URL: str = os.getenv("SSO_BASE_URL", "https://sso.aidanrao.top").rstrip("/")
    SSO_CLIENT_ID: str = os.getenv("SSO_CLIENT_ID", "")
    SSO_CLIENT_SECRET: str = os.getenv("SSO_CLIENT_SECRET", "")
    SSO_REDIRECT_URI: str = os.getenv("SSO_REDIRECT_URI", "")
    SSO_ALLOWED_USER_IDS: set[str] = {
        item.strip()
        for item in os.getenv("SSO_ALLOWED_USER_IDS", "").split(",")
        if item.strip()
    }
    SSO_SESSION_SECRET: str = os.getenv("SSO_SESSION_SECRET", "")
    SSO_SESSION_COOKIE_NAME: str = os.getenv("SSO_SESSION_COOKIE_NAME", "devops_sso_session")
    SSO_STATE_COOKIE_NAME: str = os.getenv("SSO_STATE_COOKIE_NAME", "devops_sso_state")
    SSO_SESSION_TTL_SECONDS: int = int(os.getenv("SSO_SESSION_TTL_SECONDS", "43200"))
    SSO_STATE_TTL_SECONDS: int = int(os.getenv("SSO_STATE_TTL_SECONDS", "600"))


settings = Settings()
