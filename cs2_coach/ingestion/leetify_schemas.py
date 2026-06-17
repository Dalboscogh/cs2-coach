"""
Schemas Pydantic para respostas da Leetify API + mapeamento para DataFrames existentes.

A API do Leetify retorna dados agregados por partida (não eventos individuais).
O mapeamento para os schemas do cs2-coach é uma aproximação:
- kills_df: 1 row por match (kills/deaths/hs agregados, não individuais)
- rounds_df: inferido do score (sem detalhe por round)
- progression_df: mapeamento direto (match_id, kills, kills_per_round, hs_pct)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import pandas as pd


@dataclass
class LeetifyRatings:
    aim: float = 0.0
    positioning: float = 0.0
    utility: float = 0.0
    overall: float = 0.0

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> LeetifyRatings:
        return cls(
            aim=_float(data, "aim"),
            positioning=_float(data, "positioning"),
            utility=_float(data, "utility"),
            overall=_float(data, "leetpieces"),  # campo pode variar
        )


@dataclass
class LeetifyPlayerMatch:
    """Stats de um jogador em uma partida específica."""

    game_id: str = ""
    map_name: str = ""
    finished_at: str = ""
    data_source: str = ""
    # Resultado
    score_own: int = 0
    score_enemy: int = 0
    outcome: str = ""  # "WIN" | "LOSS" | "TIE"
    # Combat
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    adr: float = 0.0
    hs_percent: float = 0.0
    # Avançadas
    opening_kills: int = 0
    opening_deaths: int = 0
    clutch_wins: int = 0
    clutch_attempts: int = 0
    trade_kills: int = 0
    trade_deaths: int = 0
    flash_assists: int = 0
    enemies_flashed: int = 0
    utility_damage: int = 0
    # Ratings Leetify
    ratings: LeetifyRatings = field(default_factory=LeetifyRatings)
    # Extras
    mvps: int = 0
    kast: float = 0.0
    multi_kills: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_api(cls, match_data: dict, player_steam_id: str) -> LeetifyPlayerMatch:
        """Extrai stats do jogador de dentro de um match da API."""
        # A estrutura pode variar — campos defensivos
        meta = match_data.get("meta", match_data)
        players = match_data.get("playerStats", match_data.get("players", []))

        # Achar o jogador pelo steam_id
        player = _find_player(players, player_steam_id)

        game_id = str(meta.get("gameId", meta.get("id", "")))
        map_name = meta.get("mapName", meta.get("map", ""))
        finished_at = meta.get("finishedAt", meta.get("finished_at", ""))

        # Score
        score_own = _int(player, "ownTeamScore", _int(meta, "scoreOwn"))
        score_enemy = _int(player, "enemyTeamScore", _int(meta, "scoreEnemy"))
        outcome = _outcome(score_own, score_enemy)

        return cls(
            game_id=game_id,
            map_name=_normalize_map(map_name),
            finished_at=finished_at,
            data_source=meta.get("dataSource", ""),
            score_own=score_own,
            score_enemy=score_enemy,
            outcome=outcome,
            kills=_int(player, "kills"),
            deaths=_int(player, "deaths"),
            assists=_int(player, "assists"),
            adr=_float(player, "adr"),
            hs_percent=_float(player, "hsPercent", _float(player, "headshotPercentage")),
            opening_kills=_int(player, "openingKills", _int(player, "firstKills")),
            opening_deaths=_int(player, "openingDeaths", _int(player, "firstDeaths")),
            clutch_wins=_int(player, "clutchWins"),
            clutch_attempts=_int(player, "clutchAttempts", _int(player, "clutchCount")),
            trade_kills=_int(player, "tradeKills"),
            trade_deaths=_int(player, "tradeDeaths"),
            flash_assists=_int(player, "flashAssists"),
            enemies_flashed=_int(player, "enemiesFlashed"),
            utility_damage=_int(player, "utilityDamage"),
            ratings=LeetifyRatings.from_api(player.get("ratings", player.get("leetifyRatings", {}))),
            mvps=_int(player, "mvps"),
            kast=_float(player, "kast"),
        )


@dataclass
class LeetifyProfile:
    """Perfil resumido do jogador."""

    steam_id: str = ""
    name: str = ""
    avatar_url: str = ""
    # Ranks
    premier_rating: int = 0
    competitive_wins: int = 0
    # Ratings Leetify (lifetime)
    ratings: LeetifyRatings = field(default_factory=LeetifyRatings)
    # Lifetime stats
    total_matches: int = 0
    winrate: float = 0.0
    first_match_date: str = ""
    # Raw
    raw: dict = field(default_factory=dict, repr=False)

    @classmethod
    def from_api(cls, data: dict) -> LeetifyProfile:
        meta = data.get("meta", data)
        ratings_raw = data.get("ratings", data.get("leetifyRatings", {}))
        stats = data.get("stats", {})

        return cls(
            steam_id=str(meta.get("steam64Id", meta.get("steamId", ""))),
            name=meta.get("name", meta.get("personaName", "")),
            avatar_url=meta.get("avatarUrl", ""),
            premier_rating=_int(meta, "premierRating", _int(meta, "rank")),
            competitive_wins=_int(stats, "competitiveWins"),
            ratings=LeetifyRatings.from_api(ratings_raw),
            total_matches=_int(stats, "totalMatches", _int(data, "totalMatches")),
            winrate=_float(stats, "winRate", _float(data, "winRate")),
            first_match_date=str(meta.get("firstMatchDate", "")),
            raw=data,
        )


# ── Mapeamento para DataFrames do cs2-coach ────────────────────────

def to_progression_df(matches: list[LeetifyPlayerMatch]) -> pd.DataFrame:
    """
    Mapeia partidas Leetify → schema de progressão existente.
    Colunas: match_id, map_name, kills, deaths, kills_per_round, hs_pct, outcome, finished_at
    """
    if not matches:
        return pd.DataFrame(columns=["match_id", "map_name", "kills", "deaths",
                                      "kills_per_round", "hs_pct", "outcome", "finished_at"])

    rows = []
    for m in matches:
        total_rounds = max(m.score_own + m.score_enemy, 1)
        rows.append({
            "match_id": m.game_id,
            "map_name": m.map_name,
            "kills": m.kills,
            "deaths": m.deaths,
            "kills_per_round": m.kills / total_rounds,
            "hs_pct": m.hs_percent,
            "outcome": m.outcome,
            "finished_at": m.finished_at,
        })

    df = pd.DataFrame(rows)
    return df


def to_ratings_df(matches: list[LeetifyPlayerMatch]) -> pd.DataFrame:
    """
    Ratings Leetify ao longo do tempo.
    Colunas: match_id, map_name, aim, positioning, utility, overall, finished_at
    """
    if not matches:
        return pd.DataFrame(columns=["match_id", "map_name", "aim", "positioning",
                                      "utility", "overall", "finished_at"])

    rows = []
    for m in matches:
        rows.append({
            "match_id": m.game_id,
            "map_name": m.map_name,
            "aim": m.ratings.aim,
            "positioning": m.ratings.positioning,
            "utility": m.ratings.utility,
            "overall": m.ratings.overall,
            "finished_at": m.finished_at,
        })

    return pd.DataFrame(rows)


def to_duels_df(matches: list[LeetifyPlayerMatch]) -> pd.DataFrame:
    """
    Opening duels, clutches e trades ao longo do tempo.
    """
    if not matches:
        return pd.DataFrame()

    rows = []
    for m in matches:
        rows.append({
            "match_id": m.game_id,
            "map_name": m.map_name,
            "opening_kills": m.opening_kills,
            "opening_deaths": m.opening_deaths,
            "clutch_wins": m.clutch_wins,
            "clutch_attempts": m.clutch_attempts,
            "trade_kills": m.trade_kills,
            "trade_deaths": m.trade_deaths,
            "finished_at": m.finished_at,
        })

    return pd.DataFrame(rows)


# ── Helpers ────────────────────────────────────────────────────────

def parse_matches(raw_data: Any, steam64_id: str) -> list[LeetifyPlayerMatch]:
    """Parseia resposta da API de matches em lista de LeetifyPlayerMatch."""
    matches_list = raw_data if isinstance(raw_data, list) else raw_data.get("matches", [])
    result = []
    for m in matches_list:
        try:
            result.append(LeetifyPlayerMatch.from_api(m, steam64_id))
        except (KeyError, TypeError):
            continue
    return result


def _find_player(players: list | dict, steam_id: str) -> dict:
    """Acha o jogador na lista de players pelo steam_id."""
    if isinstance(players, dict):
        return players
    for p in players:
        pid = str(p.get("steam64Id", p.get("steamId", p.get("steam_id", ""))))
        if pid == steam_id:
            return p
    # Fallback: se não achar, retorna o primeiro ou dict vazio
    return players[0] if players else {}


def _normalize_map(name: str) -> str:
    """Normaliza nome do mapa (ex: 'Mirage' → 'de_mirage')."""
    if not name:
        return ""
    lower = name.lower().strip()
    if lower.startswith("de_"):
        return lower
    map_lookup = {
        "dust2": "de_dust2", "mirage": "de_mirage", "inferno": "de_inferno",
        "nuke": "de_nuke", "ancient": "de_ancient", "anubis": "de_anubis",
        "vertigo": "de_vertigo", "overpass": "de_overpass", "train": "de_train",
    }
    return map_lookup.get(lower, f"de_{lower}")


def _int(d: dict, *keys: str, default: int = 0) -> int:
    for k in keys:
        if isinstance(k, int):
            return k
        v = d.get(k)
        if v is not None:
            try:
                return int(v)
            except (ValueError, TypeError):
                continue
    return default


def _float(d: dict, *keys: str, default: float = 0.0) -> float:
    for k in keys:
        if isinstance(k, float):
            return k
        v = d.get(k)
        if v is not None:
            try:
                return float(v)
            except (ValueError, TypeError):
                continue
    return default


def _outcome(own: int, enemy: int) -> str:
    if own > enemy:
        return "WIN"
    elif own < enemy:
        return "LOSS"
    return "TIE"
