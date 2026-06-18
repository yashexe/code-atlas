"""Minimal GitHub REST client for PR/review ingestion."""
import httpx

API = "https://api.github.com"


class GitHubError(RuntimeError):
    pass


class GitHubClient:
    def __init__(self, token: str | None = None):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "code-atlas",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.client = httpx.Client(base_url=API, headers=headers, timeout=30)

    def _get(self, path: str, **params) -> httpx.Response:
        resp = self.client.get(path, params=params)
        if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
            raise GitHubError("GitHub API rate limit exhausted")
        if resp.status_code == 404:
            raise GitHubError(f"not found: {path}")
        resp.raise_for_status()
        return resp

    def get_repo(self, full_name: str) -> dict:
        return self._get(f"/repos/{full_name}").json()

    def list_pulls(self, full_name: str, max_prs: int = 300) -> list[dict]:
        out: list[dict] = []
        page = 1
        while len(out) < max_prs:
            batch = self._get(
                f"/repos/{full_name}/pulls",
                state="all", sort="updated", direction="desc",
                per_page=100, page=page,
            ).json()
            if not batch:
                break
            out.extend(batch)
            page += 1
        return out[:max_prs]

    def list_pull_files(self, full_name: str, number: int, max_files: int = 300) -> list[dict]:
        out: list[dict] = []
        page = 1
        while len(out) < max_files:
            batch = self._get(
                f"/repos/{full_name}/pulls/{number}/files", per_page=100, page=page
            ).json()
            if not batch:
                break
            out.extend(batch)
            page += 1
        return out[:max_files]

    def list_reviews(self, full_name: str, number: int) -> list[dict]:
        return self._get(
            f"/repos/{full_name}/pulls/{number}/reviews", per_page=100
        ).json()

    def close(self) -> None:
        self.client.close()
