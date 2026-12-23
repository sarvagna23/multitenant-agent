import os

# Local dev values only. Real deployments read these from the environment.
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://app_user:app_dev_pw@localhost:5434/tenantdb"
)
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-only-secret-change-me-32-bytes-min")
JWT_ALGORITHM = "HS256"
TOKEN_TTL_SECONDS = 3600