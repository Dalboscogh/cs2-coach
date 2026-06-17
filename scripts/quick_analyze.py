"""
Análise rápida — processa todas as demos em data/demos/ e imprime resumo.

Não precisa da CLI instalada. Útil para exploração inicial.

Uso:
  python scripts/quick_analyze.py
  python scripts/quick_analyze.py data/demos/minha_partida.dem
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from cs2_coach.ingestion.demo_parser import parse_demo, parse_demos_dir, concat_demo_data
from cs2_coach.analysis.grenades import (
    add_radar_coords, cluster_grenade_spots, get_top_spots, summarize_grenades
)
from cs2_coach.analysis.aim import (
    compute_headshot_rate, compute_weapon_distribution,
    hltv_rating_approx, compute_aim_progression,
)


def main() -> None:
    args = sys.argv[1:]

    # Resolver demos a parsear
    if args:
        paths = [Path(a) for a in args]
        demos_dir = paths[0].parent if paths[0].is_file() else paths[0]
        if paths[0].is_file():
            from dotenv import load_dotenv
            import os
            load_dotenv()
            steam_id = os.getenv("STEAM_ID", "")
            demo_data = [parse_demo(p, target_steam_id=steam_id) for p in paths]
        else:
            demo_data = parse_demos_dir(demos_dir)
    else:
        demos_dir = Path("data/demos")
        if not demos_dir.exists() or not list(demos_dir.glob("*.dem")):
            print(f"Nenhuma demo em {demos_dir}. Coloque arquivos .dem lá.")
            print("Para baixar demos do CS2: abra o jogo → Perfil → Partidas Recentes → Baixar Replay")
            sys.exit(1)

        from dotenv import load_dotenv
        import os
        load_dotenv()
        steam_id = os.getenv("STEAM_ID", "")
        demo_data = parse_demos_dir(demos_dir, target_steam_id=steam_id)

    print(f"\n{'='*50}")
    print(f"  {len(demo_data)} demo(s) parseada(s)")
    print(f"{'='*50}")

    data = concat_demo_data(demo_data)
    kills_df  = data["kills"]
    rounds_df = data["rounds"]
    grenades_df = data["grenades"]

    # --- Kills ---
    print(f"\n📊 KILLS: {len(kills_df)} total")
    if not kills_df.empty:
        hs = compute_headshot_rate(kills_df)
        print(f"   HS%: {hs.get('hs_percent_global', 0):.1f}%")

        weapons = compute_weapon_distribution(kills_df)
        if not weapons.empty:
            print("\n   Top armas:")
            for _, row in weapons.head(5).iterrows():
                print(f"   - {row['weapon']:<20} {row['kills']:>4} kills  "
                      f"{row.get('hs_pct', 0):.0f}% HS  "
                      f"{row.get('share_pct', 0):.0f}% share")

    rating = hltv_rating_approx(
        kills=len(kills_df),
        deaths=max(len(rounds_df) - len(kills_df), 0),
        rounds=max(len(rounds_df), 1),
    )
    print(f"\n   HLTV Rating (aprox): {rating:.2f}")

    # --- Granadas ---
    if not grenades_df.empty:
        print(f"\n💣 GRANADAS: {len(grenades_df)} total")
        summary = summarize_grenades(grenades_df)
        for _, row in summary.iterrows():
            print(f"   - {row['event_type']:<35} {row['total']:>4}x")

        # Spots por mapa
        for map_name in grenades_df.get("map_name", []).unique() if "map_name" in grenades_df.columns else []:
            map_g = grenades_df[grenades_df["map_name"] == map_name].copy()
            try:
                map_g = add_radar_coords(map_g, map_name)
                map_g = cluster_grenade_spots(map_g, map_name)
                spots = get_top_spots(map_g, top_n=5)
                print(f"\n   {map_name} — top spots:")
                for i, (_, s) in enumerate(spots.iterrows(), 1):
                    print(f"   {i}. ({s['center_x']:.0f}, {s['center_y']:.0f}) "
                          f"— {s['count']}x lançamentos")
            except Exception as e:
                print(f"   {map_name}: não foi possível calcular spots ({e})")

    print(f"\n{'='*50}")
    print("  Para relatório HTML: cs2coach analyze data/demos/")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
