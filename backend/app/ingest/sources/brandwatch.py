"""Brandwatch API client and mention normalizer."""

from __future__ import annotations

from datetime import date, datetime
from typing import Iterator

import httpx
from dateutil import parser as dateparser

BASE_URL = "https://api.brandwatch.com"


def login_with_password(email: str, password: str) -> str:
    """Exchange Brandwatch email+password for a bearer token.

    Raises httpx.HTTPStatusError on bad credentials (401) or network errors.
    Returns the access_token string.
    """
    # Brandwatch OAuth requires credentials as URL query params (their API design).
    resp = httpx.post(
        f"{BASE_URL}/oauth/token",
        params={
            "username": email,
            "password": password,
            "grant_type": "api-password",
            "client_id": "brandwatch.vizia",
        },
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]

_SENTIMENT_MAP: dict[str, float] = {
    "positive": 0.5,
    "negative": -0.5,
    "neutral": 0.0,
}


def normalize_bw_mention(raw: dict) -> dict:
    """Convert a raw Brandwatch mention dict into canonical FIELD_TYPES fields.

    Returns a dict with all canonical fields (None if absent) plus raw=raw.
    Never raises KeyError.
    """
    snippet = raw.get("snippet") or ""
    title = raw.get("title") or ""
    text = snippet if snippet else (title if title else None)

    sentiment_str = raw.get("sentiment")
    sentiment = _SENTIMENT_MAP.get(sentiment_str) if sentiment_str else None

    raw_date = raw.get("date")
    published_at: datetime | None = None
    if raw_date:
        try:
            published_at = dateparser.parse(raw_date)
            if published_at is not None and published_at.tzinfo is not None:
                published_at = published_at.replace(tzinfo=None)
        except Exception:  # noqa: BLE001
            published_at = None

    return {
        "external_id": str(raw["resourceId"]) if raw.get("resourceId") is not None else None,
        "text": text,
        "published_at": published_at,
        "channel": raw.get("pageTypeName"),
        "author_handle": raw.get("author"),
        "author_name": raw.get("fullname"),
        "author_followers": raw.get("twitterFollowers"),
        "sentiment": sentiment,
        "domain": raw.get("domain"),
        "country": raw.get("country"),
        "gender": raw.get("gender"),
        "reach": raw.get("impressions"),
        "url": raw.get("url"),
        "language": raw.get("language"),
        "raw": raw,
    }


class BrandwatchClient:
    """Sync HTTP client for the Brandwatch API."""

    def __init__(self, token: str) -> None:
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {token}"},
            timeout=60.0,
        )

    def list_projects(self) -> list[dict]:
        resp = self._client.get(f"{BASE_URL}/projects")
        resp.raise_for_status()
        return resp.json().get("results", resp.json())

    def list_queries(self, bw_project_id: int) -> list[dict]:
        resp = self._client.get(f"{BASE_URL}/projects/{bw_project_id}/data/queries")
        resp.raise_for_status()
        return resp.json().get("results", resp.json())

    def fetch_mentions(
        self,
        bw_project_id: int,
        query_id: int,
        start_date: date,
        end_date: date,
    ) -> Iterator[dict]:
        """Yield all mentions across paginated BW responses."""
        params: dict = {
            "queryId": query_id,
            "startDate": start_date.isoformat(),
            "endDate": end_date.isoformat(),
            "pageSize": 5000,
        }
        while True:
            resp = self._client.get(
                f"{BASE_URL}/projects/{bw_project_id}/data/mentions",
                params=params,
            )
            resp.raise_for_status()
            data = resp.json()
            for mention in data.get("results", []):
                yield mention
            next_cursor = data.get("nextCursor")
            if not next_cursor:
                break
            params = {**params, "cursor": next_cursor}

    def close(self) -> None:
        self._client.close()


class FakeBrandwatchClient:
    """In-memory stub for tests — same interface as BrandwatchClient."""

    def __init__(self, mentions: list[dict]) -> None:
        self._mentions = mentions

    def list_projects(self) -> list[dict]:
        return [{"id": 1, "name": "Fake Project"}]

    def list_queries(self, bw_project_id: int) -> list[dict]:
        return [{"id": 1, "name": "Fake Query"}]

    def fetch_mentions(
        self,
        bw_project_id: int,
        query_id: int,
        start_date: date,
        end_date: date,
    ) -> Iterator[dict]:
        yield from self._mentions

    def close(self) -> None:
        pass
