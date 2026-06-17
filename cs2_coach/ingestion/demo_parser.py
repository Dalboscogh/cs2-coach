"""
Parser de demos CS2 (.dem).

Usa demoparser2 (bindings Rust/Go, extremamente rápido) para extrair:
- Eventos de granadas (lançamento + detonação + dano)
- Eventos de kills (com crosshair placement, headshot, weapon)
- Ticks de posição do player (para análise de movimento/mira)
- Dados de round (economy, outcome)

Referência: https://github.com/markus-wa/demoinfocs-golang
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd


# Eventos que queremos extrair de cada demo
_GRENADE_EVENTS = [
    "smokegrenade_detonate",
    "smokegrenade_expired",
    "flashbang_detonate",
    "hegrenade_detonate",
    "molotov_detonate",
    "inferno_startburn",
    "inferno_expire",
    "cs_round_start",
    "cs_round_end",
    "player_death",
    "weapon_fire",
]

_KILL_EVENTS = [
    "player_death",
]

_WANTED_TICKS_PROPS = [
    "X", "Y", "Z",
    "pitch", "yaw",
    "health", "armor",
    "active_weapon_name",
    "is_alive",
    "team_num",
]


@dataclass
class DemoData:
    """Dados extraídos de uma única demo."""

    demo_path: Path
    map_name: str = ""
    grenades: pd.DataFrame = field(default_factory=pd.DataFrame)
    kills: pd.DataFrame = field(default_factory=pd.DataFrame)
    rounds: pd.DataFrame = field(default_factory=pd.DataFrame)
    ticks: pd.DataFrame = field(default_factory=pd.DataFrame)  # amostrado, não todos os ticks

    @property
    def match_id(self) -> str:
        return self.demo_path.stem


def parse_demo(demo_path: Path, target_steam_id: str = "", tick_sample: int = 16) -> DemoData:
    """
    Parseia uma demo e retorna DemoData com os dataframes relevantes.

    Args:
        demo_path: Caminho para o arquivo .dem
        target_steam_id: SteamID64 do jogador alvo (filtra dados). Se vazio, retorna todos.
        tick_sample: 1-em-N ticks para extrair posição (16 = ~1 sample/s a 64Hz)

    Returns:
        DemoData com granadas, kills, rounds e ticks amostrados.
    """
    try:
        from demoparser2 import DemoParser  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "demoparser2 não instalado. Rode: pip install demoparser2"
        ) from e

    parser = DemoParser(str(demo_path))

    # Header (map name)
    header = parser.parse_header()
    map_name = header.get("map_name", "unknown")

    # --- Granadas ---
    grenade_events = [
        "smokegrenade_detonate",
        "flashbang_detonate",
        "hegrenade_detonate",
        "molotov_detonate",
    ]
    grenade_dfs = []
    for event_name in grenade_events:
        try:
            df = parser.parse_event(event_name, player=["team_num", "name"], other=["X", "Y", "Z"])
            if df is not None and not df.empty:
                df["event_type"] = event_name
                grenade_dfs.append(df)
        except Exception:
            pass

    grenades = pd.concat(grenade_dfs, ignore_index=True) if grenade_dfs else pd.DataFrame()

    if not grenades.empty and target_steam_id:
        # demoparser2 usa user_steamid como coluna
        col = "user_steamid" if "user_steamid" in grenades.columns else "steamid"
        if col in grenades.columns:
            grenades = grenades[grenades[col].astype(str) == str(target_steam_id)]

    # --- Kills ---
    try:
        kills = parser.parse_event(
            "player_death",
            player=["team_num", "name"],
            other=["headshot", "weapon", "attacker_name", "attacker_steamid", "user_steamid"],
        )
        if kills is None:
            kills = pd.DataFrame()
    except Exception:
        kills = pd.DataFrame()

    if not kills.empty and target_steam_id:
        # Filtrar kills onde o jogador alvo é o atacante
        if "attacker_steamid" in kills.columns:
            kills = kills[kills["attacker_steamid"].astype(str) == str(target_steam_id)]

    # --- Rounds ---
    try:
        rounds = parser.parse_event("round_end", other=["winner", "reason", "legacy"])
        if rounds is None:
            rounds = pd.DataFrame()
    except Exception:
        rounds = pd.DataFrame()

    # --- Ticks de posição (amostrado) ---
    try:
        ticks = parser.parse_ticks(
            _WANTED_TICKS_PROPS,
            ticks=None,  # todos; filtraremos depois
        )
        if ticks is not None and not ticks.empty:
            # Amostrar 1-em-N ticks
            ticks = ticks[ticks["tick"] % tick_sample == 0].copy()
            if target_steam_id and "steamid" in ticks.columns:
                ticks = ticks[ticks["steamid"].astype(str) == str(target_steam_id)]
        else:
            ticks = pd.DataFrame()
    except Exception:
        ticks = pd.DataFrame()

    return DemoData(
        demo_path=demo_path,
        map_name=map_name,
        grenades=grenades,
        kills=kills,
        rounds=rounds,
        ticks=ticks,
    )


def parse_demos_dir(
    demos_dir: Path,
    target_steam_id: str = "",
    glob: str = "*.dem",
) -> list[DemoData]:
    """Parseia todas as demos em um diretório."""
    demos = sorted(demos_dir.glob(glob))
    if not demos:
        raise FileNotFoundError(f"Nenhuma demo encontrada em {demos_dir} com padrão '{glob}'")

    results = []
    for demo_path in demos:
        try:
            data = parse_demo(demo_path, target_steam_id=target_steam_id)
            results.append(data)
        except Exception as e:
            print(f"[warn] Falha ao parsear {demo_path.name}: {e}")

    return results


def concat_demo_data(demos: list[DemoData]) -> dict[str, pd.DataFrame]:
    """Concatena dados de múltiplas demos em DataFrames únicos."""

    def _concat(attr: str) -> pd.DataFrame:
        dfs = []
        for d in demos:
            df = getattr(d, attr)
            if not df.empty:
                df = df.copy()
                df["match_id"] = d.match_id
                df["map_name"] = d.map_name
                dfs.append(df)
        return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()

    return {
        "grenades": _concat("grenades"),
        "kills": _concat("kills"),
        "rounds": _concat("rounds"),
        "ticks": _concat("ticks"),
    }
