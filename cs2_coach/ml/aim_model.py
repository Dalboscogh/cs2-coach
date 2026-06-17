"""
ML: Análise e tracking de progressão de mira.

O que este módulo faz:
1. Classifica sessões de jogo em "mira quente" vs "mira fria" (com base em métricas)
2. Detecta padrões: qual arma precisa de mais treino, em qual mapa você mira melhor
3. Gera um score de progressão ao longo do tempo
4. Fornece recomendações personalizadas de treino (aim trainer, workshop maps)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans  # type: ignore
from sklearn.preprocessing import StandardScaler  # type: ignore


@dataclass
class AimReport:
    """Relatório consolidado de mira do jogador."""

    overall_score: float          # 0–100
    hs_pct: float
    kd_ratio: float
    crosshair_placement_score: float
    top_weapon: str
    weakest_weapon: str
    best_map: str
    trend: str                    # "improving" | "stable" | "declining"
    recommendations: list[str]


def compute_aim_score(
    hs_pct: float,
    kd_ratio: float,
    placement_score: float,
    rating: float,
) -> float:
    """
    Score composto de mira (0–100).

    Pesos:
    - HS %:                  25% (max útil ~60%)
    - K/D ratio:             20% (ref: 1.0 = médio, 1.5 = bom)
    - Crosshair placement:   30% (score de 0–100 do módulo de análise)
    - HLTV Rating:           25% (ref: 1.0 = médio, 1.2 = bom)
    """
    # Normalizar cada componente para 0–1
    hs_norm   = min(hs_pct / 60.0, 1.0)              # 60% HS → max
    kd_norm   = min(kd_ratio / 1.5, 1.0)              # 1.5 KD → max
    place_norm = placement_score / 100.0
    rating_norm = min(max((rating - 0.5) / 0.9, 0.0), 1.0)  # 0.5–1.4 range

    score = (
        hs_norm   * 25
        + kd_norm   * 20
        + place_norm * 30
        + rating_norm * 25
    )
    return round(score, 1)


def classify_sessions(
    progression_df: pd.DataFrame,
    n_clusters: int = 3,
) -> pd.DataFrame:
    """
    Usa K-Means para classificar sessões de jogo em clusters de performance.

    Clusters esperados:
    - 0: "Abaixo do seu padrão" (bad session)
    - 1: "Sessão normal"
    - 2: "Em chamas" (hot session)

    Args:
        progression_df: DataFrame com uma linha por partida (kills_per_round, hs_pct, ...)
        n_clusters: número de grupos (padrão 3)

    Returns:
        DataFrame com coluna 'session_class' adicionada.
    """
    feature_cols = [c for c in ["kills_per_round", "hs_pct"] if c in progression_df.columns]
    if not feature_cols or len(progression_df) < n_clusters:
        progression_df = progression_df.copy()
        progression_df["session_class"] = 1
        return progression_df

    X = progression_df[feature_cols].fillna(0).values
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    km = KMeans(n_clusters=n_clusters, random_state=42, n_init="auto")
    labels = km.fit_predict(X_scaled)

    # Ordenar clusters por performance média (kills_per_round)
    centers = km.cluster_centers_
    order = np.argsort(centers[:, 0])  # ordena pelo primeiro feature (K/R)
    label_map = {old: new for new, old in enumerate(order)}
    mapped_labels = np.array([label_map[l] for l in labels])

    progression_df = progression_df.copy()
    progression_df["session_class"] = mapped_labels
    progression_df["session_label"] = progression_df["session_class"].map({
        0: "abaixo do padrão",
        1: "normal",
        2: "em chamas 🔥",
    })
    return progression_df


def detect_trend(progression_df: pd.DataFrame, window: int = 5) -> str:
    """
    Detecta tendência de performance nas últimas N partidas.

    Returns: "improving" | "stable" | "declining"
    """
    if "kills_per_round" not in progression_df.columns or len(progression_df) < window * 2:
        return "stable"

    recent = progression_df["kills_per_round"].tail(window).mean()
    previous = progression_df["kills_per_round"].iloc[-(window * 2):-window].mean()

    delta = (recent - previous) / max(previous, 0.01)

    if delta > 0.08:
        return "improving"
    elif delta < -0.08:
        return "declining"
    else:
        return "stable"


def generate_recommendations(report: AimReport) -> list[str]:
    """
    Gera recomendações de treino personalizadas baseadas no relatório.

    Retorna lista de sugestões concretas e priorizadas.
    """
    recs: list[str] = []

    if report.hs_pct < 35:
        recs.append(
            f"HS% baixo ({report.hs_pct:.1f}%) — treine crosshair placement. "
            "Workshop recomendado: 'Aim Lab Training' ou 'Fast Aim / Reflex Training'."
        )

    if report.crosshair_placement_score < 50:
        recs.append(
            "Crosshair placement abaixo do ideal. Foque em manter a mira na altura da cabeça "
            "enquanto se movimenta. Mapa de treino: 'Recoil Master'."
        )

    if report.kd_ratio < 1.0:
        recs.append(
            f"K/D abaixo de 1.0 ({report.kd_ratio:.2f}). "
            "Revise posicionamento e prefira duelos favoráveis antes de aim puro."
        )

    if report.trend == "declining":
        recs.append(
            "Performance em queda nas últimas partidas. "
            "Considere uma pausa ou sessão focada em deathmatch (sem rankeds)."
        )

    if report.weakest_weapon:
        recs.append(
            f"Sua arma mais fraca é {report.weakest_weapon}. "
            "Dedique 10 min de deathmatch exclusivo com ela para melhorar a consistência."
        )

    if not recs:
        recs.append(
            "Performance sólida! Continue praticando grenades e work on consistency."
        )

    return recs


def build_aim_report(
    kills_df: pd.DataFrame,
    rounds_df: pd.DataFrame,
    progression_df: pd.DataFrame,
    placement_score: float,
    hltv_rating: float,
) -> AimReport:
    """Constrói o AimReport consolidado."""
    from cs2_coach.analysis.aim import (
        compute_headshot_rate,
        compute_weapon_distribution,
        detect_trend as _detect_trend_alias,
    )

    hs_data = compute_headshot_rate(kills_df)
    hs_pct = hs_data.get("hs_percent_global", 0.0)

    kd = len(kills_df) / max(len(rounds_df), 1)

    weapon_df = compute_weapon_distribution(kills_df)
    top_weapon = weapon_df.iloc[0]["weapon"] if not weapon_df.empty else "unknown"
    weakest_weapon = ""
    if not weapon_df.empty and len(weapon_df) > 1:
        # Pior arma por HS% entre as mais usadas (top 3)
        top3 = weapon_df.head(3)
        if "hs_pct" in top3.columns:
            weakest_weapon = str(top3.loc[top3["hs_pct"].idxmin(), "weapon"])

    trend = detect_trend(progression_df)

    overall = compute_aim_score(hs_pct, kd, placement_score, hltv_rating)

    report = AimReport(
        overall_score=overall,
        hs_pct=hs_pct,
        kd_ratio=round(kd, 2),
        crosshair_placement_score=placement_score,
        top_weapon=top_weapon,
        weakest_weapon=weakest_weapon,
        best_map="",  # preenchido externamente se disponível
        trend=trend,
        recommendations=[],
    )
    report.recommendations = generate_recommendations(report)
    return report
