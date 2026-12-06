"""Purga de caché en Cloudflare por URL (CdnPort). Token con permiso solo de "Cache Purge"."""

from __future__ import annotations

from collections.abc import Sequence

import httpx


class CdnCloudflare:
    def __init__(self, token: str, zona_id: str, timeout_s: float = 5.0) -> None:
        self._http = httpx.Client(
            base_url="https://api.cloudflare.com/client/v4",
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout_s,
        )
        self.zona_id = zona_id

    def purgar(self, urls: Sequence[str]) -> None:
        for i in range(0, len(urls), 30):  # límite de la API por solicitud
            self._http.post(
                f"/zones/{self.zona_id}/purge_cache", json={"files": list(urls[i : i + 30])}
            ).raise_for_status()
