-- lineup_creator.lua
-- Ferramenta de criação de lineups dinâmicos
--
-- Fluxo de uso:
--   1. Jogador equipa a ferramenta (bind de tecla no training_manager)
--   2. Pressiona E (USE) para marcar POSIÇÃO DE LANÇAMENTO
--   3. Anda até onde quer marcar o ALVO, pressiona E novamente
--   4. Sistema calcula o ângulo ideal e exibe:
--      - Arco da trajetória (dois arcos: baixo e alto)
--      - Ponto de mira no mundo 3D (onde apontar o crosshair)
--      - Pitch/Yaw exatos para referência
--   5. Pressiona R para RESETAR e tentar outro lineup
--   6. Pressiona F para SALVAR o lineup com nome
--
-- Integração futura: salvar lineups em JSON →
-- cs2-coach Python pode ler e comparar com lineups de pros.

local GrenadeCalc  = require("trainer/grenade_calc")
local Visual       = require("trainer/visual")

local LineupCreator = {}

-- ────────────────────────────────────────────────────────
--  Estado da ferramenta por jogador
-- ────────────────────────────────────────────────────────

-- state: "idle" | "awaiting_throw" | "awaiting_target" | "showing_result"
local _state     = {}  -- [playerIndex] = state
local _throwPos  = {}  -- [playerIndex] = Vector
local _targetPos = {}  -- [playerIndex] = Vector
local _results   = {}  -- [playerIndex] = tabela de resultado

local THROW_TYPES = {
    power   = GrenadeCalc.THROW_SPEED_POWER,
    jump    = GrenadeCalc.THROW_SPEED_JUMP,
    lob     = GrenadeCalc.THROW_SPEED_LOB,
}

-- Tipo de lançamento ativo (pode ser trocado por bind)
local _throwType = {}  -- [playerIndex] = "power" | "jump" | "lob"

-- ────────────────────────────────────────────────────────
--  Inicializar estado do jogador
-- ────────────────────────────────────────────────────────

function LineupCreator.InitPlayer(player)
    local idx = player:GetPlayerSlot()
    _state[idx]     = "idle"
    _throwPos[idx]  = nil
    _targetPos[idx] = nil
    _results[idx]   = nil
    _throwType[idx] = "power"
    Visual.ShowChat(player, "Lineup Creator ativado. Pressione E para marcar posição de LANÇAMENTO.")
end

-- ────────────────────────────────────────────────────────
--  Ação principal: USE (tecla E) pressionada
-- ────────────────────────────────────────────────────────

function LineupCreator.OnUsePressed(player)
    local idx   = player:GetPlayerSlot()
    local state = _state[idx] or "idle"
    local pos   = player:GetAbsOrigin()

    if state == "idle" or state == "awaiting_throw" then
        -- Marcar posição de lançamento
        _throwPos[idx] = Vector(pos.x, pos.y, pos.z + 45)  -- offset ao nível dos olhos aprox.
        _state[idx]    = "awaiting_target"

        Visual.DrawThrowMarker(_throwPos[idx])
        Visual.ShowChat(player, "✓ Posição de LANÇAMENTO marcada. Agora vá até o ALVO e pressione E.")
        Visual.ShowStatus(player, "↓ Agora marque o ALVO (pressione E)", { r = 255, g = 200, b = 0 })

    elseif state == "awaiting_target" then
        -- Marcar alvo: raycast do ponto de visão do jogador para o mundo
        local eyePos  = player:EyePosition()
        local eyeAngles = player:EyeAngles()
        local forward = AnglesToVector(eyeAngles)
        local traceEnd = eyePos + forward * 4096

        local trace = TraceLine(eyePos, traceEnd, player)
        if trace.hit then
            _targetPos[idx] = trace.pos
        else
            -- Fallback: posição dos pés do jogador + offset
            _targetPos[idx] = Vector(pos.x, pos.y, pos.z)
        end

        _state[idx] = "showing_result"

        Visual.DrawTargetMarker(_targetPos[idx])
        Visual.ShowChat(player, "✓ ALVO marcado. Calculando lineup...")

        -- Calcular o lineup
        LineupCreator._Calculate(player)

    elseif state == "showing_result" then
        Visual.ShowChat(player, "Pressione R para resetar, F para salvar, T para trocar arco.")
    end
