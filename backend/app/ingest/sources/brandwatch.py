"""Brandwatch API client and mention normalizer."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Iterator

import logging
import math
import httpx
from dateutil import parser as dateparser

from app.ingest.threads import thread_fields_from_raw

BASE_URL = "https://api.brandwatch.com"
_KEYCLOAK_TOKEN_URL = "https://signin.brandwatch.com/auth/realms/bwone/protocol/openid-connect/token"
logger = logging.getLogger(__name__)


def login_with_password(email: str, password: str) -> str:
    """Exchange Brandwatch email+password for a bearer token via Keycloak ROPC.

    Raises httpx.HTTPStatusError on bad credentials (401) or network errors.
    Returns the access_token string.
    """
    # Brandwatch OAuth: username/grant_type/client_id as URL params, password in body.
    resp = httpx.post(
        f"{BASE_URL}/oauth/token",
        params={
            "username": email,
            "grant_type": "api-password",
            "client_id": "brandwatch-api-client",
        },
        data={"password": password},
        timeout=15,
    )
    if not resp.is_success:
        logger.warning("BW OAuth failed: status=%s body=%s", resp.status_code, resp.text[:500])
    resp.raise_for_status()
    return resp.json()["access_token"]

_SENTIMENT_MAP: dict[str, float] = {
    "positive": 0.5,
    "negative": -0.5,
    "neutral": 0.0,
}

# Brandwatch spreads the same metric over generic and platform-specific keys;
# the first positive value wins, so a generic 0 does not hide a platform count.
_REACH_KEYS = ("reachEstimate", "impressions", "linkedinImpressions", "tiktokReach")
_FOLLOWER_KEYS = (
    "twitterFollowers", "instagramFollowerCount", "blueskyFollowers",
    "sinaWeiboFollowers", "potentialAudience",
)
_LIKE_KEYS = (
    "likes", "facebookLikes", "instagramLikeCount", "twitterLikeCount", "blueskyLikes",
    "youtubeLikes", "linkedinLikes", "tiktokLikes", "threadsLikes",
)
_COMMENT_KEYS = (
    "comments", "facebookComments", "instagramCommentCount", "redditComments",
    "twitterReplyCount", "youtubeComments", "linkedinComments", "tiktokComments",
)
_SHARE_KEYS = (
    "shares", "facebookShares", "socialShares", "twitterRetweets", "blueskyReposts",
    "linkedinShares", "tiktokShares", "threadsReposts", "threadsShares",
)
_VIEW_KEYS = (
    "views", "viewership", "youtubeViews", "tiktokViews", "threadsViews",
    "linkedinVideoViews", "resourceViews",
)


def _as_int(value) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number):
        return None
    return int(number)


def _first_positive(raw: dict, keys: tuple[str, ...]) -> int | None:
    found: int | None = None
    for key in keys:
        n = _as_int(raw.get(key))
        if n is None:
            continue
        if n > 0:
            return n
        found = n
    return found


_TWITTER_EPOCH_MS = 1288834974657  # 2010-11-04T01:42:54.657Z: the "snowflake" id embeds the time since this instant


def published_from_twitter_guid(guid) -> datetime | None:
    """Publication time (naive UTC) of a tweet, decoded from its id (Brandwatch `guid` on twitter pages).

    A tweet id is a snowflake: the bits above the lowest 22 are the milliseconds since the Twitter epoch.
    Returns None for anything that is not a plausible tweet id (never invents a date)."""
    if isinstance(guid, bool) or not isinstance(guid, (str, int)):
        return None
    text = str(guid).strip()
    if not re.fullmatch(r"\d{17,19}", text):
        return None
    published = datetime(1970, 1, 1) + timedelta(milliseconds=(int(text) >> 22) + _TWITTER_EPOCH_MS)
    if published > datetime.now(UTC).replace(tzinfo=None) + timedelta(days=1):
        return None
    return published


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
    if published_at is None and raw.get("pageType") == "twitter":
        # X mentions from some Brandwatch sources come without `date` (`added` is the capture time, days later):
        # the tweet id carries the exact publication time.
        published_at = published_from_twitter_guid(raw.get("guid"))

    return {
        "external_id": str(raw["resourceId"]) if raw.get("resourceId") is not None else None,
        "text": text,
        "published_at": published_at,
        "channel": raw.get("pageTypeName"),
        "author_handle": raw.get("author"),
        "author_name": raw.get("fullname"),
        "author_followers": _first_positive(raw, _FOLLOWER_KEYS),
        "sentiment": sentiment,
        "domain": raw.get("domain"),
        "country": raw.get("country"),
        "gender": raw.get("gender"),
        "reach": _first_positive(raw, _REACH_KEYS),
        "likes": _first_positive(raw, _LIKE_KEYS),
        "comments": _first_positive(raw, _COMMENT_KEYS),
        "shares": _first_positive(raw, _SHARE_KEYS),
        "views": _first_positive(raw, _VIEW_KEYS),
        "url": raw.get("url"),
        "language": raw.get("language"),
        # post vs reply and the thread it belongs to (threadEntryType/threadId/threadURL/threadAuthor)
        **thread_fields_from_raw(raw),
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
        # Try /queries/summary first (newer BW API), fall back to /queries.
        for path in (
            f"{BASE_URL}/projects/{bw_project_id}/queries/summary",
            f"{BASE_URL}/projects/{bw_project_id}/queries",
        ):
            resp = self._client.get(path)
            if resp.is_success:
                return resp.json().get("results", resp.json())
        resp.raise_for_status()
        return []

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
