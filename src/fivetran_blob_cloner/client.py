from __future__ import annotations

from typing import Any

import requests
from requests.auth import HTTPBasicAuth

from .exceptions import FivetranCloneError


class FivetranClient:
    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = "https://api.fivetran.com/v1",
        timeout_seconds: int = 60,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.auth = HTTPBasicAuth(api_key, api_secret)
        self.headers = {
            "Accept": "application/json;version=2",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        try:
            response = requests.request(
                method=method,
                url=url,
                auth=self.auth,
                headers=self.headers,
                timeout=self.timeout_seconds,
                **kwargs,
            )
        except requests.RequestException as exc:
            raise FivetranCloneError(f"HTTP request failed: {exc}") from exc

        if not response.ok:
            detail = response.text
            try:
                detail_json = response.json()
                detail = str(detail_json)
            except ValueError:
                pass
            raise FivetranCloneError(
                f"Fivetran API error {response.status_code} for {method} {path}: {detail}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise FivetranCloneError(f"Fivetran returned non-JSON response: {response.text}") from exc

    def get_connection(self, connection_id: str) -> dict[str, Any]:
        return self._request("GET", f"/connections/{connection_id}")["data"]

    def create_connection(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/connections", json=payload)["data"]

    def run_setup_tests(self, connection_id: str) -> dict[str, Any]:
        return self._request("POST", f"/connections/{connection_id}/test", json={})["data"]
