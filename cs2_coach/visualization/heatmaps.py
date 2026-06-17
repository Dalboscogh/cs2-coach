"""
Visualizações com overlay no radar do mapa.

Tipos de visualização:
- Heatmap de granadas (detonações) por tipo
- Mapa de spots identificados pelo ML (clusters)
- Heatmap de posições de kill/morte
- Trajectory de grenade (throw origin → land position)
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from PIL import Image


GrenadeType = Literal["smoke", "flash", "he", "molotov", "all"]

GRENADE_COLORS: dict[str, str] = {
    "smokegrenade_detonate":  "#7f8c8d",  # cinza
    "flashbang_detonate":     "#f1c40f",  # amarelo
    "hegrenade_detonate":     "#e74c3c",  # vermelho
    "molotov_detonate":       "#e67e22",  # laranja
}

GRENADE_NAMES: dict[str, str] = {
    "smokegrenade_detonate":  "Smoke",
    "flashbang_detonate":     "Flashbang",
    "hegrenade_detonate":     "HE Grenade",
    "molotov_detonate":       "Molotov",
}


def _load_radar_image(maps_dir: Path, map_name: str) -> Image.Image | None:
    """
    Tenta carregar a imagem de radar do mapa.
    Formatos aceitos: <map_name>.png, <map_name>.jpg
    """
    for ext in (".png", ".jpg", ".jpeg"):
        path = maps_dir / f"{map_name}{ext}"
        if path.exists():
            return Image.open(path).convert("RGB")
    return None


def create_grenade_heatmap(
    grenades_df: pd.DataFrame,
    map_name: str,
    maps_dir: Path,
    grenade_type: GrenadeType = "all",
    radar_size: int = 1024,
    title: str | None = None,
) -> go.Figure:
    """
    Cria um heatmap interativo (Plotly) de detonações de granada sobre o radar do mapa.

    Args:
        grenades_df: DataFrame com colunas radar_x, radar_y, event_type
        map_name: Nome do mapa (ex: "de_dust2")
        maps_dir: Diretório com imagens de radar
        grenade_type: Filtro por tipo de granada
        radar_size: Tamanho do radar em pixels (1024 por padrão)
        title: Título customizado

    Returns:
        Figura Plotly interativa.
    """
    df = grenades_df.copy()

    if grenade_type != "all":
        event_map = {
            "smoke":   "smokegrenade_detonate",
            "flash":   "flashbang_detonate",
            "he":      "hegrenade_detonate",
            "molotov": "molotov_detonate",
        }
        df = df[df["event_type"] == event_map[grenade_type]]

    fig = go.Figure()

    # Background: radar do mapa
    radar_img = _load_radar_image(maps_dir, map_name)
    if radar_img is not None:
        fig.add_layout_image(
            dict(
                source=radar_img,
                xref="x", yref="y",
                x=0, y=0,
                sizex=radar_size, sizey=radar_size,
                sizing="stretch",
                opacity=0.85,
                layer="below",
            )
        )

    # Heatmap por tipo de granada
    for event_type, group in df.groupby("event_type"):
        if group.empty:
            continue

        color = GRENADE_COLORS.get(str(event_type), "#3498db")
        name = GRENADE_NAMES.get(str(event_type), str(event_type))

        # Usar densidade via histogram2d contour
        fig.add_trace(
            go.Histogram2dContour(
                x=group["radar_x"],
                y=radar_size - group["radar_y"],  # flipar Y para exibição correta
                name=name,
                colorscale=[[0, "rgba(0,0,0,0)"], [1, color]],
                showscale=False,
                ncontours=12,
                contours_coloring="fill",
                opacity=0.6,
                hoverinfo="skip",
            )
        )

        # Pontos individuais
        fig.add_trace(
            go.Scatter(
                x=group["radar_x"],
                y=radar_size - group["radar_y"],
                mode="markers",
                name=name,
                marker=dict(color=color, size=6, opacity=0.7),
                text=group.get("match_id", pd.Series(["?"] * len(group))),
                hovertemplate=f"<b>{name}</b><br>x: %{{x:.0f}}, y: %{{y:.0f}}<extra></extra>",
            )
        )

    _title = title or f"Granadas — {map_name}"
    fig.update_layout(
        title=_title,
        xaxis=dict(range=[0, radar_size], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[0, radar_size], showgrid=False, zeroline=False, showticklabels=False,
                   scaleanchor="x"),
        height=700,
        width=700,
        paper_bgcolor="#1a1a2e",
        plot_bgcolor="#16213e",
        font=dict(color="white"),
        legend=dict(bgcolor="#0f3460", bordercolor="gray"),
    )
    return fig


def create_grenade_trajectories(
    grenades_df: pd.DataFrame,
    map_name: str,
    maps_dir: Path,
    radar_size: int = 1024,
    max_trajectories: int = 50,
) -> go.Figure:
    """
    Plota as trajetórias das granadas (origem do lançamento → ponto de detonação).

    Requer colunas: radar_x (land), radar_y (land), throw_radar_x, throw_radar_y.
    """
    df = grenades_df.copy()
    required = {"radar_x", "radar_y", "throw_radar_x", "throw_radar_y"}
    if not required.issubset(df.columns):
        raise ValueError(f"DataFrame precisa das colunas: {required}")

    fig = go.Figure()

    radar_img = _load_radar_image(maps_dir, map_name)
    if radar_img is not None:
        fig.add_layout_image(
            dict(
                source=radar_img,
                xref="x", yref="y",
                x=0, y=0,
                sizex=radar_size, sizey=radar_size,
                sizing="stretch",
                opacity=0.8,
                layer="below",
            )
        )

    # Limitar para legibilidade
    sample = df.head(max_trajectories)

    for event_type, group in sample.groupby("event_type"):
        color = GRENADE_COLORS.get(str(event_type), "#3498db")
        name = GRENADE_NAMES.get(str(event_type), str(event_type))

        for _, row in group.iterrows():
            lx = row["throw_radar_x"]
            ly = radar_size - row["throw_radar_y"]
            dx = row["radar_x"]
            dy = radar_size - row["radar_y"]

            fig.add_trace(
                go.Scatter(
                    x=[lx, dx],
                    y=[ly, dy],
                    mode="lines+markers",
                    line=dict(color=color, width=1.5, dash="dot"),
                    marker=dict(size=[8, 10], color=[color, color],
                                symbol=["circle", "x"]),
                    showlegend=False,
                    hovertemplate=f"{name}<br>throw→land<extra></extra>",
                )
            )

    fig.update_layout(
        title=f"Trajetórias de Granadas — {map_name}",
        xaxis=dict(range=[0, radar_size], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[0, radar_size], showgrid=False, zeroline=False, showticklabels=False,
                   scaleanchor="x"),
        height=700, width=700,
        paper_bgcolor="#1a1a2e",
        plot_bgcolor="#16213e",
        font=dict(color="white"),
    )
    return fig


def create_kill_heatmap(
    kills_df: pd.DataFrame,
    map_name: str,
    maps_dir: Path,
    radar_size: int = 1024,
) -> go.Figure:
    """Heatmap de posições de kill (onde o jogador matou)."""
    if "radar_x" not in kills_df.columns:
        raise ValueError("kills_df precisa de colunas radar_x e radar_y.")

    fig = go.Figure()

    radar_img = _load_radar_image(maps_dir, map_name)
    if radar_img is not None:
        fig.add_layout_image(
            dict(
                source=radar_img,
                xref="x", yref="y",
                x=0, y=0,
                sizex=radar_size, sizey=radar_size,
                sizing="stretch",
                opacity=0.8,
                layer="below",
            )
        )

    fig.add_trace(
        go.Histogram2dContour(
            x=kills_df["radar_x"],
            y=radar_size - kills_df["radar_y"],
            colorscale="YlOrRd",
            showscale=True,
            ncontours=15,
            contours_coloring="fill",
            opacity=0.65,
            name="Kills",
        )
    )

    # Headshots em destaque
    if "headshot" in kills_df.columns:
        hs = kills_df[kills_df["headshot"] == True]
        if not hs.empty:
            fig.add_trace(
                go.Scatter(
                    x=hs["radar_x"],
                    y=radar_size - hs["radar_y"],
                    mode="markers",
                    marker=dict(color="#f39c12", size=5, symbol="star"),
                    name="Headshot",
                )
            )

    fig.update_layout(
        title=f"Posições de Kill — {map_name}",
        xaxis=dict(range=[0, radar_size], showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(range=[0, radar_size], showgrid=False, zeroline=False, showticklabels=False,
                   scaleanchor="x"),
        height=700, width=700,
        paper_bgcolor="#1a1a2e",
        plot_bgcolor="#16213e",
        font=dict(color="white"),
    )
    return fig


def create_aim_progression_chart(progression_df: pd.DataFrame) -> go.Figure:
    """
    Gráfico de linha mostrando evolução de KD, HS% e K/R ao longo das partidas.
    """
    fig = go.Figure()

    if "kills_per_round" in progression_df.columns:
        fig.add_trace(go.Scatter(
            x=progression_df.index,
            y=progression_df["kills_per_round"],
            name="K/R",
            line=dict(color="#3498db", width=2),
        ))

    if "hs_pct" in progression_df.columns:
        fig.add_trace(go.Scatter(
            x=progression_df.index,
            y=progression_df["hs_pct"],
            name="HS %",
            line=dict(color="#e74c3c", width=2),
            yaxis="y2",
        ))

    fig.update_layout(
        title="Progressão de Mira ao Longo das Partidas",
        xaxis_title="Partida #",
        yaxis=dict(title="K/R", color="#3498db"),
        yaxis2=dict(title="HS %", overlaying="y", side="right", color="#e74c3c"),
        paper_bgcolor="#1a1a2e",
        plot_bgcolor="#16213e",
        font=dict(color="white"),
        height=400,
        legend=dict(bgcolor="#0f3460"),
    )
    return fig