end

-- ────────────────────────────────────────────────────────
--  Calcular e exibir o resultado
-- ────────────────────────────────────────────────────────

function LineupCreator._Calculate(player)
    local idx      = player:GetPlayerSlot()
    local throwPos = _throwPos[idx]
    local targetPos = _targetPos[idx]
    local speed    = THROW_TYPES[_throwType[idx] or "power"]

    if not throwPos or not targetPos then
        Visual.ShowChat(player, "Erro: posições não marcadas.")
        return
    end

    local result, err = GrenadeCalc.SolveThrowAngle(throwPos, targetPos, speed)

    if not result then
        Visual.ShowChat(player, "⚠ " .. (err or "Alvo fora de alcance."))
        _state[idx] = "awaiting_throw"  -- reset para tentar de novo
        return
    end

    _results[idx] = result

    -- Calcular ponto de mira no mundo (para o arco baixo, mais comum)
    local eyePos  = player:EyePosition()
    local aimPointLow  = GrenadeCalc.GetAimWorldPoint(eyePos, result.low.pitch,  result.low.yaw,  200)
    local aimPointHigh = GrenadeCalc.GetAimWorldPoint(eyePos, result.high.pitch, result.high.yaw, 200)

    -- Simular trajetórias para desenhar os arcos
    local velLow  = GrenadeCalc.AimAngleToVelocity(result.low.pitch,  result.low.yaw,  speed)
    local velHigh = GrenadeCalc.AimAngleToVelocity(result.high.pitch, result.high.yaw, speed)

    local arcLow,  _ = GrenadeCalc.SimulateTrajectory(throwPos, velLow)
    local arcHigh, _ = GrenadeCalc.SimulateTrajectory(throwPos, velHigh)

    Visual.DrawTrajectoryArc(arcLow,  Visual.COLOR_ARC_LOW,  8)
    Visual.DrawTrajectoryArc(arcHigh, Visual.COLOR_ARC_HIGH, 8)

    -- Hint de mira — spawn do marcador visual onde apontar (arco baixo por padrão)
    Visual.SpawnAimHint(aimPointLow, "aim_" .. idx)

    -- Tempo de voo
    local flightTime = GrenadeCalc.EstimateFlightTime(
        result.horizontal_dist, result.low.pitch, speed
    )

    -- Exibir painel de informação
    Visual.ShowLineupInfo(throwPos, result, _throwType[idx])

    -- Chat detalhado
    Visual.ShowChat(player, string.format(
        "ARCO BAIXO — pitch: %.1f°  yaw: %.1f° | Voo: ~%.1fs",
        result.low.pitch, result.low.yaw, flightTime
    ))
    Visual.ShowChat(player, string.format(
        "ARCO ALTO  — pitch: %.1f°  yaw: %.1f° | Dist: %.0f u  Δh: %+.0f u",
        result.high.pitch, result.high.yaw,
        result.horizontal_dist, result.height_diff
    ))
    Visual.ShowStatus(player,
        string.format("Lineup pronto! R=reset  F=salvar  T=trocar arco"),
        { r = 0, g = 255, b = 150 }
    )
end

-- ────────────────────────────────────────────────────────
--  Alternar entre arco baixo e alto
-- ────────────────────────────────────────────────────────

