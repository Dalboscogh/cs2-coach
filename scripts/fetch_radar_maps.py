"""
Script rápido para baixar imagens de radar sem precisar da CLI completa.
Útil para bootstrap antes de instalar o pacote.

Uso:
  python scripts/fetch_radar_maps.py
  python scripts/fetch_radar_maps.py de_dust2 de_mirage
"""

import sys
from pathlib import Path

# Adiciona a raiz ao path
sys.path.insert(0, str(Path(__file__).parent.parent))

MAPS = [
    "de_dust2",
    "de_mirage",
    "de_inferno",
    "de_nuke",
    "de_ancient",
    "de_anubis",
    "de_vertigo",
    "de_overpass",
]

BASE_URL = "https://raw.githubusercontent.com/akiver/cs-map-overviews/main/cs2"
OUT_DIR = Path("data/maps/radar")


def main() -> None:
    import httpx

    maps = sys.argv[1:] or MAPS
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for map_name in maps:
            out_path = OUT_DIR / f"{map_name}.png"
            if out_path.exists():
                print(f"skip  {map_name} (já existe)")
                continue
            try:
                resp = client.get(f"{BASE_URL}/{map_name}.png")
                resp.raise_for_status()
                out_path.write_bytes(resp.content)
                print(f"ok    {map_name}")
            except Exception as e:
                print(f"fail  {map_name}: {e}")


if __name__ == "__main__":
    main()
