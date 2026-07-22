"""Minimal TikHub API client (https://tikhub.io)."""

from __future__ import annotations

import httpx


class TikHubError(RuntimeError):
    pass


class TikHub:
    def __init__(self, api_key: str, base_url: str = "https://api.tikhub.io", timeout: int = 60):
        if not api_key:
            raise TikHubError(
                "TikHub API Key is not set. Get a free key at https://tikhub.io "
                "and set TIKHUB_API_KEY (env var or .env), or pass --key."
            )
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @property
    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": "video-downloader-skill/1.0",
        }

    def get(self, path: str, params: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            r = client.get(f"{self.base_url}{path}", params=params or {}, headers=self._headers)
        return self._handle(r)

    def post(self, path: str, json: dict | None = None) -> dict:
        with httpx.Client(timeout=self.timeout) as client:
            r = client.post(f"{self.base_url}{path}", json=json or {}, headers={**self._headers, "Content-Type": "application/json"})
        return self._handle(r)

    @staticmethod
    def _handle(r: httpx.Response) -> dict:
        if r.status_code == 401:
            raise TikHubError("TikHub rejected the API key (401). Check TIKHUB_API_KEY.")
        if r.status_code >= 400:
            raise TikHubError(f"TikHub request failed ({r.status_code}): {r.text[:200]}")
        try:
            data = r.json()
        except Exception as exc:  # noqa: BLE001
            raise TikHubError(f"TikHub returned non-JSON response: {exc}")
        if data.get("code") not in (200, 0, None):
            raise TikHubError(f"TikHub error code {data.get('code')}: {data.get('message')}")
        return data
