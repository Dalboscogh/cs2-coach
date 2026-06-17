# cs2-coach — Especificação do Projeto

> Status: estrutura inicial criada, **não está no git ainda**
> Última atualização: 2026-05-26

---

## Visão Geral

Projeto pessoal de análise e treino de CS2 dividido em duas camadas:

1. **cs2-coach (Python)** — análise offline de demos: granadas, mira, progressão com ML
2. **CS2 Workshop Map (VScript/Lua)** — mapa de treino dentro do jogo com ferramenta de criação dinâmica de lineups

As duas camadas são independentes mas podem se integrar: o Python analisa demos e exporta dados que o workshop map pode carregar para personalizar o treino.

---

## Camada 1 — cs2-coach (Python)

### O que faz

Analisa arquivos `.dem` (replays do CS2) e gera:
- Heatmaps de granadas por mapa (smoke, flash, HE, molotov) sobre o radar
- Spots identificados por ML (DBSCAN clustering) dos seus lançamentos recorrentes
- Métricas de mira: HS%, K/D, crosshair placement score, HLTV Rating 2.0 aprox.
- Progressão temporal entre partidas
- Classificação de sessões (KMeans: abaixo do padrão / normal / em chamas)
- Recomendações de spots de granada pra treinar (RandomForest)
- Relatório HTML standalone

### Como funciona (fluxo offline)

```
Você joga uma partida no CS2
        ↓
CS2 salva .dem em:
C:\...\Counter-Strike Global Offensive\game\csgo\replays\
        ↓
Você copia o(s) .dem para  data/demos/
        ↓
make analyze   (ou abrir os notebooks Jupyter)
        ↓
Relatório em  data/processed/report.html
```

**Não existe integração em tempo real com o CS2.** Tudo é pós-jogo.

### Stack

- Python 3.13
- `demoparser2` — parser de demos CS2 (Rust/Go bindings, rápido)
- `pandas`, `numpy`, `polars` — data
- `scikit-learn` — DBSCAN, KMeans, RandomForest
- `plotly` — visualizações interativas + overlay no radar
- `httpx` — Steam API
- `typer` + `rich` — CLI
- `pydantic-settings` — config via `.env`
- `jupyter` — notebooks de exploração

### Estrutura de arquivos

```
cs2-coach/
├── cs2_coach/
│   ├── config.py                   # Settings via .env
│   ├── ingestion/
│   │   ├── demo_parser.py          # parse .dem → grenades/kills/ticks
│   │   └── steam_api.py            # stats globais via Steam API
│   ├── analysis/
│   │   ├── grenades.py             # world→radar coords, DBSCAN, summarize
│   │   └── aim.py                  # HS%, KD, crosshair placement, HLTV Rating
│   ├── ml/
│   │   ├── grenade_recommender.py  # RandomForest → spots pra treinar
│   │   └── aim_model.py            # KMeans sessões, trend, aim score, recomendações
│   ├── visualization/
│   │   └── heatmaps.py             # heatmaps Plotly sobre radar do mapa
│   ├── report/
│   │   └── generator.py            # HTML report + terminal Rich
│   └── cli.py                      # cs2coach analyze / steam / maps download
├── notebooks/
│   ├── 01_grenade_analysis.ipynb   # análise exploratória de granadas
│   └── 02_aim_analysis.ipynb       # análise de mira e progressão
├── scripts/
│   ├── fetch_radar_maps.py         # baixa PNGs dos radares (GitHub akiver)
│   └── quick_analyze.py            # análise rápida sem instalar o pacote
├── data/
│   ├── demos/                      # coloque os .dem aqui
│   ├── raw/                        # snapshots Steam API
│   ├── processed/                  # relatórios gerados
│   └── maps/radar/                 # PNGs dos radares 1024x1024
├── configs/
│   └── maps_config.json            # pos_x/pos_y/scale por mapa (8 mapas ativos)
├── .env.example                    # template de configuração
├── pyproject.toml                  # deps e build config
└── Makefile                        # install / analyze / maps / jupyter
```

