"""
Métricas de análise específicas do Leetify.

Analisa dados que o Leetify fornece e demos não: aim/positioning/utility ratings,
opening duels, clutches, trades, e gera conselhos de melhoria.
"""

from __future__ import annotations

import pandas as pd

from cs2_coach.ingestion.leetify_schemas import (
    LeetifyPlayerMatch,
    LeetifyProfile,
    to_progression_df,
    to_ratings_df,
    to_duels_df,
)


def analyze_rating_progression(matches: list[LeetifyPlayerMatch]) -> pd.DataFrame:
    """Ratings Leetify ao longo do tempo com médias móveis."""
    df = to_ratings_df(matches)
    if df.empty:
        return df
    # Ordenar por data
    df = df.sort_values("finished_at").reset_index(drop=True)
    # Médias móveis de 5 partidas
    for col in ("aim", "positioning", "utility", "overall"):
        df[f"{col}_ma5"] = df[col].rolling(5, min_periods=1).mean()
    return df


def identify_weaknesses(
    profile: LeetifyProfile,
    matches: list[LeetifyPlayerMatch] | None = None,
) -> list[dict[str, str]]:
    """
    Identifica pontos fracos comparando aim vs positioning vs utility.
    Retorna lista de {'area': str, 'rating': float, 'severity': str, 'tip': str}.
    """
    ratings = {
        "aim": profile.ratings.aim,
        "positioning": profile.ratings.positioning,
        "utility": profile.ratings.utility,
    }

    avg = sum(ratings.values()) / max(len(ratings), 1)
    weaknesses = []

    for area, rating in sorted(ratings.items(), key=lambda x: x[1]):
        if rating < avg - 5 or rating < 40:
            severity = "critica" if rating < 30 else "moderada" if rating < 50 else "leve"
            tip = _tip_for_area(area, rating, matches)
            weaknesses.append({
                "area": area,
                "rating": rating,
                "severity": severity,
                "tip": tip,
            })

    return weaknesses


def compute_opening_duel_stats(matches: list[LeetifyPlayerMatch]) -> dict:
    """Estatísticas de duelos iniciais (opening kills/deaths)."""
    if not matches:
        return {}

    total_ok = sum(m.opening_kills for m in matches)
    total_od = sum(m.opening_deaths for m in matches)
    total_duels = total_ok + total_od

    return {
        "opening_kills": total_ok,
        "opening_deaths": total_od,
        "total_duels": total_duels,
        "win_rate": total_ok / max(total_duels, 1) * 100,
        "per_match_avg": total_ok / max(len(matches), 1),
    }


def compute_clutch_stats(matches: list[LeetifyPlayerMatch]) -> dict:
    """Estatísticas de clutch (1vN)."""
    if not matches:
        return {}

    total_wins = sum(m.clutch_wins for m in matches)
    total_attempts = sum(m.clutch_attempts for m in matches)

    return {
        "clutch_wins": total_wins,
        "clutch_attempts": total_attempts,
        "success_rate": total_wins / max(total_attempts, 1) * 100,
        "per_match_avg": total_wins / max(len(matches), 1),
    }


def compute_trade_efficiency(matches: list[LeetifyPlayerMatch]) -> dict:
    """Trade kill/death ratio."""
    if not matches:
        return {}

    total_tk = sum(m.trade_kills for m in matches)
    total_td = sum(m.trade_deaths for m in matches)

    return {
        "trade_kills": total_tk,
        "trade_deaths": total_td,
        "trade_ratio": total_tk / max(total_td, 1),
    }


def compute_utility_stats(matches: list[LeetifyPlayerMatch]) -> dict:
    """Estatísticas de utilidade (flashes, damage)."""
    if not matches:
        return {}

    n = len(matches)
    return {
        "flash_assists_total": sum(m.flash_assists for m in matches),
        "flash_assists_avg": sum(m.flash_assists for m in matches) / n,
        "enemies_flashed_total": sum(m.enemies_flashed for m in matches),
        "enemies_flashed_avg": sum(m.enemies_flashed for m in matches) / n,
        "utility_damage_total": sum(m.utility_damage for m in matches),
        "utility_damage_avg": sum(m.utility_damage for m in matches) / n,
    }


