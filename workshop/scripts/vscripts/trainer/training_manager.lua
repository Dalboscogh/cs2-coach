-- training_manager.lua
-- Orquestrador central do mapa de treino
--
-- Gerencia:
--   - Qual modo está ativo por jogador (grenade_guided, lineup_creator, prefire)
--   - Binds de tecla → ações
--   - Seleção de mapa dentro do trainer
--   - Hook nos eventos do CS2 (player_use, player_spawn, etc.)
--
-- Para ativar no Hammer:
--   Entity: logic_script
--   Keyvalue: vscripts = trainer/training_manager
--   + Um trigger_multiple ou func_button para cada "botão" de seleção no lobby
--
-- Binds recomendados para o jogador (adicionar em autoexec):
--   bind "e"     "use"                  (padrão CS2)
--   bind "f"     "+cs2trainer_save"     (customizado via ConVar ou Panorama)
--   bind "r"     "+cs2trainer_reset"
--   bind "t"     "+cs2trainer_toggle"

local GrenadeCalc   = require("trainer/grenade_calc")
local Visual        = require("trainer/visual")
local LineupCreator = require("trainer/lineup_creator")
local MapData       = require("trainer/map_data")

local TrainingManager = {}

-- ────────────────────────────────────────────────────────
--  Estado global
-- ────────────────────────────────────────────────────────

-- Modo ativo por jogador
-- "lobby" | "grenade_guided" | "lineup_creator" | "prefire"
local _mode     = {}   -- [playerSlot] = mode
local _mapArea  = {}   -- [playerSlot] = "de_inferno" etc.
local _guideIdx = {}   -- [playerSlot] = índice no MapData atual (modo guided)

-- Área de mapa atualmente carregada (toda sessão)
TrainingManager.currentMapArea = "de_inferno"

-- ────────────────────────────────────────────────────────
--  Entry point — chamado pelo CS2 ao carregar o mapa
-- ────────────────────────────────────────────────────────

function Activate()
    print("[CS2 Coach] Training Manager carregado.")
    ListenToGameEvent("player_spawn",        OnPlayerSpawn,    "TrainingManager")
    ListenToGameEvent("player_use",          OnPlayerUse,      "TrainingManager")
    ListenToGameEvent("cs_round_start",      OnRoundStart,     "TrainingManager")
end

-- ────────────────────────────────────────────────────────
--  Eventos do CS2
-- ────────────────────────────────────────────────────────

function OnRoundStart(event)
    -- Limpar todos os overlays visuais no início de cada round
    Visual.ClearAll()
end

function OnPlayerSpawn(event)
    local player = GetPlayerFromUserID(event.userid)
    if not player or not IsValidEntity(player) then return end

    local slot = player:GetPlayerSlot()
    if not _mode[slot] then
        _mode[slot]    = "lobby"
        _mapArea[slot] = TrainingManager.currentMapArea
    end

    -- Dar armas de treino básicas
    player:GiveNamedItem("weapon_smokegrenade")
    player:GiveNamedItem("weapon_flashbang")
    player:GiveNamedItem("weapon_hegrenade")
    player:GiveNamedItem("weapon_molotov")
    player:GiveNamedItem("weapon_ak47")

    if _mode[slot] == "lobby" then
        TrainingManager.ShowLobbyMenu(player)
    end
end

function OnPlayerUse(event)
    local player = GetPlayerFromUserID(event.userid)
    if not player or not IsValidEntity(player) then return end

    local slot = player:GetPlayerSlot()
    local mode = _mode[slot] or "lobby"

    if mode == "lineup_creator" then
        LineupCreator.OnUsePressed(player)
    elseif mode == "grenade_guided" then
        TrainingManager.OnGuidedUse(player)
    end
end

-- ────────────────────────────────────────────────────────
--  Lobby — menu de seleção
-- ────────────────────────────────────────────────────────

function TrainingManager.ShowLobbyMenu(player)
    Visual.ShowChat(player, "=== CS2 Coach — Treino ===")
    Visual.ShowChat(player, "Modos disponíveis:")
    Visual.ShowChat(player, "  [1] Treino de Granadas Guiado (lineups prontos)")
    Visual.ShowChat(player, "  [2] Criador de Lineup (marque throw + alvo)")
    Visual.ShowChat(player, "  [3] Pre-fire Trainer (em breve)")
    Visual.ShowChat(player, "Use os botões no mapa ou say !modo1 / !modo2 / !modo3")
end

-- ────────────────────────────────────────────────────────
--  Ativar modo por índice
-- ────────────────────────────────────────────────────────

function TrainingManager.SetMode(player, mode_name)
    local slot = player:GetPlayerSlot()
    _mode[slot] = mode_name

    Visual.ClearAll()

    if mode_name == "lineup_creator" then
        LineupCreator.InitPlayer(player)

    elseif mode_name == "grenade_guided" then
        _guideIdx[slot] = 1
        TrainingManager.ShowCurrentGuide(player)

    elseif mode_name == "lobby" then
        TrainingManager.ShowLobbyMenu(player)
    end
end