### Setup inicial

```bash
cd /home/dalbs/cs2-coach
cp .env.example .env
# preencher: STEAM_API_KEY, STEAM_ID

make install          # cria .venv + instala deps
make maps             # baixa radares dos 8 mapas ativos
# colocar demos em data/demos/
make analyze          # gera relatório
```

### Módulos de ML

| Módulo | Algoritmo | Input | Output |
|---|---|---|---|
| `grenade_recommender.py` | RandomForest | spots clustered + round outcomes | spots recomendados (score + reason) |
| `aim_model.py` (classify) | KMeans (k=3) | kills_per_round, hs_pct por partida | label: abaixo / normal / em chamas |
| `analysis/grenades.py` | DBSCAN | posições radar_x/y de detonação | clusters de spots recorrentes |

**Limitação atual:** o modelo de recomendação fica fraco com poucos dados. Começa a ser útil com ~20+ demos.

### Coordenadas de mapa

Todos os 8 mapas ativos configurados com `pos_x`, `pos_y`, `scale` para converter coordenadas do mundo Hammer → pixels do radar 1024×1024.

Mapas: `de_dust2`, `de_mirage`, `de_inferno`, `de_nuke`, `de_ancient`, `de_anubis`, `de_vertigo`, `de_overpass`

### Integração futura com workshop map

- Python exporta `data/processed/my_spots.json` com spots do jogador + recomendações
- Workshop map lê o JSON (via arquivo em diretório compartilhado) e destaca os spots no mapa de treino
- Criaria um loop: joga → analisa → treina os spots recomendados → joga novamente

---

## Camada 2 — Workshop Map (CS2 VScript)

### O que é

Mapa de treino para o CS2 Workshop, estilo mapas da comunidade (DHL, Yprac, etc.), com:

- **Seletor de mapa:** escolhe área (Inferno, Dust2, Mirage, etc.) dentro do mapa
- **Modo Guiado:** exibe lineups prontos da biblioteca, um a um, com marcadores visuais e teleporte até a posição de lançamento
- **Lineup Creator:** ferramenta dinâmica para criar lineups novos (o diferencial)
- **Pre-fire Trainer:** (planejado, ainda não implementado)

### O Lineup Creator — diferencial central

Ferramenta interativa onde o jogador:

1. Fica onde quer lançar → pressiona **E** → marca posição A (throw origin)
2. Olha para onde quer que a granada caia → pressiona **E** → marca posição B (target)
3. O sistema resolve a **balística inversa**:
   - Equação: `h = d·tan(θ) - g·d² / (2·v²·cos²(θ))`
   - Devolve dois ângulos: arco baixo (mais direto) e arco alto (mais vertical)
4. Exibe:
   - **Arco azul** = trajetória arco baixo
   - **Arco vermelho** = trajetória arco alto
   - **Marcador branco** = ponto no mundo onde apontar o crosshair
   - **Pitch/Yaw exatos** no chat para referência
5. Comandos adicionais: `!arco` (toggle arco), `!tipo` (power/jump/lob), `!salvar` (copia dados pro console), `!reset`

Exemplo de uso: ficar na banana da Inferno, marcar a posição, olhar para o mid, marcar o alvo → sistema calcula o lineup do smoke mid.

### Stack

- **VScript (Lua)** — scripting nativo do CS2/Source 2
- **Hammer** (CS2 SDK) — editor de mapas
- `DebugDrawLine`, `DebugDrawSphere`, `DebugDrawText` — overlays visuais (requer `sv_cheats 1`)
- `prop_dynamic` spawn para hints persistentes sem cheats
- `ClientPrint` para feedback no HUD/chat

### Estrutura de arquivos