function LineupCreator.ToggleArc(player)
    local idx    = player:GetPlayerSlot()
    local result = _results[idx]
    if not result then return end

    -- Descobrir qual arco está ativo (via hint)
    -- Toggle simples: mostrar o outro arco
    local eyePos = player:EyePosition()
    local speed  = THROW_TYPES[_throwType[idx] or "power"]
    local targetArc = result.high  -- mostra o alto

    local aimPoint = GrenadeCalc.GetAimWorldPoint(
        eyePos, targetArc.pitch, targetArc.yaw, 200
    )
    Visual.SpawnAimHint(aimPoint, "aim_" .. idx)

    Visual.ShowChat(player, string.format(
        "Arco ALTO — pitch: %.1f°  yaw: %.1f°",
        targetArc.pitch, targetArc.yaw
    ))
end

-- ────────────────────────────────────────────────────────
--  Trocar tipo de lançamento (power / jump / lob)
-- ────────────────────────────────────────────────────────

function LineupCreator.CycleThrowType(player)
    local idx   = player:GetPlayerSlot()
    local types = { "power", "jump", "lob" }
    local current = _throwType[idx] or "power"
    local next_idx = 1
    for i, t in ipairs(types) do
        if t == current then
            next_idx = (i % #types) + 1
            break
        end
    end
    _throwType[idx] = types[next_idx]
    Visual.ShowChat(player, string.format(
        "Tipo de lançamento: %s (%.0f u/s)",
        _throwType[idx]:upper(),
        THROW_TYPES[_throwType[idx]]
    ))

    -- Recalcular se já tiver resultado
    if _results[idx] then
        LineupCreator._Calculate(player)
    end
end

-- ────────────────────────────────────────────────────────
--  Reset
-- ────────────────────────────────────────────────────────

function LineupCreator.Reset(player)
    local idx = player:GetPlayerSlot()
    Visual.RemoveAimHint("aim_" .. idx)
    _state[idx]     = "awaiting_throw"
    _throwPos[idx]  = nil
    _targetPos[idx] = nil
    _results[idx]   = nil
    Visual.ShowChat(player, "Resetado. Pressione E para marcar nova posição de LANÇAMENTO.")
    Visual.ShowStatus(player, "↓ Marque a posição de LANÇAMENTO (pressione E)", { r = 255, g = 200, b = 0 })
end

-- ────────────────────────────────────────────────────────
--  Salvar lineup (serializa para JSON/string)
--  Em workshop map, salvamos em um NetProp ou file (se disponível)
-- ────────────────────────────────────────────────────────

function LineupCreator.SaveLineup(player, name)
    local idx    = player:GetPlayerSlot()
    local result = _results[idx]
    if not result then
        Visual.ShowChat(player, "Nada para salvar — calcule um lineup primeiro.")
        return
    end

    local throwP  = _throwPos[idx]
    local targetP = _targetPos[idx]

    -- Formatar como string para exibição/cópia
    local lineup_str = string.format(
        'name="%s" map="%s" type="%s" throw=(%.0f,%.0f,%.0f) target=(%.0f,%.0f,%.0f) pitch_low=%.2f yaw=%.2f pitch_high=%.2f',
        name or "sem_nome",
        GetMapName(),
        _throwType[idx] or "power",
        throwP.x, throwP.y, throwP.z,
        targetP.x, targetP.y, targetP.z,
        result.low.pitch, result.low.yaw,
        result.high.pitch
    )

    -- Exibir no console para o jogador copiar
    -- (Em workshop, não temos file write; no servidor dedicado com Lua file API, daria pra salvar)
    print("[CS2 Coach Lineup] " .. lineup_str)
    Visual.ShowChat(player, "✓ Lineup salvo no console. Copie de lá!")
    Visual.ShowChat(player, lineup_str)

    return lineup_str
end

-- ────────────────────────────────────────────────────────
--  Exibir lineup salvo (replay da trajetória)
-- ────────────────────────────────────────────────────────

function LineupCreator.ReplayCurrentLineup(player)
    local idx = player:GetPlayerSlot()
    if not _results[idx] then
        Visual.ShowChat(player, "Nenhum lineup calculado ainda.")
        return
    end
    LineupCreator._Calculate(player)
    Visual.ShowStatus(player, "Trajetória reexibida!", { r = 100, g = 255, b = 200 })
end

return LineupCreator
