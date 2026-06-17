"""
Gerador de relatório HTML/Markdown do jogador.

Consolida todas as análises em um relatório legível:
- Resumo executivo (score, KD, HS%, rating)
- Seção de mira: progressão, armas, recomendações
- Seção de granadas: mapas com heatmaps, spots recomendados
- Roadmap de treino personalizado
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from cs2_coach.ml.aim_model import AimReport


console = Console()


def print_aim_report(report: AimReport, player_name: str = "Jogador") -> None:
    """Imprime o relatório de mira no terminal com Rich."""

    trend_icon = {
        "improving": "📈",
        "stable":    "➡️",
        "declining": "📉",
    }.get(report.trend, "—")

    # Painel principal
    console.print(
        Panel(
            f"[bold yellow]CS2 Coach — Relatório de {player_name}[/bold yellow]\n"
            f"[dim]{datetime.now().strftime('%Y-%m-%d %H:%M')}[/dim]",
            style="bold blue",
        )
    )

    # Scores
    table = Table(box=box.ROUNDED, show_header=True, header_style="bold cyan")
    table.add_column("Métrica", style="dim", width=28)
    table.add_column("Valor", justify="right")

    score_color = "green" if report.overall_score >= 60 else "yellow" if report.overall_score >= 40 else "red"
    table.add_row("Overall Aim Score", f"[{score_color}]{report.overall_score:.1f}/100[/{score_color}]")
    table.add_row("Headshot %", f"{report.hs_pct:.1f}%")
    table.add_row("K/D Ratio", f"{report.kd_ratio:.2f}")
    table.add_row("Crosshair Placement", f"{report.crosshair_placement_score:.1f}/100")
    table.add_row("Tendência", f"{trend_icon} {report.trend}")
    table.add_row("Melhor arma", report.top_weapon or "—")
    table.add_row("Arma p/ melhorar", report.weakest_weapon or "—")

    console.print(table)

    # Recomendações
    if report.recommendations:
        console.print("\n[bold cyan]Recomendações de Treino:[/bold cyan]")
        for i, rec in enumerate(report.recommendations, 1):
            console.print(f"  [yellow]{i}.[/yellow] {rec}")


def export_html_report(
    report: AimReport,
    output_path: Path,
    player_name: str = "Jogador",
    grenade_figs: list | None = None,
) -> None:
    """
    Exporta relatório como HTML standalone com gráficos Plotly embutidos.

    Args:
        report: AimReport gerado pelo aim_model
        output_path: Caminho de saída (.html)
        player_name: Nome do jogador
        grenade_figs: Lista de figuras Plotly das granadas para embutir
    """
    try:
        import plotly.io as pio
    except ImportError:
        print("[warn] plotly não instalado, pulando export HTML.")
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    score_color = "#2ecc71" if report.overall_score >= 60 else "#f39c12" if report.overall_score >= 40 else "#e74c3c"

    figs_html = ""
    if grenade_figs:
        for fig in grenade_figs:
            figs_html += pio.to_html(fig, full_html=False, include_plotlyjs=False)

    recs_html = "".join(
        f"<li>{rec}</li>" for rec in report.recommendations
    )

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<title>CS2 Coach — {player_name}</title>
<script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
<style>
  body {{ background: #0f0f1a; color: #e0e0e0; font-family: 'Segoe UI', sans-serif; margin: 0; padding: 20px; }}
  h1 {{ color: #f39c12; }} h2 {{ color: #3498db; border-bottom: 1px solid #333; padding-bottom: 4px; }}
  .metrics {{ display: flex; gap: 16px; flex-wrap: wrap; margin: 16px 0; }}
  .card {{ background: #1a1a2e; border-radius: 8px; padding: 16px; min-width: 140px; text-align: center; }}
  .card .value {{ font-size: 2em; font-weight: bold; }}
  .card .label {{ color: #888; font-size: 0.85em; }}
  .recs {{ background: #1a1a2e; border-radius: 8px; padding: 16px; }}
  .recs li {{ margin: 8px 0; line-height: 1.5; }}
  .plots {{ display: flex; flex-wrap: wrap; gap: 12px; }}
  footer {{ margin-top: 40px; color: #555; font-size: 0.8em; }}
</style>
</head>
<body>
<h1>🎯 CS2 Coach — {player_name}</h1>
<p style="color:#888">{now}</p>

<h2>Performance Geral</h2>
<div class="metrics">
  <div class="card"><div class="value" style="color:{score_color}">{report.overall_score:.0f}</div><div class="label">Aim Score</div></div>
  <div class="card"><div class="value">{report.hs_pct:.1f}%</div><div class="label">HS %</div></div>
  <div class="card"><div class="value">{report.kd_ratio:.2f}</div><div class="label">K/D</div></div>
  <div class="card"><div class="value">{report.crosshair_placement_score:.0f}</div><div class="label">Placement</div></div>
</div>

<h2>Recomendações de Treino</h2>
<div class="recs"><ol>{recs_html}</ol></div>

<h2>Mapas de Granadas</h2>
<div class="plots">{figs_html}</div>

<footer>Gerado por cs2-coach &bull; open-source &bull; dalbs playground</footer>
</body>
</html>"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"[ok] Relatório exportado: {output_path}")
