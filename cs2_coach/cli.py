"""
CLI principal — cs2coach

Comandos:
  cs2coach analyze demos/       — parseia demos e gera relatório
  cs2coach steam                — busca stats da Steam API
  cs2coach report               — gera relatório HTML das últimas análises
  cs2coach maps download        — baixa imagens de radar dos mapas

Uso rápido:
  cp .env.example .env          # preencha com seus dados
  cs2coach steam                # verificar conexão com a Steam
  cs2coach analyze data/demos/  # processar demos
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich import print as rprint

from cs2_coach.config import settings

app = typer.Typer(
    name="cs2coach",
    help="CS2 Coach — análise personalizada com ML",
    add_completion=False,
)

maps_app = typer.Typer(help="Gerenciar imagens de radar de mapas.")
app.add_typer(maps_app, name="maps")

leetify_app = typer.Typer(help="Dados e análise via Leetify API.")
app.add_typer(leetify_app, name="leetify")


@app.command()
def steam(
    save: bool = typer.Option(False, "--save", "-s", help="Salvar snapshot JSON"),
) -> None:
    """Busca estatísticas do CS2 via Steam API e exibe no terminal."""
    from rich.table import Table
    from rich.console import Console
    from cs2_coach.ingestion.steam_api import SteamClient, RELEVANT_STATS

    console = Console()

    if not settings.steam_api_key or not settings.steam_id:
        rprint("[red]Configure STEAM_API_KEY e STEAM_ID no .env[/red]")
        raise typer.Exit(1)

    with SteamClient(settings.steam_api_key, settings.steam_id) as client:
        rprint("[yellow]Buscando dados da Steam...[/yellow]")

        profile = client.get_player_summary()
        rprint(f"[bold green]Perfil:[/bold green] {profile.get('personaname', '?')} "
               f"({profile.get('profileurl', '')})")

        stats = client.get_cs2_stats()

        table = Table(title="CS2 Stats", show_header=True, header_style="bold cyan")
        table.add_column("Métrica")
        table.add_column("Valor", justify="right")

        for key, label in RELEVANT_STATS.items():
            if key in stats:
                table.add_row(label, f"{stats[key]:,}")

        console.print(table)

        # Calcular métricas derivadas
        kills = stats.get("total_kills", 0)
        deaths = stats.get("total_deaths", 1)
        headshots = stats.get("total_headshot_kills", 0)
        rounds = stats.get("total_rounds_played", 1)

        rprint(f"\n[bold]K/D:[/bold] {kills / max(deaths, 1):.2f}")
        rprint(f"[bold]HS %:[/bold] {headshots / max(kills, 1) * 100:.1f}%")
        rprint(f"[bold]Win Rate:[/bold] {stats.get('total_wins', 0) / max(rounds, 1) * 100:.1f}%")

        if save:
            out = settings.raw_dir / "steam_snapshot.json"
            settings.ensure_dirs()
            client.save_stats_snapshot(out)
            rprint(f"[green]Snapshot salvo em {out}[/green]")


@app.command()
def analyze(
    demos_dir: Path = typer.Argument(
        ..., help="Diretório com arquivos .dem", exists=True, file_okay=False
    ),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Diretório de saída"),
    report: bool = typer.Option(True, "--report/--no-report", help="Gerar relatório HTML"),
    map_filter: Optional[str] = typer.Option(None, "--map", "-m", help="Filtrar por mapa (ex: de_dust2)"),
) -> None:
    """Parseia demos CS2 e gera análise de granadas + mira."""
    from rich.console import Console
    from cs2_coach.ingestion.demo_parser import parse_demos_dir, concat_demo_data
    from cs2_coach.analysis.grenades import add_radar_coords, cluster_grenade_spots, get_top_spots
    from cs2_coach.analysis.aim import (
        compute_headshot_rate, compute_aim_progression, hltv_rating_approx
    )

    console = Console()

    settings.ensure_dirs()
    out_dir = output or settings.processed_dir

    rprint(f"[yellow]Parseando demos em {demos_dir}...[/yellow]")

    demos = parse_demos_dir(demos_dir, target_steam_id=settings.steam_id)
    if not demos:
        rprint("[red]Nenhuma demo encontrada ou parseada com sucesso.[/red]")
        raise typer.Exit(1)

    rprint(f"[green]{len(demos)} demo(s) parseada(s)[/green]")

    data = concat_demo_data(demos)
    grenades_df = data["grenades"]
    kills_df = data["kills"]
    rounds_df = data["rounds"]

    if map_filter:
        for key in data:
            if "map_name" in data[key].columns:
                data[key] = data[key][data[key]["map_name"] == map_filter]

    # Análise de granadas por mapa
    for map_name in grenades_df.get("map_name", pd.Series(dtype=str)).unique():
        map_grenades = grenades_df[grenades_df["map_name"] == map_name]
        try:
            map_grenades = add_radar_coords(map_grenades, map_name)
            map_grenades = cluster_grenade_spots(map_grenades, map_name)
            spots = get_top_spots(map_grenades)
            rprint(f"\n[bold cyan]{map_name}[/bold cyan] — {len(spots)} spots identificados")
        except ValueError as e:
            rprint(f"[dim]{map_name}: {e}[/dim]")

    # Análise de mira
    hs_data = compute_headshot_rate(kills_df)
    rprint(f"\n[bold]HS Global:[/bold] {hs_data.get('hs_percent_global', 0):.1f}%")
    rprint(f"[bold]Kills totais:[/bold] {len(kills_df)}")

    if report:
        _generate_report_cmd(kills_df, rounds_df, grenades_df, out_dir)


def _generate_report_cmd(kills_df, rounds_df, grenades_df, out_dir: Path) -> None:
    """Gera relatório HTML."""
    import pandas as pd  # noqa: F401 — usado via kills_df/rounds_df
    from cs2_coach.analysis.aim import (
        compute_headshot_rate, compute_aim_progression,
        hltv_rating_approx, compute_crosshair_placement_score,
    )
    from cs2_coach.ml.aim_model import build_aim_report
    from cs2_coach.report.generator import print_aim_report, export_html_report

    hs_data = compute_headshot_rate(kills_df)
    progression = compute_aim_progression(kills_df, rounds_df)
    placement = compute_crosshair_placement_score(
        pd.DataFrame(),  # ticks não disponíveis via CLI simples
        kills_df,
    )
    rating = hltv_rating_approx(
        kills=len(kills_df),
        deaths=max(len(rounds_df) - len(kills_df), 0),
        rounds=max(len(rounds_df), 1),
    )

    report = build_aim_report(
        kills_df=kills_df,
        rounds_df=rounds_df,
        progression_df=progression,
        placement_score=placement,
        hltv_rating=rating,
    )

    print_aim_report(report)
    out = out_dir / "report.html"
    export_html_report(report, out)


@leetify_app.command("profile")
def leetify_profile(
    steam_id: Optional[str] = typer.Option(None, "--steam-id", "-s", help="Steam64 ID (default: .env)"),
    force: bool = typer.Option(False, "--force", "-f", help="Ignorar cache"),
) -> None:
    """Exibe perfil Leetify: ranks, ratings e stats lifetime."""
    from rich.table import Table
    from rich.console import Console
    from cs2_coach.ingestion.leetify_client import LeetifyClient
    from cs2_coach.ingestion.leetify_schemas import LeetifyProfile

    console = Console()
    sid = steam_id or settings.steam_id

    if not settings.leetify_api_key:
        rprint("[red]Configure LEETIFY_API_KEY no .env (gerar em https://leetify.com/app/developer)[/red]")
        raise typer.Exit(1)
    if not sid:
        rprint("[red]Configure STEAM_ID no .env ou passe --steam-id[/red]")
        raise typer.Exit(1)

    with LeetifyClient(settings.leetify_api_key, cache_dir=settings.leetify_cache_dir) as client:
        rprint("[yellow]Buscando perfil no Leetify...[/yellow]")
        raw = client.get_profile(sid, force=force)
        profile = LeetifyProfile.from_api(raw)

        rprint(f"\n[bold green]{profile.name}[/bold green] ({profile.steam_id})")
        if profile.premier_rating:
            rprint(f"[bold]Premier Rating:[/bold] {profile.premier_rating:,}")
        rprint(f"[bold]Partidas:[/bold] {profile.total_matches}")
        rprint(f"[bold]Win Rate:[/bold] {profile.winrate:.1f}%")

        # Ratings
        table = Table(title="Leetify Ratings", show_header=True, header_style="bold cyan")
        table.add_column("Categoria")
        table.add_column("Rating", justify="right")

        for label, val in [
            ("Aim", profile.ratings.aim),
            ("Positioning", profile.ratings.positioning),
            ("Utility", profile.ratings.utility),
            ("Overall", profile.ratings.overall),
        ]:
            color = "green" if val >= 60 else "yellow" if val >= 40 else "red"
            table.add_row(label, f"[{color}]{val:.1f}[/{color}]")

        console.print(table)


@leetify_app.command("matches")
def leetify_matches(
    steam_id: Optional[str] = typer.Option(None, "--steam-id", "-s"),
    limit: int = typer.Option(10, "--limit", "-n", help="Número de partidas"),
    map_filter: Optional[str] = typer.Option(None, "--map", "-m", help="Filtrar por mapa"),
    force: bool = typer.Option(False, "--force", "-f"),
) -> None:
    """Lista partidas recentes com stats do Leetify."""
    from rich.table import Table
    from rich.console import Console
    from cs2_coach.ingestion.leetify_client import LeetifyClient
    from cs2_coach.ingestion.leetify_schemas import parse_matches

    console = Console()
    sid = steam_id or settings.steam_id

    if not settings.leetify_api_key:
        rprint("[red]Configure LEETIFY_API_KEY no .env[/red]")
        raise typer.Exit(1)
    if not sid:
        rprint("[red]Configure STEAM_ID no .env ou passe --steam-id[/red]")
        raise typer.Exit(1)

    with LeetifyClient(settings.leetify_api_key, cache_dir=settings.leetify_cache_dir) as client:
        rprint("[yellow]Buscando partidas no Leetify...[/yellow]")
        raw = client.get_matches(sid, force=force)
        matches = parse_matches(raw, sid)

        if map_filter:
            from cs2_coach.ingestion.leetify_schemas import _normalize_map
            target = _normalize_map(map_filter)
            matches = [m for m in matches if m.map_name == target]

        matches = matches[:limit]

        if not matches:
            rprint("[dim]Nenhuma partida encontrada.[/dim]")
            raise typer.Exit(0)

        rprint(f"\n[green]{len(matches)} partida(s)[/green]\n")

        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("Mapa")
        table.add_column("Placar", justify="center")
        table.add_column("K/D/A", justify="center")
        table.add_column("HS%", justify="right")
        table.add_column("ADR", justify="right")
        table.add_column("Aim", justify="right")
        table.add_column("Pos", justify="right")
        table.add_column("Util", justify="right")
        table.add_column("Resultado", justify="center")

        for m in matches:
            outcome_color = {"WIN": "green", "LOSS": "red", "TIE": "yellow"}.get(m.outcome, "dim")
            table.add_row(
                m.map_name,
                f"{m.score_own}-{m.score_enemy}",
                f"{m.kills}/{m.deaths}/{m.assists}",
                f"{m.hs_percent:.0f}%",
                f"{m.adr:.0f}",
                f"{m.ratings.aim:.0f}",
                f"{m.ratings.positioning:.0f}",
                f"{m.ratings.utility:.0f}",
                f"[{outcome_color}]{m.outcome}[/{outcome_color}]",
            )

        console.print(table)

        # Resumo
        total_k = sum(m.kills for m in matches)
        total_d = sum(m.deaths for m in matches)
        avg_hs = sum(m.hs_percent for m in matches) / len(matches)
        avg_adr = sum(m.adr for m in matches) / len(matches)
        wins = sum(1 for m in matches if m.outcome == "WIN")

        rprint(f"\n[bold]K/D:[/bold] {total_k / max(total_d, 1):.2f}  "
               f"[bold]HS%:[/bold] {avg_hs:.1f}%  "
               f"[bold]ADR:[/bold] {avg_adr:.0f}  "
               f"[bold]Win Rate:[/bold] {wins}/{len(matches)} ({wins / len(matches) * 100:.0f}%)")


@leetify_app.command("analyze")
def leetify_analyze(
    steam_id: Optional[str] = typer.Option(None, "--steam-id", "-s"),
    limit: int = typer.Option(20, "--limit", "-n", help="Número de partidas para análise"),
    save: bool = typer.Option(False, "--save", help="Salvar relatório HTML"),
    force: bool = typer.Option(False, "--force", "-f"),
) -> None:
    """Análise completa via Leetify: ratings, progressão, fraquezas e dicas."""
    from rich.table import Table
    from rich.console import Console
    from rich.panel import Panel
    from cs2_coach.ingestion.leetify_client import LeetifyClient
    from cs2_coach.ingestion.leetify_schemas import (
        LeetifyProfile, parse_matches, to_progression_df,
    )
    from cs2_coach.analysis.leetify_metrics import (
        analyze_rating_progression, identify_weaknesses,
        compute_opening_duel_stats, compute_clutch_stats,
        compute_trade_efficiency, compute_utility_stats,
        compute_performance_summary, detect_trend,
        generate_improvement_tips,
    )

    console = Console()
    sid = steam_id or settings.steam_id

    if not settings.leetify_api_key:
        rprint("[red]Configure LEETIFY_API_KEY no .env[/red]")
        raise typer.Exit(1)
    if not sid:
        rprint("[red]Configure STEAM_ID no .env ou passe --steam-id[/red]")
        raise typer.Exit(1)

    with LeetifyClient(settings.leetify_api_key, cache_dir=settings.leetify_cache_dir) as client:
        rprint("[yellow]Buscando dados do Leetify...[/yellow]")

        raw_profile = client.get_profile(sid, force=force)
        profile = LeetifyProfile.from_api(raw_profile)

        raw_matches = client.get_matches(sid, force=force)
        matches = parse_matches(raw_matches, sid)[:limit]

        if not matches:
            rprint("[red]Nenhuma partida encontrada no Leetify.[/red]")
            raise typer.Exit(1)

        rprint(f"\n[bold green]{profile.name}[/bold green] — {len(matches)} partidas analisadas\n")

        # ── Performance Summary ──
        summary = compute_performance_summary(matches)
        trend = detect_trend(matches)
        trend_emoji = {"improving": "^", "declining": "v", "stable": "~"}.get(trend, "~")

        perf_table = Table(title="Performance", show_header=True, header_style="bold cyan")
        perf_table.add_column("Metrica")
        perf_table.add_column("Valor", justify="right")
        for label, val in [
            ("K/D", f"{summary['kd_ratio']:.2f}"),
            ("HS%", f"{summary['avg_hs_pct']:.1f}%"),
            ("ADR", f"{summary['avg_adr']:.0f}"),
            ("Win Rate", f"{summary['win_rate']:.0f}%"),
            ("Avg Kills", f"{summary['avg_kills']:.1f}"),
            (f"Tendencia ({trend_emoji})", trend),
        ]:
            perf_table.add_row(label, val)
        console.print(perf_table)

        # ── Ratings ──
        ratings_table = Table(title="Leetify Ratings", show_header=True, header_style="bold cyan")
        ratings_table.add_column("Categoria")
        ratings_table.add_column("Profile", justify="right")
        ratings_table.add_column("Avg Recente", justify="right")
        for area in ("aim", "positioning", "utility"):
            profile_val = getattr(profile.ratings, area)
            avg_val = summary.get(f"avg_{area}_rating", 0)
            color = "green" if avg_val >= 60 else "yellow" if avg_val >= 40 else "red"
            ratings_table.add_row(
                area.capitalize(),
                f"{profile_val:.0f}",
                f"[{color}]{avg_val:.0f}[/{color}]",
            )
        console.print(ratings_table)

        # ── Duels & Clutches ──
        duels = compute_opening_duel_stats(matches)
        clutches = compute_clutch_stats(matches)
        trades = compute_trade_efficiency(matches)

        duels_table = Table(title="Duels & Clutches", show_header=True, header_style="bold cyan")
        duels_table.add_column("Metrica")
        duels_table.add_column("Valor", justify="right")
        if duels:
            duels_table.add_row("Opening Duel Win%", f"{duels['win_rate']:.0f}%")
            duels_table.add_row("Opening Kills/Match", f"{duels['per_match_avg']:.1f}")
        if clutches:
            duels_table.add_row("Clutch Rate", f"{clutches['success_rate']:.0f}%")
            duels_table.add_row("Clutch Wins", f"{clutches['clutch_wins']}")
        if trades:
            duels_table.add_row("Trade K/D", f"{trades['trade_ratio']:.2f}")
        console.print(duels_table)

        # ── Fraquezas e Dicas ──
        tips = generate_improvement_tips(profile, matches)
        tip_text = "\n".join(f"  -> {t}" for t in tips)
        console.print(Panel(tip_text, title="Conselhos", border_style="yellow"))

        # ── Salvar HTML ──
        if save:
            settings.ensure_dirs()
            from cs2_coach.visualization.leetify_charts import (
                create_rating_radar, create_rating_progression,
                create_performance_dashboard, create_duels_chart,
            )

            rating_prog_df = analyze_rating_progression(matches)
            prog_df = to_progression_df(matches)

            figs = {
                "radar": create_rating_radar(profile),
                "rating_progression": create_rating_progression(rating_prog_df),
                "performance": create_performance_dashboard(prog_df),
                "duels": create_duels_chart(matches),
            }

            out_path = settings.processed_dir / "leetify_report.html"
            _export_leetify_html(profile, summary, tips, figs, out_path)
            rprint(f"\n[green]Relatorio salvo em {out_path}[/green]")


def _export_leetify_html(
    profile, summary: dict, tips: list[str], figs: dict, output_path: Path
) -> None:
    """Gera relatório HTML standalone com charts Plotly embeddados."""
    import plotly.io as pio

    charts_html = ""
    for name, fig in figs.items():
        charts_html += f'<div class="chart">{pio.to_html(fig, full_html=False, include_plotlyjs="cdn")}</div>\n'

    tips_html = "".join(f"<li>{t}</li>" for t in tips)

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>CS2 Coach — Leetify Report — {profile.name}</title>
<style>
  body {{ font-family: 'Segoe UI', sans-serif; background: #1a1b26; color: #c0caf5; margin: 0; padding: 20px; }}
  h1 {{ color: #7aa2f7; border-bottom: 2px solid #3b4261; padding-bottom: 10px; }}
  h2 {{ color: #bb9af7; margin-top: 30px; }}
  .metrics {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; margin: 20px 0; }}
  .metric {{ background: #24283b; border-radius: 8px; padding: 15px; text-align: center; }}
  .metric .value {{ font-size: 2em; font-weight: bold; color: #7aa2f7; }}
  .metric .label {{ color: #565f89; font-size: 0.9em; }}
  .chart {{ margin: 20px 0; background: #24283b; border-radius: 8px; padding: 10px; }}
  .tips {{ background: #24283b; border-radius: 8px; padding: 20px; margin: 20px 0; }}
  .tips li {{ margin: 8px 0; line-height: 1.5; }}
  .footer {{ text-align: center; color: #565f89; margin-top: 40px; padding: 20px; }}
</style>
</head>
<body>
<h1>CS2 Coach — {profile.name}</h1>
<p>Premier Rating: {profile.premier_rating:,} | Partidas: {summary.get('matches_played', 0)}</p>

<div class="metrics">
  <div class="metric"><div class="value">{summary.get('kd_ratio', 0):.2f}</div><div class="label">K/D</div></div>
  <div class="metric"><div class="value">{summary.get('avg_hs_pct', 0):.1f}%</div><div class="label">HS%</div></div>
  <div class="metric"><div class="value">{summary.get('avg_adr', 0):.0f}</div><div class="label">ADR</div></div>
  <div class="metric"><div class="value">{summary.get('win_rate', 0):.0f}%</div><div class="label">Win Rate</div></div>
  <div class="metric"><div class="value">{profile.ratings.aim:.0f}</div><div class="label">Aim</div></div>
  <div class="metric"><div class="value">{profile.ratings.positioning:.0f}</div><div class="label">Positioning</div></div>
  <div class="metric"><div class="value">{profile.ratings.utility:.0f}</div><div class="label">Utility</div></div>
</div>

<h2>Charts</h2>
{charts_html}

<h2>Conselhos de Melhoria</h2>
<div class="tips"><ul>{tips_html}</ul></div>

<div class="footer">Gerado por cs2-coach | Dados: Leetify API</div>
</body>
</html>"""

    output_path.write_text(html)