```
workshop/
├── scripts/vscripts/trainer/
│   ├── main.lua               # entry point (Hammer aponta aqui)
│   ├── training_manager.lua   # orquestrador: modos, eventos, chat commands
│   ├── lineup_creator.lua     # ferramenta de criação dinâmica de lineups
│   ├── grenade_calc.lua       # física: balística inversa + simulação de trajetória
│   ├── visual.lua             # marcadores, arcos, hints de mira, status HUD
│   └── map_data.lua           # biblioteca de lineups prontos por mapa
└── docs/
    └── HAMMER_SETUP.md        # instruções de entidades e configuração no Hammer
```

### Constantes de física (CS2)

| Tipo de lançamento | Velocidade inicial |
|---|---|
| Power throw (left click correndo) | ~1430 u/s |
| Jump throw (running + jump) | ~1050 u/s |
| Lob throw | ~600 u/s |
| Gravidade | 800 u/s² |

### Biblioteca de lineups (`map_data.lua`)

Lineups pré-configurados com posição de throw, posição alvo, tipo de lançamento e dificuldade (1-5).

Mapas cobertos atualmente: `de_inferno` (6 lineups), `de_dust2` (5), `de_mirage` (3), `de_nuke` (2)

**As coordenadas são aproximadas** — precisam ser calibradas usando `getpos` dentro do jogo ou o próprio Lineup Creator.

### Chat commands (in-game)

| Comando | Ação |
|---|---|
| `!modo1` | Treino guiado (lineups prontos) |
| `!modo2` | Lineup Creator |
| `!lobby` / `!menu` | Voltar ao lobby |
| `!reset` / `!r` | Resetar lineup creator |
| `!salvar` / `!save` | Salvar lineup atual no console |
| `!arco` | Toggle arco baixo/alto |
| `!tipo` | Ciclar tipo de lançamento |
| `!mapa <nome>` | Trocar área de mapa |

### Setup para rodar

1. Instalar CS2 Workshop Tools (Steam → Ferramentas)
2. Copiar `workshop/scripts/vscripts/trainer/*.lua` para `game/csgo/scripts/vscripts/trainer/`
3. Criar mapa no Hammer com entidade `logic_script` apontando para `trainer/main`
4. Adicionar `info_player_*` para spawn + `game_player_equip` para granadas
5. Rodar localmente com `sv_cheats 1`
6. Calibrar coordenadas em `map_data.lua`
7. Publicar no CS2 Workshop

Detalhes completos: `workshop/docs/HAMMER_SETUP.md`

---

## Roadmap / Próximos Passos

### Curto prazo (próxima sessão)
- [ ] Calibrar coordenadas reais em `map_data.lua` com `getpos` in-game
- [ ] Criar o mapa básico no Hammer: lobby + área da banana da Inferno
- [ ] Testar VScript localmente: lineup creator + modo guiado
- [ ] Instalar deps Python + testar com primeiras demos reais

### Médio prazo
- [ ] Pre-fire trainer (bots em posições conhecidas, jogador pratica pre-fire)
- [ ] Panorama UI (HUD mais polido sem precisar de `sv_cheats`)
- [ ] Exportar lineups criados para JSON persistente
- [ ] Integração Python → workshop: cs2-coach exporta `my_spots.json`, workshop carrega

### Longo prazo
- [ ] Publicar no CS2 Workshop (OS, alinha com princípio open-source do playground)
- [ ] Integração com Habitica: sessão de treino → completa daily / ganha XP
- [ ] Companion de análise pós-partida via Slack/Telegram com resumo automático
- [ ] Dataset pessoal com histórico de progressão suficiente pra ML ser realmente útil (~50+ demos)

---

## Referências técnicas

- [demoparser2](https://github.com/LaihoE/demoparser) — parser demos CS2
- [akiver/cs-map-overviews](https://github.com/akiver/cs-map-overviews) — radares PNG dos mapas
- [totalcsgo.com/blog/map-coordinates](https://totalcsgo.com/blog/map-coordinates) — pos_x/pos_y/scale por mapa
- CS2 VScript Docs: `game/csgo/scripts/vscripts/` no SDK + comunidade no GitHub
- Física de granadas Source 2: testada pela comunidade (valores aproximados, validar in-game)
