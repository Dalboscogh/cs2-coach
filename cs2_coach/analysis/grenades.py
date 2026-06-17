"""
Análise de granadas.

O que fazemos aqui:
1. Filtrar tipos de granada (smoke, flash, HE, molotov)
2. Normalizar coordenadas do mundo CS2 para coordenadas de pixel do radar
3. Calcular métricas por granada: dano, flash duration, etc
4. Identificar "hot spots" — posições frequentes de arremesso

Coordenadas CS2:
- O mundo usa coordenadas 3D (X, Y, Z) em unidades Hammer
- Cada mapa tem uma transform: (pos_x, pos_y) e scale no arquivo radar.txt
  (ou valvemaps/*.txt do próprio CS2)
- Fórmula: pixel_x = (world_x - pos_x) / scale
           pixel_y = (world_y - pos_y) / scale  (y invertido)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


# Configurações de radar por mapa (extraídas dos arquivos .txt do CS2)
# Fonte: https://totalcsgo.com/blog/map-coordinates
# Estrutura: {"map_name": {"pos_x": float, "pos_y": float, "scale": float}}
MAP_CONFIGS: dict[str, dict[str, float]] = {
    "de_dust2":     {"pos_x": -2476.0, "pos_y":  3239.0, "scale": 4.4},
    "de_mirage":    {"pos_x": -3230.0, "pos_y":  1713.0, "scale": 5.0},
    "de_inferno":   {"pos_x": -2087.0, "pos_y":  3870.0, "scale": 4.9},
    "de_nuke":      {"pos_x": -3453.0, "pos_y":  2887.0, "scale": 7.0},
    "de_ancient":   {"pos_x": -2953.0, "pos_y":  2164.0, "scale": 5.0},
    "de_anubis":    {"pos_x": -2796.0, "pos_y":  3328.0, "scale": 5.22},
    "de_vertigo":   {"pos_x": -3168.0, "pos_y":  1762.0, "scale": 4.0},
    "de_overpass":  {"pos_x": -4831.0, "pos_y":  1781.0, "scale": 5.2},
}


@dataclass
class GrenadeSpot:
    """Um spot identificado de lançamento de granada."""

    grenade_type: str   # smoke, flash, he, molotov
    map_name: str
    throw_x: float      # coordenada mundo (throw origin)
    throw_y: float
    land_x: float       # coordenada mundo (detonação)
    land_y: float
    count: int          # quantas vezes lançado nesse cluster
    avg_damage: float = 0.0


def world_to_radar(
    x: float, y: float, map_name: str, radar_size: int = 1024
) -> tuple[float, float]:
    """
    Converte coordenadas do mundo CS2 para pixels do radar (1024x1024).

    Returns:
        (px, py) — posição em pixels, origem no canto superior esquerdo.
    """
    cfg = MAP_CONFIGS.get(map_name)
    if cfg is None:
        raise ValueError(f"Mapa '{map_name}' não mapeado. Adicione em MAP_CONFIGS.")

    px = (x - cfg["pos_x"]) / cfg["scale"]
    py = (cfg["pos_y"] - y) / cfg["scale"]  # Y invertido (mundo → pixel)

    # Normalizar para radar_size
    px = px * (radar_size / 1024)
    py = py * (radar_size / 1024)

    return px, py


def radar_to_world(
    px: float, py: float, map_name: str, radar_size: int = 1024
) -> tuple[float, float]:
    """Inverso de world_to_radar — útil para debugging."""
    cfg = MAP_CONFIGS.get(map_name)
    if cfg is None:
        raise ValueError(f"Mapa '{map_name}' não mapeado.")

    px_norm = px * (1024 / radar_size)
    py_norm = py * (1024 / radar_size)

    x = px_norm * cfg["scale"] + cfg["pos_x"]
    y = cfg["pos_y"] - py_norm * cfg["scale"]

    return x, y


def filter_grenades(df: pd.DataFrame, grenade_type: str | None = None) -> pd.DataFrame:
    """
    Filtra DataFrame de granadas por tipo.

    grenade_type: "smoke" | "flash" | "he" | "molotov" | None (todos)
    """
    if df.empty:
        return df

    type_map = {
        "smoke":   "smokegrenade_detonate",
        "flash":   "flashbang_detonate",
        "he":      "hegrenade_detonate",
        "molotov": "molotov_detonate",
    }

    if grenade_type is None:
        return df

    event_name = type_map.get(grenade_type)
    if event_name is None:
        raise ValueError(f"Tipo de granada inválido: {grenade_type}. Use: {list(type_map)}")

    return df[df["event_type"] == event_name].copy()


def add_radar_coords(df: pd.DataFrame, map_name: str, radar_size: int = 1024) -> pd.DataFrame:
    """Adiciona colunas radar_x e radar_y ao DataFrame."""
    if df.empty or "X" not in df.columns or "Y" not in df.columns:
        return df

    coords = df.apply(
        lambda r: world_to_radar(r["X"], r["Y"], map_name, radar_size), axis=1
    )
    df = df.copy()
    df["radar_x"] = coords.apply(lambda c: c[0])
    df["radar_y"] = coords.apply(lambda c: c[1])
    return df


def cluster_grenade_spots(
    df: pd.DataFrame,
    map_name: str,
    eps_pixels: float = 40.0,
    min_samples: int = 2,
) -> pd.DataFrame:
    """
    Usa DBSCAN para agrupar lançamentos de granada em "spots" recorrentes.

    Args:
        df: DataFrame com colunas radar_x, radar_y (posição de detonação)
        eps_pixels: raio máximo para considerar dois pontos no mesmo cluster (pixels)
        min_samples: mínimo de lançamentos para formar um cluster

    Returns:
        DataFrame com coluna 'cluster' (-1 = ruído) e centroide por cluster.
    """
    from sklearn.cluster import DBSCAN  # type: ignore

    if df.empty or "radar_x" not in df.columns:
        return df

    coords = df[["radar_x", "radar_y"]].values
    labels = DBSCAN(eps=eps_pixels, min_samples=min_samples).fit_predict(coords)
    df = df.copy()
    df["cluster"] = labels
    return df


def get_top_spots(
    df: pd.DataFrame, top_n: int = 10
) -> pd.DataFrame:
    """
    Retorna os N spots mais utilizados (clusters com mais lançamentos).

    Args:
        df: DataFrame com coluna 'cluster' (saída de cluster_grenade_spots)
        top_n: número de spots para retornar

    Returns:
        DataFrame com centroide e contagem de cada spot, ordenado por frequência.
    """
    if df.empty or "cluster" not in df.columns:
        return pd.DataFrame()

    valid = df[df["cluster"] >= 0]
    if valid.empty:
        return pd.DataFrame()

    spots = (
        valid.groupby("cluster")
        .agg(
            count=("cluster", "size"),
            center_x=("radar_x", "mean"),
            center_y=("radar_y", "mean"),
            map_name=("map_name", "first") if "map_name" in valid.columns else ("radar_x", "first"),
        )
        .sort_values("count", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )
    return spots


def summarize_grenades(df: pd.DataFrame) -> pd.DataFrame:
    """
    Resumo estatístico de granadas por tipo.
    Retorna métricas: total lançadas, mapas mais jogados, etc.
    """
    if df.empty:
        return pd.DataFrame()

    summary = (
        df.groupby("event_type")
        .agg(
            total=("event_type", "size"),
            matches=("match_id", "nunique") if "match_id" in df.columns else ("event_type", "size"),
        )
        .reset_index()
    )
    return summary
