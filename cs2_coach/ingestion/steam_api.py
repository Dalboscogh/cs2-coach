"""
Steam API — busca histórico de partidas e estatísticas do perfil.

Documentação: https://developer.valvesoftware.com/wiki/Steam_Web_API
Para CS2, usamos o endpoint GetUserStatsForGame (appid=730).

IMPORTANTE: A Steam API não fornece demos automaticamente.
Para baixar demos, use o método auxiliar que abre o CS2/console
ou integre com serviços terceiros (FACEIT, Leetify, etc).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

CS2_APP_ID = 730
STEAM_API_BASE = "https://api.steampowered.com"


class SteamClient:
    def __init__(self, api_key: str, steam_id: str) -> None:
        self.api_key = api_key
        self.steam_id = steam_id
        self._client = httpx.Client(timeout=30)

    def _get(self, endpoint: str, params: dict[str, Any] = {}) -> dict:
        params = {"key": self.api_key, **params}
        resp = self._client.get(f"{STEAM_API_BASE}/{endpoint}", params=params)
        resp.raise_for_status()
        return resp.json()

    def get_player_summary(self) -> dict:
        """Dados básicos do perfil Steam."""
        data = self._get(
            "ISteamUser/GetPlayerSummaries/v2",
            {"steamids": self.steam_id},
        )
        players = data.get("response", {}).get("players", [])
        return players[0] if players else {}

    def get_cs2_stats(self) -> dict[str, int | float]:
        """
        Estatísticas globais do CS2 (kills totais, wins, accuracy, etc).
        Retorna um dict plano: {"total_kills": 12345, "total_headshots": 4567, ...}
        """
        data = self._get(
            "ISteamUserStats/GetUserStatsForGame/v2",
            {"steamid": self.steam_id, "appid": CS2_APP_ID},
        )
        stats_raw = data.get("playerstats", {}).get("stats", [])
        return {s["name"]: s["value"] for s in stats_raw}

    def get_cs2_achievements(self) -> list[dict]:
        """Achievements desbloqueados no CS2."""
        data = self._get(
            "ISteamUserStats/GetPlayerAchievements/v1",
            {"steamid": self.steam_id, "appid": CS2_APP_ID},
        )
        return data.get("playerstats", {}).get("achievements", [])

    def get_recent_matches(self, count: int = 20) -> list[dict]:
        """
        Partidas recentes via GetRecentlyPlayedGames (genérico).
        Nota: CS2 não expõe match history diretamente via Steam API pública.
        Para histórico detalhado de partidas use Leetify/FACEIT/demos locais.
        """
        data = self._get(
            "IPlayerService/GetRecentlyPlayedGames/v1",
            {"steamid": self.steam_id, "count": count},
        )
        games = data.get("response", {}).get("games", [])
        return [g for g in games if g.get("appid") == CS2_APP_ID]

    def save_stats_snapshot(self, output_path: Path) -> dict:
        """Salva snapshot de stats em JSON (para histórico de progressão)."""
        stats = self.get_cs2_stats()
        summary = self.get_player_summary()
        snapshot = {
            "steam_id": self.steam_id,
            "profile": summary,
            "stats": stats,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(snapshot, indent=2))
        return snapshot

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "SteamClient":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


# Subset de stats relevantes para análise de mira e performance
RELEVANT_STATS = {
    # Kills e mortes
    "total_kills": "Kills totais",
    "total_deaths": "Mortes totais",
    "total_headshot_kills": "Headshots",
    "total_kills_against_zoomed_sniper": "Kills vs AWP",
    # Armas específicas (AK/M4/AWP)
    "total_kills_ak47": "Kills AK-47",
    "total_kills_m4a1": "Kills M4A1",
    "total_kills_awp": "Kills AWP",
    "total_kills_deagle": "Kills Desert Eagle",
    # Granadas
    "total_kills_hegrenade": "HE kills",
    "total_damage_done": "Damage total",
    # Rounds e vitórias
    "total_wins": "Vitórias",
    "total_rounds_played": "Rounds jogados",
    "total_matches_played": "Partidas",
    "total_matches_won": "Partidas ganhas",
    # MVPs e plantas
    "total_mvps": "MVPs",
    "total_planted_bombs": "Bombas plantadas",
    "total_defused_bombs": "Bombas defusadas",
}