-- ────────────────────────────────────────────────────────
--  Modo Guiado — exibe lineup a lineup da biblioteca
-- ────────────────────────────────────────────────────────

function TrainingManager.ShowCurrentGuide(player)
    local slot   = player:GetPlayerSlot()
    local mapName = _mapArea[slot] or TrainingManager.currentMapArea
    local lineups = MapData.GetLineups(mapName)

    if #lineups == 0 then
        Visual.ShowChat(player, "Sem lineups cadastrados para " .. mapName)
        return
    end

    local idx    = math.max(1, math.min(_guideIdx[slot] or 1, #lineups))
    local lineup = lineups[idx]

    -- Exibir informações
    Visual.ShowChat(player, string.format(
        "[%d/%d] %s — %s (%s, dif.%d)",
        idx, #lineups,
        lineup.name, lineup.description,
        lineup.grenade:upper(), lineup.difficulty
    ))

    -- Marcadores no mundo
    Visual.DrawThrowMarker(lineup.throw_pos, "AQUI (" .. lineup.throw_type .. ")")
    Visual.DrawTargetMarker(lineup.target_pos, lineup.name)

    -- Calcular e exibir arco
    local speed = (lineup.throw_type == "jump")
        and GrenadeCalc.THROW_SPEED_JUMP
        or  GrenadeCalc.THROW_SPEED_POWER

    local result, err = GrenadeCalc.SolveThrowAngle(
        lineup.throw_pos, lineup.target_pos, speed
    )

    if result then
        -- Trajetória calculada
        local vel = GrenadeCalc.AimAngleToVelocity(
            result.low.pitch, result.low.yaw, speed
        )
        local arc, _ = GrenadeCalc.SimulateTrajectory(lineup.throw_pos, vel)
        Visual.DrawTrajectoryArc(arc, Visual.COLOR_ARC_LOW, 10)

        -- Teleportar jogador para posição de lançamento
        player:SetAbsOrigin(lineup.throw_pos)

        -- Mostrar ponto de mira
        local eyePos  = player:EyePosition()
        local aimPt   = GrenadeCalc.GetAimWorldPoint(eyePos, result.low.pitch, result.low.yaw, 200)
        Visual.SpawnAimHint(aimPt, "guide_aim_" .. slot)

        Visual.ShowStatus(player,
            string.format("Aponte para o marcador → pitch %.1f°", result.low.pitch),
            { r = 100, g = 255, b = 200 }
        )
    else
        Visual.ShowChat(player, "Aviso: " .. (err or "cálculo falhou"))
    end

    Visual.ShowChat(player, "E=próximo  Q=anterior  R=voltar ao lobby")
end

function TrainingManager.OnGuidedUse(player)
    local slot = player:GetPlayerSlot()
    local mapName = _mapArea[slot] or TrainingManager.currentMapArea
    local lineups = MapData.GetLineups(mapName)

    _guideIdx[slot] = (_guideIdx[slot] or 1) % #lineups + 1
    Visual.ClearAll()
    TrainingManager.ShowCurrentGuide(player)
end

-- ────────────────────────────────────────────────────────
--  Chat commands (!modo1, !modo2, etc.)
-- ────────────────────────────────────────────────────────

function OnPlayerChat(event)
    local player = GetPlayerFromUserID(event.userid)
    if not player then return end

    local msg = event.text:lower():gsub("%s+", "")

    if msg == "!modo1" then
        TrainingManager.SetMode(player, "grenade_guided")
    elseif msg == "!modo2" then
        TrainingManager.SetMode(player, "lineup_creator")
    elseif msg == "!modo3" then
        Visual.ShowChat(player, "Pre-fire em desenvolvimento. Em breve!")
    elseif msg == "!lobby" or msg == "!menu" then
        TrainingManager.SetMode(player, "lobby")
    elseif msg == "!reset" or msg == "!r" then
        local slot = player:GetPlayerSlot()
        if _mode[slot] == "lineup_creator" then
            LineupCreator.Reset(player)
        end
    elseif msg == "!salvar" or msg == "!save" then
        local slot = player:GetPlayerSlot()
        if _mode[slot] == "lineup_creator" then
            LineupCreator.SaveLineup(player)
        end
    elseif msg == "!arco" or msg == "!arc" then
        local slot = player:GetPlayerSlot()
        if _mode[slot] == "lineup_creator" then
            LineupCreator.ToggleArc(player)
        end
    elseif msg == "!tipo" or msg == "!throw" then
        local slot = player:GetPlayerSlot()
        if _mode[slot] == "lineup_creator" then
            LineupCreator.CycleThrowType(player)
        end
    elseif msg:sub(1,5) == "!mapa" then
        local mapname = msg:sub(6)
        if MapData.GetLineups(mapname) then
            local slot = player:GetPlayerSlot()
            _mapArea[slot] = mapname
            TrainingManager.currentMapArea = mapname
            Visual.ShowChat(player, "Área trocada para: " .. mapname)
        end
    end
end

ListenToGameEvent("player_say", OnPlayerChat, "TrainingManager")

return TrainingManager
