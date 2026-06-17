"""
Visualizações Plotly para dados do Leetify.

- Radar chart de ratings (aim/positioning/utility)
- Progressão de ratings ao longo do tempo
- Dashboard de performance
"""

from __future__ import annotations

import plotly.graph_objects as go
import pandas as pd

from cs2_coach.ingestion.leetify_schemas import LeetifyProfile, LeetifyPlayerMatch


def create_rating_radar(
    profile: LeetifyProfile,
    title: str = "Leetify Ratings",
) -> go.Figure:
    """Spider/radar chart com aim, positioning e utility."""
    categories = ["Aim", "Positioning", "Utility"]
    values = [profile.ratings.aim, profile.ratings.positioning, profile.ratings.utility]
    # Fechar o polígono
    categories = categories + [categories[0]]
    values = values + [values[0]]

    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=values,
        theta=categories,
        fill="toself",
        name=profile.name or "Player",
        line=dict(color="#00d4ff"),
        fillcolor="rgba(0, 212, 255, 0.2)",
    ))

    fig.update_layout(
        title=title,
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 100]),
            bgcolor="rgba(0,0,0,0)",
        ),
        template="plotly_dark",
        showlegend=False,
        width=500,
        height=500,
    )
    return fig


def create_rating_progression(
    ratings_df: pd.DataFrame,
    title: str = "Rating Progression",
) -> go.Figure:
    """Linha temporal dos ratings Leetify (aim, positioning, utility)."""
    if ratings_df.empty:
        return go.Figure()

    fig = go.Figure()

    colors = {"aim": "#ff4444", "positioning": "#44ff44", "utility": "#4444ff"}

    for col, color in colors.items():
        ma_col = f"{col}_ma5"
        # Pontos individuais (dim)
        fig.add_trace(go.Scatter(
            x=ratings_df.index,
            y=ratings_df[col],
            mode="markers",
            name=col.capitalize(),
            marker=dict(color=color, size=4, opacity=0.3),
            showlegend=False,
        ))
        # Média móvel (forte)
        if ma_col in ratings_df.columns:
            fig.add_trace(go.Scatter(
                x=ratings_df.index,
                y=ratings_df[ma_col],
                mode="lines",
                name=f"{col.capitalize()} (MA5)",
                line=dict(color=color, width=2),
            ))

    fig.update_layout(
        title=title,
        xaxis_title="Partida #",
        yaxis_title="Rating",
        yaxis=dict(range=[0, 100]),
        template="plotly_dark",
        height=400,
    )
    return fig


def create_performance_dashboard(
    progression_df: pd.DataFrame,
    title: str = "Performance",
) -> go.Figure:
    """Chart dual-axis: K/D ratio + HS% ao longo das partidas."""
    if progression_df.empty:
        return go.Figure()

    from plotly.subplots import make_subplots

    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=("Kills per Round", "HS%", "K/D Ratio", "Resultado"),
        vertical_spacing=0.15,
        horizontal_spacing=0.1,
    )

    # KPR
    fig.add_trace(go.Scatter(
        y=progression_df["kills_per_round"],
        mode="lines+markers",
        name="KPR",
        line=dict(color="#00d4ff"),
        marker=dict(size=4),
    ), row=1, col=1)

    # HS%
    fig.add_trace(go.Scatter(
        y=progression_df["hs_pct"],
        mode="lines+markers",
        name="HS%",
        line=dict(color="#ff6b6b"),
        marker=dict(size=4),
    ), row=1, col=2)

    # K/D
    if "deaths" in progression_df.columns:
        kd = progression_df["kills"] / progression_df["deaths"].clip(lower=1)
        fig.add_trace(go.Scatter(
            y=kd,
            mode="lines+markers",
            name="K/D",
            line=dict(color="#51cf66"),
            marker=dict(size=4),
        ), row=2, col=1)

    # Win/Loss
    if "outcome" in progression_df.columns:
        outcomes = progression_df["outcome"].value_counts()
        fig.add_trace(go.Bar(
            x=outcomes.index.tolist(),
            y=outcomes.values.tolist(),
            marker_color=["#51cf66" if x == "WIN" else "#ff6b6b" if x == "LOSS" else "#ffd43b"
                          for x in outcomes.index],
            name="Resultado",
        ), row=2, col=2)

    fig.update_layout(
        title=title,
        template="plotly_dark",
        height=600,
        showlegend=False,
    )
    return fig


def create_duels_chart(
    matches: list[LeetifyPlayerMatch],
    title: str = "Opening Duels & Clutches",
) -> go.Figure:
    """Bar chart de opening duels e clutches."""
    from cs2_coach.analysis.leetify_metrics import compute_opening_duel_stats, compute_clutch_stats

    duels = compute_opening_duel_stats(matches)
    clutches = compute_clutch_stats(matches)

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=["Opening Kills", "Opening Deaths"],
        y=[duels.get("opening_kills", 0), duels.get("opening_deaths", 0)],
        marker_color=["#51cf66", "#ff6b6b"],
        name="Opening Duels",
    ))

    fig.add_trace(go.Bar(
        x=["Clutch Wins", "Clutch Attempts"],
        y=[clutches.get("clutch_wins", 0), clutches.get("clutch_attempts", 0)],
        marker_color=["#00d4ff", "#868e96"],
        name="Clutches",
    ))

    fig.update_layout(
        title=title,
        template="plotly_dark",
        barmode="group",
        height=400,
    )
    return fig
