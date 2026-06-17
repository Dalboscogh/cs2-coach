"""
Leetify API client — busca perfil, partidas e stats detalhadas.

API pública: https://api-public.cs-prod.leetify.com
Autenticação: Bearer token (gerar em https://leetify.com/app/developer)
Rate limit: ~1 req/s recomendado.

O jogador precisa ter conta no Leetify para os dados existirem.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

LEETIFY_API_BASE = "https://api-public.cs-prod.leetify.com"

# Cache TTL padrão
PROFILE_TTL = timedelta(hours=1)
MATCHES_TTL = timedelta(minutes=30)


class LeetifyClient:
    def __init__(self, api_key: str, cache_dir: Path | None = None) -> None:
        self.api_key = api_key
        self.cache_dir = cache_dir
        self._client = httpx.Client(
            timeout=30,
            headers={"Authorization": f"Bearer {api_key}"},
        )
        self._last_request: float = 0

    def _rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)
        self._last_request = time.monotonic()

    def _get(self, endpoint: str, params: dict[str, Any] | None = None) -> dict:
        self._rate_limit()
        resp = self._client.get(f"{LEETIFY_API_BASE}{endpoint}", params=params or {})
        resp.raise_for_status()
        return resp.json()

    # ── Cache helpers ──────────────────────────────────────────────

    def _cache_path(self, key: str) -> Path | None:
        if not self.cache_dir:
            return None
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        return self.cache_dir / f"{key}.json"

    def _read_cache(self, key: str, ttl: timedelta) -> dict | None:
        path = self._cache_path(key)
        if not path or not path.exists():
            return None
        try:
            data = json.loads(path.read_text())
            cached_at = datetime.fromisoformat(data.get("_cached_at", ""))
            if datetime.now() - cached_at < ttl:
                return data.get("payload")
        except (json.JSONDecodeError, ValueError):
            pass
        return None

    def _write_cache(self, key: str, payload: Any) -> None:
        path = self._cache_path(key)
        if not path:
            return
        data = {"_cached_at": datetime.now().isoformat(), "payload": payload}
        path.write_text(json.dumps(data, indent=2, default=str))

    # ── API endpoints ──────────────────────────────────────────────

    def get_profile(self, steam64_id: str, *, force: bool = False) -> dict:
        """
        Perfil completo: ranks, ratings, lifetime stats, partidas recentes.
        GET /v3/profile?steam64_id={id}
        """
        cache_key = f"profile_{steam64_id}"
        if not force:
            cached = self._read_cache(cache_key, PROFILE_TTL)
            if cached is not None:
                return cached

        data = self._get("/v3/profile", {"steam64_id": steam64_id})
        self._write_cache(cache_key, data)
        return data

    def get_matches(self, steam64_id: str, *, force: bool = False) -> list[dict]:
        """
        Histórico de partidas com stats por jogador.
        GET /v3/profile/matches?steam64_id={id}
        """
        cache_key = f"matches_{steam64_id}"
        if not force:
            cached = self._read_cache(cache_key, MATCHES_TTL)
            if cached is not None:
                return cached

        data = self._get("/v3/profile/matches", {"steam64_id": steam64_id})
        self._write_cache(cache_key, data)
        return data

    def get_match_detail(self, game_id: str, *, force: bool = False) -> dict:
        """
        Detalhes completos de uma partida específica.
        GET /v2/matches/{gameId}
        """
        cache_key = f"match_{game_id}"
        if not force:
            cached = self._read_cache(cache_key, timedelta(days=30))
            if cached is not None:
                return cached

        data = self._get(f"/v2/matches/{game_id}")
        self._write_cache(cache_key, data)
        return data

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> LeetifyClient:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()
