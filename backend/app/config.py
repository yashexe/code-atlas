import os

from dotenv import load_dotenv

# Load .env from the backend dir or repo root, if present.
load_dotenv()
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))


class Settings:
    def __init__(self) -> None:
        self.database_url = os.getenv(
            "DATABASE_URL", "postgresql+psycopg2://atlas:atlas@localhost:5433/atlas"
        )
        self.github_token = os.getenv("GITHUB_TOKEN", "") or None
        self.auth_mode = os.getenv("AUTH_MODE", "dev")
        self.github_client_id = os.getenv("GITHUB_CLIENT_ID", "")
        self.github_client_secret = os.getenv("GITHUB_CLIENT_SECRET", "")
        self.jwt_secret = os.getenv("JWT_SECRET", "change-me-in-production")
        self.frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
        self.clone_dir = os.getenv("CLONE_DIR", "/tmp/code-atlas/repos")
        self.max_commits = int(os.getenv("MAX_COMMITS", "5000"))
        self.max_prs = int(os.getenv("MAX_PRS", "300"))
        self.refresh_interval_min = int(os.getenv("REFRESH_INTERVAL_MIN", "30"))


settings = Settings()
