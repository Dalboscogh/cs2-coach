# Configuração do Mapa no Hammer (CS2 SDK)

## 1. Instalar o CS2 SDK
Steam → Biblioteca → Ferramentas → **Counter-Strike 2 Workshop Tools**

## 2. Estrutura de arquivos

Copiar os scripts para:
```
Counter-Strike Global Offensive/
└── game/csgo/
    └── scripts/vscripts/trainer/
        ├── main.lua
        ├── training_manager.lua
        ├── lineup_creator.lua
        ├── grenade_calc.lua
        ├── visual.lua
        └── map_data.lua
```

## 3. Entidades obrigatórias no mapa

### `logic_script` — carrega o VScript
```
classname: logic_script
vscripts:  trainer/main
```

### `info_player_terrorist` e `info_player_counterterrorist`
Pelo menos um de cada para spawn do jogador.

### `cs_player_manager` (já existe por padrão)

### `game_player_equip` — equipar granadas no spawn
```
classname:  game_player_equip
weapon_smokegrenade: 1
weapon_flashbang: 1
weapon_hegrenade: 1
weapon_molotov: 1
```
Conectar output: `logic_script → OnEntitySpawned → game_player_equip → TriggerForAllPlayers`

## 4. Botões de seleção de modo (opcional, mas recomendado)

Para cada botão no lobby, usar um `func_button`:
```
classname:     func_button
OutputOnPressed: logic_script → RunScriptCode → TrainingManager.SetMode(activator, "lineup_creator")
```

## 5. Áreas de mapa

Você pode:

### Opção A — Recriar áreas dentro do mesmo mapa
Construir no Hammer as áreas relevantes de cada mapa oficial (Banana do Inferno, Long do Dust2, etc.)
usando os assets oficiais do CS2 (disponíveis no Asset Browser do SDK).

**Vantagem:** auto-contido, funciona no workshop.
**Desvantagem:** muito trabalho, mas é o que mapas como Yprac fazem.

### Opção B — `changelevel` para mapa oficial + VScript addon
No lobby, um botão que faz `changelevel de_inferno` com o VScript carregado como addon.
Requer `mapload` scripting — mais complexo.

**Recomendação:** começar com Opção A para 2-3 áreas menores (banana, long A, mid) e expandir.

## 6. Configurar cheats para debug overlay

No modo workshop (servidor local):
```
sv_cheats 1      ← necessário para DebugDraw* funcionar
sv_lan 1
```

## 7. Publish no Workshop
Steam → CS2 Workshop → Upload Map
Usar a ferramenta de upload do SDK (menu `Hammer → Publish to Workshop`).

## 8. Fluxo de desenvolvimento recomendado

1. Criar mapa básico: spawn + lobby + uma área (banana do Inferno)
2. Testar VScript com `!modo2` (lineup creator) e verificar se os DebugDraw aparecem
3. Calibrar coordenadas em `map_data.lua` usando o Lineup Creator:
   - No jogo: `getpos` no console → anotar a coordenada
   - Ou: marcar via Lineup Creator e copiar do console
4. Adicionar mais áreas e lineups
5. Publicar versão beta no Workshop

## 9. Comandos úteis para desenvolvimento

```
sv_cheats 1
getpos              ← mostra posição e ângulo atual do jogador
noclip              ← voar pelo mapa para posicionar câmera
script_reload       ← recarregar todos os VScripts sem reiniciar
script TrainingManager.SetMode(GetListenServerHost(), "lineup_creator")
script LineupCreator.Reset(GetListenServerHost())
```
