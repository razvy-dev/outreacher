import logging
import time
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

TASK_POLL_INTERVAL_SECONDS = 0.1
TASK_WAIT_SECONDS = 15.0


class SearchUnavailableError(Exception):
    """Meilisearch could not be reached or rejected a request."""


class MeilisearchClient:
    """Minimal Meilisearch REST client built on httpx (no extra dependency)."""

    def __init__(self, base_url: str, api_key: str | None, timeout: float) -> None:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"), headers=headers, timeout=timeout
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, str] | None = None,
        ok_statuses: tuple[int, ...] = (),
    ) -> Any:
        try:
            response = self._http.request(method, path, json=json, params=params)
        except httpx.HTTPError as error:
            raise SearchUnavailableError(str(error)) from error
        if response.status_code in ok_statuses:
            return None
        if response.is_error:
            raise SearchUnavailableError(
                f"{method} {path} -> {response.status_code}: {response.text[:300]}"
            )
        return response.json() if response.content else None

    def wait_for_task(self, task: dict[str, Any] | None) -> None:
        if not task or "taskUid" not in task:
            return
        deadline = time.monotonic() + TASK_WAIT_SECONDS
        while time.monotonic() < deadline:
            info = self._request("GET", f"/tasks/{task['taskUid']}")
            status = info["status"]
            if status == "succeeded":
                return
            if status in ("failed", "canceled"):
                raise SearchUnavailableError(
                    f"task {task['taskUid']} {status}: {info.get('error')}"
                )
            time.sleep(TASK_POLL_INTERVAL_SECONDS)
        raise SearchUnavailableError(f"task {task['taskUid']} timed out")

    def ensure_index(self, uid: str, *, searchable: list[str]) -> None:
        # 409 means the index already exists (idempotent create).
        self._request(
            "POST",
            "/indexes",
            json={"uid": uid, "primaryKey": "id"},
            ok_statuses=(409,),
        )
        task = self._request(
            "PATCH",
            f"/indexes/{uid}/settings",
            json={
                "searchableAttributes": searchable,
                "filterableAttributes": ["organization_id"],
            },
        )
        self.wait_for_task(task)

    def replace_documents(
        self, uid: str, documents: list[dict[str, Any]], *, wait: bool = False
    ) -> None:
        task = self._request(
            "POST",
            f"/indexes/{uid}/documents",
            json=documents,
            params={"primaryKey": "id"},
        )
        if wait:
            self.wait_for_task(task)

    def delete_document(self, uid: str, document_id: str) -> None:
        self._request(
            "DELETE", f"/indexes/{uid}/documents/{document_id}", ok_statuses=(404,)
        )

    def delete_by_filter(self, uid: str, filter_expression: str) -> None:
        task = self._request(
            "POST",
            f"/indexes/{uid}/documents/delete",
            json={"filter": filter_expression},
            ok_statuses=(404,),
        )
        self.wait_for_task(task)

    def search_ids(
        self, uid: str, query: str, *, organization_id: str, limit: int
    ) -> list[str]:
        result = self._request(
            "POST",
            f"/indexes/{uid}/search",
            json={
                "q": query,
                "filter": f'organization_id = "{organization_id}"',
                "limit": limit,
                "attributesToRetrieve": ["id"],
            },
        )
        return [hit["id"] for hit in result["hits"]]


_client: MeilisearchClient | None = None


def get_search_client() -> MeilisearchClient:
    global _client
    if _client is None:
        api_key = (
            settings.MEILISEARCH_API_KEY.get_secret_value()
            if settings.MEILISEARCH_API_KEY
            else None
        )
        _client = MeilisearchClient(
            settings.MEILISEARCH_URL,
            api_key,
            settings.MEILISEARCH_TIMEOUT_SECONDS,
        )
    return _client
