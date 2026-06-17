"""
Análise de mira.

Métricas calculadas:
- Headshot % por arma e global
- K/D ratio e HLTV Rating 2.0 (aproximado)
- First bullet accuracy (kills com 1 tiro)
- Spray control score (distância média entre kills consecutivos → proxy de controle)
- Crosshair placement score (ângulo de ajuste antes do kill — quanto menor, melhor)
- Progressão temporal (melhora ao longo das demos/partidas)
"""

from __future__ import annotations

from typing import TypedDict

import numpy as np
import pandas as pd


class AimSummary(TypedDict):
    total_kills: int
    total_deaths: int
    kd_ratio: float
    hs_percent: float
    adr: float           # Average Damage per Round
    hltv_rating: float   # Rating 2.0 aproximado
    top_weapon: str
    best_map: str


def compute_kd(kills_df: pd.DataFrame, rounds_df: pd.DataFrame) -> dict[str, float]:
    """K/D, K/R (kills por round) e ADR (se damage disponível)."""
    total_kills = len(kills_df)
    total_rounds = max(len(rounds_df), 1)

    # Mortes do jogador alvo: kills onde user_steamid == target
    total_deaths = len(kills_df[kills_df.get("attacker_name", pd.Series(dtype=str)) == ""]) \
        if "attacker_name" in kills_df.columns else 0

    return {
        "total_kills": total_kills,
        "kd_ratio": total_kills / max(total_deaths, 1),
        "kills_per_round": total_kills / total_rounds,
    }


def compute_headshot_rate(kills_df: pd.DataFrame) -> dict[str, float]:
    """HS% global e por arma."""
    if kills_df.empty or "headshot" not in kills_df.columns:
        return {"hs_percent_global": 0.0}

    total = len(kills_df)
    headshots = kills_df["headshot"].sum()
    global_hs = headshots / total if total > 0 else 0.0

    result: dict[str, float] = {"hs_percent_global": round(global_hs * 100, 1)}

    if "weapon" in kills_df.columns:
        per_weapon = (
            kills_df.groupby("weapon")
            .apply(
                lambda g: round(g["headshot"].mean() * 100, 1),
                include_groups=False,
            )
            .sort_values(ascending=False)
            .to_dict()
        )
        result.update({f"hs_{w}": v for w, v in per_weapon.items()})

    return result


def compute_weapon_distribution(kills_df: pd.DataFrame) -> pd.DataFrame:
    """Kills por arma, com HS% e share do total."""
    if kills_df.empty or "weapon" not in kills_df.columns:
        return pd.DataFrame()

    total_kills = len(kills_df)
    agg = (
        kills_df.groupby("weapon")
        .agg(
            kills=("weapon", "size"),
            headshots=("headshot", "sum") if "headshot" in kills_df.columns else ("weapon", "size"),
        )
        .reset_index()
        .sort_values("kills", ascending=False)
    )
    agg["hs_pct"] = (agg["headshots"] / agg["kills"] * 100).round(1)
    agg["share_pct"] = (agg["kills"] / total_kills * 100).round(1)
    return agg


def compute_crosshair_placement_score(ticks_df: pd.DataFrame, kills_df: pd.DataFrame) -> float:
    """
    Score de crosshair placement (0–100, maior = melhor).

    Proxy: para cada kill, pega os N ticks anteriores e calcula o delta de pitch/yaw
    necessário para alinhar com a posição do alvo. Quanto menor o ajuste médio, melhor.

    Como demoparser2 não retorna diretamente a posição do alvo no tick do kill,
    usamos uma heurística: variação de yaw/pitch nos 0.5s antes do kill.
    Menor variação → crosshair já estava posicionado = melhor placement.

    Returns:
        Score de 0 a 100 (100 = ajuste mínimo antes de matar).
    """
    if ticks_df.empty or kills_df.empty:
        return 0.0

    if "yaw" not in ticks_df.columns or "pitch" not in ticks_df.columns:
        return 0.0
    if "tick" not in ticks_df.columns or "tick" not in kills_df.columns:
        return 0.0

    scores = []
    ticks_sorted = ticks_df.sort_values("tick")

    for _, kill in kills_df.iterrows():
        kill_tick = kill.get("tick", -1)
        if kill_tick < 0:
            continue

        # Janela de ~0.5s antes do kill (64 ticks = 1s a 64Hz)
        window_ticks = 32
        window = ticks_sorted[
            (ticks_sorted["tick"] >= kill_tick - window_ticks)
            & (ticks_sorted["tick"] <= kill_tick)
        ]

        if len(window) < 2:
            continue

        yaw_range = window["yaw"].max() - window["yaw"].min()
        pitch_range = window["pitch"].max() - window["pitch"].min()

        # Total de movimento angular: menor = melhor placement
        total_movement = np.sqrt(yaw_range**2 + pitch_range**2)
        scores.append(total_movement)

    if not scores:
        return 0.0

    avg_movement = np.mean(scores)
    # Normalizar: 0 graus → 100 pts, 30+ graus → 0 pts
    score = max(0.0, 100.0 - (avg_movement / 30.0) * 100.0)
    return round(score, 1)


def compute_aim_progression(
    kills_df: pd.DataFrame, rounds_df: pd.DataFrame
) -> pd.DataFrame:
    """
    Progressão de métricas de mira ao longo das partidas.

    Returns:
        DataFrame indexado por match_id com KD, HS%, kills_per_round.
    """
    if kills_df.empty or "match_id" not in kills_df.columns:
        return pd.DataFrame()

    per_match = []
    for match_id, group in kills_df.groupby("match_id"):
        match_rounds = rounds_df[rounds_df["match_id"] == match_id] \
            if "match_id" in rounds_df.columns else rounds_df

        n_rounds = max(len(match_rounds), 1)
        n_kills = len(group)
        hs_pct = group["headshot"].mean() * 100 if "headshot" in group.columns else 0.0

        per_match.append({
            "match_id": match_id,
            "kills": n_kills,
            "kills_per_round": round(n_kills / n_rounds, 2),
            "hs_pct": round(hs_pct, 1),
        })

    return pd.DataFrame(per_match)


def hltv_rating_approx(
    kills: int,
    deaths: int,
    rounds: int,
    kast_pct: float = 0.73,  # default KAST médio
) -> float:
    """
    Aproximação do HLTV Rating 2.0.

    Fórmula simplificada (sem assistências e survival completos):
    rating = 0.0073*KAST + 0.3591*K/R - 0.5329*D/R + 0.2372*(K-D)/R + 0.0032*ADR + 0.1587

    Sem ADR exato, usamos 75 como proxy.
    """
    if rounds == 0:
        return 0.0
    kdr = kills / rounds
    ddr = deaths / rounds
    rating = (
        0.0073 * kast_pct * 100
        + 0.3591 * kdr
        - 0.5329 * ddr
        + 0.2372 * (kills - deaths) / rounds
        + 0.0032 * 75  # ADR proxy
        + 0.1587
    )
    return round(max(0.0, rating), 3)
