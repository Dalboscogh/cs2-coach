-- visual.lua
-- Sistema de feedback visual no mundo 3D
--
-- Usa DebugOverlay (disponível via sv_cheats 1) e spawns de props simples
-- para criar marcadores persistentes e arcos de trajetória.
--
-- Nota: DebugOverlay funciona em workshop maps com cheats, ou usando
-- CEnvEntityMaker + prop_dynamic para versão persistente sem cheats.

local Visual = {}

-- Cores (RGB 0-255)
Visual.COLOR_THROW    = { r = 255, g = 200, b = 0,   a = 200 }  -- amarelo = posição de lançamento
Visual.COLOR_TARGET   = { r = 0,   g = 255, b = 100, a = 200 }  -- verde   = alvo
Visual.COLOR_ARC_LOW  = { r = 100, g = 200, b = 255, a = 180 }  -- azul    = arco baixo
Visual.COLOR_ARC_HIGH = { r = 255, g = 100, b = 100, a = 180 }  -- vermelho= arco alto
Visual.COLOR_AIM_HINT = { r = 255, g = 255, b = 255, a = 220 }  -- branco  = ponto de mira

-- Duração padrão dos overlays (segundos). 0 = permanente até ser limpo.
Visual.DEFAULT_DURATION = 0

-- Referências internas dos props criados
local _markers = {}
local _arc_entities = {}

-- ────────────────────────────────────────────────────────
--  Marcador de posição (esfera no chão)
-- ────────────────────────────────────────────────────────

function Visual.DrawThrowMarker(pos, label)
    -- Esfera de debug na posição de lançamento
    DebugDrawSphere(pos, Visual.COLOR_THROW, 12, Visual.DEFAULT_DURATION)
    DebugDrawText(
        VecAdd(pos, Vector(0, 0, 30)),
        label or "LANÇAMENTO",
        true,
        Visual.DEFAULT_DURATION
    )
end

function Visual.DrawTargetMarker(pos, label)
    -- Cruz + círculo no alvo
    DebugDrawSphere(pos, Visual.COLOR_TARGET, 18, Visual.DEFAULT_DURATION)
    -- Linhas formando uma cruz no ponto alvo
    local sz = 25
    DebugDrawLine(
        Vector(pos.x - sz, pos.y, pos.z + 5),
        Vector(pos.x + sz, pos.y, pos.z + 5),
        Visual.COLOR_TARGET.r, Visual.COLOR_TARGET.g, Visual.COLOR_TARGET.b,
        true, Visual.DEFAULT_DURATION
    )
    DebugDrawLine(
        Vector(pos.x, pos.y - sz, pos.z + 5),
        Vector(pos.x, pos.y + sz, pos.z + 5),
        Visual.COLOR_TARGET.r, Visual.COLOR_TARGET.g, Visual.COLOR_TARGET.b,
        true, Visual.DEFAULT_DURATION
    )
    DebugDrawText(
        VecAdd(pos, Vector(0, 0, 35)),
        label or "ALVO",
        true,
        Visual.DEFAULT_DURATION
    )
end

-- ────────────────────────────────────────────────────────
--  Arco de trajetória (lista de pontos → linhas conectadas)
-- ────────────────────────────────────────────────────────

function Visual.DrawTrajectoryArc(points, color, duration)
    color    = color    or Visual.COLOR_ARC_LOW
    duration = duration or Visual.DEFAULT_DURATION

    if #points < 2 then return end

    for i = 1, #points - 1 do
        DebugDrawLine(
            points[i],
            points[i + 1],
            color.r, color.g, color.b,
            true,
            duration
        )
    end

    -- Ponto final (impacto) em destaque
    local last = points[#points]
    DebugDrawSphere(last, color, 8, duration)
end

-- ────────────────────────────────────────────────────────
--  Hint de mira — ponto no mundo onde o jogador deve apontar
--  Para ser visível sem debug overlay, spawnamos um prop.
-- ────────────────────────────────────────────────────────

function Visual.SpawnAimHint(worldPoint, id)
    -- Remove hint anterior com mesmo id
    Visual.RemoveAimHint(id)

    -- Prop pequeno visível no ponto de mira
    -- Usando prop_dynamic com modelo de target simples
    local hint = SpawnEntityFromTableSynchronous("prop_dynamic", {
        model        = "models/props/de_dust/hr_dust/dust_barrel/dust_barrel.vmdl",
        origin       = worldPoint,
        rendercolor  = "255 255 100",
        renderamt    = "200",
        solid        = "0",
        StartDisabled = "0",
    })

    if hint then
        hint:SetAbsScale(0.08)  -- bem pequeno — é um pixel visual
        _markers[id or "default"] = hint
    end

    -- Debug overlay adicional
    DebugDrawSphere(worldPoint, Visual.COLOR_AIM_HINT, 6, 5)
    DebugDrawText(
        VecAdd(worldPoint, Vector(0, 0, 20)),
        "APONTAR AQUI",
        true,
        5
    )
end

function Visual.RemoveAimHint(id)
    local key = id or "default"
    if _markers[key] and IsValidEntity(_markers[key]) then
        _markers[key]:Kill()
        _markers[key] = nil
    end
end

-- ────────────────────────────────────────────────────────
--  Mostrar texto de status para o jogador
-- ────────────────────────────────────────────────────────

function Visual.ShowStatus(player, msg, color)
    -- game_text ou PrintToChat dependendo do que estiver disponível
    local r = color and color.r or 255
    local g = color and color.g or 255
    local b = color and color.b or 100

    -- Usando ClientPrint (disponível em VScript CS2)
    ClientPrint(player, HUD_PRINTCENTER, msg)
end

function Visual.ShowChat(player, msg)
    ClientPrint(player, HUD_PRINTTALK, "\x04[CS2 Coach]\x01 " .. msg)
end

-- ────────────────────────────────────────────────────────
--  Limpar todos os marcadores persistentes
-- ────────────────────────────────────────────────────────

function Visual.ClearAll()
    for id, ent in pairs(_markers) do
        if IsValidEntity(ent) then ent:Kill() end
    end
    _markers = {}
end

-- ────────────────────────────────────────────────────────
--  Mostrar painel de informação (via DebugDrawText no mundo)
-- ────────────────────────────────────────────────────────

function Visual.ShowLineupInfo(throwPos, result, throw_type)
    if not result then return end

    local infoPos = VecAdd(throwPos, Vector(0, 0, 80))
    local low  = result.low
    local high = result.high
    local dist = result.horizontal_dist
    local hdiff = result.height_diff

    local lines = {
        string.format("=== LINEUP (%s) ===", throw_type or "power"),
        string.format("Distância horiz: %.0f u", dist),
        string.format("Diferença altura: %+.0f u", hdiff),
        "",
        string.format("[Arco BAIXO]  pitch: %.1f°  yaw: %.1f°", low.pitch, low.yaw),
        string.format("[Arco ALTO ]  pitch: %.1f°  yaw: %.1f°", high.pitch, high.yaw),
    }

    for i, line in ipairs(lines) do
        DebugDrawText(
            VecAdd(infoPos, Vector(0, 0, (i - 1) * 18)),
            line, true, 8
        )
    end
end

return Visual
