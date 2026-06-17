"""
ML: Recomendação de spots de granada.

O modelo aprende quais spots de granada são mais efetivos
baseado em: tipo de granada, mapa, posição de lançamento, round outcome.

Pipeline:
1. Agregar dados: spot (cluster) + round_won + damage/flash_assists
2. Feature engineering: distância do spot a posições-chave, round economy, side (CT/T)
3. Modelo: RandomForest binário (spot_valioso = True/False)
4. Saída: lista de spots recomendados para o jogador treinar

Também inclui comparação com pro players (se dados disponíveis via HLTV/awpy public).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier  # type: ignore
from sklearn.model_selection import train_test_split  # type: ignore
from sklearn.preprocessing import LabelEncoder  # type: ignore


@dataclass
class GrenadeSpotRecommendation:
    """Uma recomendação de spot para treinar."""

    map_name: str
    grenade_type: str
    radar_x: float
    radar_y: float
    score: float          # 0–1 (importância estimada)
    usage_count: int      # quantas vezes o jogador já usou esse spot
    is_new: bool          # True se nunca foi utilizado pelo jogador
    reason: str           # explicação textual gerada pelo modelo


class GrenadeRecommender:
    """
    Recomenda spots de granada baseado no histórico do jogador.

    Estratégia:
    - Compara spots do jogador com spots de uma base de referência (pro/pug demos)
    - Identifica spots de alta efetividade que o jogador não usa
    - Ranqueia por gap de cobertura: (efetividade estimada) × (1 - frequência_do_jogador)
    """

    def __init__(self) -> None:
        self.model: RandomForestClassifier | None = None
        self.label_encoders: dict[str, LabelEncoder] = {}
        self._feature_names: list[str] = []

    def _build_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Cria features para o modelo a partir dos dados de granada.

        Features:
        - grenade_type (encoded)
        - radar_x, radar_y (posição de detonação normalizada)
        - cluster_size (quantas granadas nesse spot)
        - side (CT=0, T=1) — se disponível
        - round_half (first/second) — se disponível
        - dist_to_bombsite_a, dist_to_bombsite_b — se config de mapa disponível
        """
        features = df.copy()

        # Encode grenade_type
        if "event_type" in features.columns:
            if "event_type" not in self.label_encoders:
                le = LabelEncoder()
                features["grenade_type_enc"] = le.fit_transform(features["event_type"])
                self.label_encoders["event_type"] = le
            else:
                features["grenade_type_enc"] = self.label_encoders["event_type"].transform(
                    features["event_type"]
                )

        # Normalizar coordenadas (0–1)
        for col in ("radar_x", "radar_y"):
            if col in features.columns:
                features[f"{col}_norm"] = features[col] / 1024.0

        self._feature_names = [
            c for c in ["grenade_type_enc", "radar_x_norm", "radar_y_norm", "cluster_size"]
            if c in features.columns
        ]

        return features[self._feature_names]

    def fit(
        self,
        grenades_df: pd.DataFrame,
        round_outcomes: pd.DataFrame,
        target_col: str = "round_won",
    ) -> "GrenadeRecommender":
        """
        Treina o modelo com dados históricos.

        Args:
            grenades_df: DataFrame com granadas + coluna 'cluster' (saída do DBSCAN)
            round_outcomes: DataFrame com match_id, round_num, round_won (bool)
            target_col: coluna alvo (por padrão 'round_won')
        """
        if grenades_df.empty:
            raise ValueError("Sem dados de granada para treinar.")

        # Join com round outcomes
        if "round_num" in grenades_df.columns and not round_outcomes.empty:
            merged = grenades_df.merge(
                round_outcomes[["match_id", "round_num", "round_won"]],
                on=["match_id", "round_num"],
                how="left",
            )
        else:
            merged = grenades_df.copy()
            merged["round_won"] = 0  # fallback: não temos info de round

        merged = merged.dropna(subset=["radar_x", "radar_y"])

        if len(merged) < 10:
            raise ValueError("Dados insuficientes para treinar (mínimo 10 lançamentos).")

        X = self._build_features(merged)
        y = merged.get(target_col, pd.Series([0] * len(merged))).fillna(0).astype(int)

        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

        self.model = RandomForestClassifier(
            n_estimators=100,
            max_depth=8,
            min_samples_leaf=2,
            random_state=42,
            class_weight="balanced",
        )
        self.model.fit(X_train, y_train)

        score = self.model.score(X_test, y_test)
        print(f"[GrenadeRecommender] Acurácia no test set: {score:.2%}")

        return self

    def recommend(
        self,
        player_spots_df: pd.DataFrame,
        map_name: str,
        grenade_type: str = "smoke",
        top_n: int = 5,
    ) -> list[GrenadeSpotRecommendation]:
        """
        Retorna os N spots mais recomendados para o jogador treinar.

        Lógica: spots onde o modelo prevê alta efetividade E o jogador usa pouco.
        """
        if self.model is None:
            raise RuntimeError("Modelo não treinado. Chame fit() primeiro.")

        df = player_spots_df[
            (player_spots_df.get("map_name", map_name) == map_name)
        ].copy()

        if df.empty:
            return []

        X = self._build_features(df)
        probas = self.model.predict_proba(X)[:, 1]  # prob de round_won

        df = df.copy()
        df["effectiveness_score"] = probas

        # Spots menos usados pelo jogador têm mais potencial de melhoria
        max_count = df["count"].max() if "count" in df.columns else 1
        df["usage_ratio"] = df.get("count", pd.Series([1] * len(df))) / max_count
        df["recommendation_score"] = df["effectiveness_score"] * (1 - df["usage_ratio"] * 0.5)

        top = df.nlargest(top_n, "recommendation_score")

        recommendations = []
        for _, row in top.iterrows():
            count = int(row.get("count", 1))
            score = float(row["recommendation_score"])
            is_new = count < 3

            reason = _generate_reason(
                grenade_type=grenade_type,
                score=score,
                count=count,
                is_new=is_new,
            )

            recommendations.append(
                GrenadeSpotRecommendation(
                    map_name=map_name,
                    grenade_type=grenade_type,
                    radar_x=float(row.get("center_x", row.get("radar_x", 0))),
                    radar_y=float(row.get("center_y", row.get("radar_y", 0))),
                    score=round(score, 3),
                    usage_count=count,
                    is_new=is_new,
                    reason=reason,
                )
            )

        return recommendations

    def feature_importances(self) -> dict[str, float]:
        if self.model is None:
            return {}
        return dict(zip(self._feature_names, self.model.feature_importances_))


def _generate_reason(
    grenade_type: str, score: float, count: int, is_new: bool
) -> str:
    """Gera uma explicação textual para a recomendação."""
    grenade_names = {
        "smokegrenade_detonate": "smoke",
        "flashbang_detonate":    "flashbang",
        "hegrenade_detonate":    "HE",
        "molotov_detonate":      "molotov",
        "smoke": "smoke",
        "flash": "flashbang",
        "he":    "HE",
        "molotov": "molotov",
    }
    name = grenade_names.get(grenade_type, grenade_type)

    if is_new:
        return (
            f"Spot de {name} que você ainda não usa — alta efetividade estimada ({score:.0%}). "
            f"Vale aprender o lineup!"
        )
    elif count < 5:
        return (
            f"Você usou esse spot de {name} poucas vezes ({count}x). "
            f"Praticar mais pode aumentar sua consistência."
        )
    else:
        return (
            f"Spot de {name} que você usa ({count}x) com boa efetividade ({score:.0%}). "
            f"Continue praticando para solidificar o lineup."
        )
