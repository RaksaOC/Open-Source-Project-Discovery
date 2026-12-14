"""GitHub adapter: the GitHub port on top of V1's paced, retrying client (collect/github_client.py).

The token comes from GITHUB_TOKEN (backend/.env); it is only ever put in the Authorization header.
"""
from __future__ import annotations

import os
from collections.abc import Iterator

from discovery.collect.github_client import GitHubClient


class RestGitHub:
    def __init__(self, client: GitHubClient, contributors_limit: int = 30):
        self.client, self.contributors_limit = client, contributors_limit

    @classmethod
    def from_env(cls, collection: dict, log=print) -> RestGitHub:
        from dotenv import load_dotenv

        from discovery.config import BACKEND
        load_dotenv(BACKEND / ".env")
        token = os.environ.get("GITHUB_TOKEN") or None
        if token is None:
            log("GITHUB_TOKEN is not set: GitHub allows 10 searches and 60 requests an hour without it")
        client = GitHubClient(token, search_gap=collection.get("search_gap_s", 2.1),
                              core_gap=collection.get("core_gap_s", 0.75), log=log)
        return cls(client, collection.get("contributors_limit", 30))

    def count(self, query: str) -> int:
        return self.client.search_count(query)

    def search(self, query: str) -> Iterator[dict]:
        return self.client.search_repositories(query)

    def details(self, full_name: str) -> dict:
        return {"readme": self.client.get_readme(full_name), "languages": self.client.get_languages(full_name),
                "contributors": self.client.get_contributors(full_name, self.contributors_limit)}

    def item(self, full_name: str) -> dict | None:
        r = self.client.get(f"/repos/{full_name}")
        if r.status_code in (404, 451):
            return None
        r.raise_for_status()
        return r.json()

    def quota(self) -> dict:
        return dict(self.client.remaining)