@maps_app.command("download")
def maps_download(
    map_names: Optional[list[str]] = typer.Argument(
        None, help="Mapas para baixar (ex: de_dust2 de_mirage). Padrão: todos configurados."
    ),
) -> None:
    """
    Baixa imagens de radar dos mapas a partir do repositório público do CS2.

    As imagens são salvas em data/maps/radar/<map_name>.png
    Fonte: GitHub csgo-overviews ou resources CS2 públicos.
    """
    import httpx
    from cs2_coach.analysis.grenades import MAP_CONFIGS

    target_maps = map_names or list(MAP_CONFIGS.keys())
    out_dir = settings.maps_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    # Repositório público com imagens de radar (PNG 1024x1024)
    BASE_URL = "https://raw.githubusercontent.com/akiver/cs-map-overviews/main/cs2"

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for map_name in target_maps:
            out_path = out_dir / f"{map_name}.png"
            if out_path.exists():
                rprint(f"[dim]{map_name}: já existe, pulando.[/dim]")
                continue
            try:
                url = f"{BASE_URL}/{map_name}.png"
                resp = client.get(url)
                resp.raise_for_status()
                out_path.write_bytes(resp.content)
                rprint(f"[green]✓[/green] {map_name}")
            except Exception as e:
                rprint(f"[red]✗[/red] {map_name}: {e}")


if __name__ == "__main__":
    app()