def compute_performance_summary(matches: list[LeetifyPlayerMatch]) -> dict:
    """Resumo geral de performance."""
    if not matches:
        return {}

    n = len(matches)
    total_k = sum(m.kills for m in matches)
    total_d = sum(m.deaths for m in matches)
    wins = sum(1 for m in matches if m.outcome == "WIN")

    return {
        "matches_played": n,
        "total_kills": total_k,
        "total_deaths": total_d,
        "kd_ratio": total_k / max(total_d, 1),
        "avg_kills": total_k / n,
        "avg_deaths": total_d / n,
        "avg_adr": sum(m.adr for m in matches) / n,
        "avg_hs_pct": sum(m.hs_percent for m in matches) / n,
        "win_rate": wins / n * 100,
        "wins": wins,
        "losses": sum(1 for m in matches if m.outcome == "LOSS"),
        "avg_aim_rating": sum(m.ratings.aim for m in matches) / n,
        "avg_positioning_rating": sum(m.ratings.positioning for m in matches) / n,
        "avg_utility_rating": sum(m.ratings.utility for m in matches) / n,
    }


def detect_trend(matches: list[LeetifyPlayerMatch], window: int = 5) -> str:
    """
    Detecta tendência comparando últimas N partidas vs anteriores.
    Retorna 'improving', 'stable' ou 'declining'.
    """
    if len(matches) < window * 2:
        return "stable"

    sorted_matches = sorted(matches, key=lambda m: m.finished_at)
    recent = sorted_matches[-window:]
    previous = sorted_matches[-(window * 2):-window]

    recent_kpr = sum(m.kills for m in recent) / sum(
        max(m.score_own + m.score_enemy, 1) for m in recent
    )
    prev_kpr = sum(m.kills for m in previous) / sum(
        max(m.score_own + m.score_enemy, 1) for m in previous
    )

    diff = recent_kpr - prev_kpr
    if diff > 0.05:
        return "improving"
    elif diff < -0.05:
        return "declining"
    return "stable"


def generate_improvement_tips(
    profile: LeetifyProfile,
    matches: list[LeetifyPlayerMatch],
) -> list[str]:
    """Gera conselhos personalizados baseados nos dados."""
    tips = []

    # Fraquezas por rating
    weaknesses = identify_weaknesses(profile, matches)
    for w in weaknesses:
        tips.append(w["tip"])

    # Opening duels
    duels = compute_opening_duel_stats(matches)
    if duels.get("win_rate", 50) < 45:
        tips.append(
            f"Seu win rate em duelos iniciais esta em {duels['win_rate']:.0f}%. "
            "Treine pre-aim e posicionamento de crosshair nos pontos de contato comuns."
        )

    # Clutches
    clutches = compute_clutch_stats(matches)
    if clutches.get("success_rate", 0) > 0 and clutches["success_rate"] < 20:
        tips.append(
            "Taxa de clutch baixa. Foque em: isolar duelos 1v1, usar utility pra ganhar tempo, "
            "e nao forcar fights desnecessarios."
        )

    # Trend
    trend = detect_trend(matches)
    if trend == "declining":
        tips.append(
            "Tendencia de queda nas ultimas partidas. Considere: pausar, revisar demos, "
            "ou focar em aim training antes de voltar a competitivo."
        )
    elif trend == "improving":
        tips.append("Voce esta em tendencia de melhora! Mantenha a consistencia.")

    # ADR
    summary = compute_performance_summary(matches)
    if summary.get("avg_adr", 0) < 70:
        tips.append(
            f"ADR medio de {summary['avg_adr']:.0f} esta abaixo do ideal (70+). "
            "Foque em posicionamentos que garantem ao menos 1 trade por round."
        )

    return tips if tips else ["Performance solida! Continue treinando consistencia."]


def _tip_for_area(area: str, rating: float, matches: list | None) -> str:
    tips = {
        "aim": (
            f"Aim rating em {rating:.0f}. Priorize: aim training diario (15-20min), "
            "pratique spray control com AK/M4, e treine pre-aim em workshop maps."
        ),
        "positioning": (
            f"Positioning rating em {rating:.0f}. Revise suas demos focando em: "
            "onde voce morre sem trade, se esta exposto a multiplos angulos, "
            "e se usa cover adequadamente."
        ),
        "utility": (
            f"Utility rating em {rating:.0f}. Aprenda 3-5 smokes/flashes essenciais por mapa, "
            "pratique pop-flashes pra entry, e use molotovs pra negar posicoes."
        ),
    }
    return tips.get(area, f"{area} rating em {rating:.0f}. Precisa de atenção.")
