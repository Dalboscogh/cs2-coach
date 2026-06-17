-- map_data.lua
-- Spots conhecidos por mapa (posições de lançamento + alvos pré-configurados)
-- Servem como "biblioteca" de lineups para o modo de treino guiado.
--
-- Formato de cada lineup:
-- {
--   name        = "nome da utilidade",
--   description = "contexto (ex: 'smoke B site from CT')",
--   grenade     = "smoke" | "flash" | "he" | "molotov",
--   side        = "T" | "CT" | "both",
--   throw_pos   = Vector(x, y, z),   -- posição de lançamento
--   target_pos  = Vector(x, y, z),   -- onde deve cair
--   throw_type  = "power" | "jump",  -- tipo de lançamento
--   difficulty  = 1..5,              -- 1=fácil, 5=pro lineup
-- }
--
-- ATENÇÃO: As coordenadas aqui são aproximadas e precisam ser calibradas
-- dentro do mapa de treino quando você construir as áreas no Hammer.
-- Use o Lineup Creator para gerar as coordenadas precisas!

local MapData = {}

-- ────────────────────────────────────────────────────────
--  DE_INFERNO
-- ────────────────────────────────────────────────────────
MapData["de_inferno"] = {
    -- Smokes Terroristas
    {
        name        = "Smoke Cabeça da Banana",
        description = "Fecha o choke da banana pra CT não ver os Ts chegando",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "power",
        difficulty  = 2,
        -- Lança de fora da banana (lado T) em direção ao choke
        throw_pos   = Vector(-998, 698, -5),
        target_pos  = Vector(-302, 1130, -32),
    },
    {
        name        = "Smoke CT de Banana",
        description = "Fecha o CT spawn, permite execução B sem pressure do CT",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "jump",   -- jump throw para esse alcance
        difficulty  = 3,
        throw_pos   = Vector(-1180, 430, -5),
        target_pos  = Vector(700, 1100, -90),
    },
    {
        name        = "Smoke Sandbags B site",
        description = "Fecha sandbags no B, util para defesa ou pós-plant",
        grenade     = "smoke",
        side        = "CT",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(465, 1048, -60),
        target_pos  = Vector(-80, 1500, -130),
    },
    -- Flashbangs
    {
        name        = "Flash Banana (do balcony)",
        description = "Cega Ts vindo pela banana. Jogada do balcony da janela",
        grenade     = "flash",
        side        = "CT",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(310, 765, 80),
        target_pos  = Vector(-660, 850, 50),
    },
    -- HEs
    {
        name        = "HE Choke Banana (anti-rush)",
        description = "Causa dano no rush T pela banana. Acerta ~50-70 HP",
        grenade     = "he",
        side        = "CT",
        throw_type  = "power",
        difficulty  = 3,
        throw_pos   = Vector(200, 890, 20),
        target_pos  = Vector(-450, 620, -10),
    },
    -- Molotovs
    {
        name        = "Molotov Banana entry",
        description = "Queima a entrada da banana, força Ts a esperarem ou sofrerem dano",
        grenade     = "molotov",
        side        = "CT",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(120, 1000, 10),
        target_pos  = Vector(-550, 700, -20),
    },
}

-- ────────────────────────────────────────────────────────
--  DE_DUST2
-- ────────────────────────────────────────────────────────
MapData["de_dust2"] = {
    {
        name        = "Smoke CT de Long (A)",
        description = "Fecha CT ao executar A por Long. Lineup do corner de Long",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "jump",
        difficulty  = 3,
        throw_pos   = Vector(-1400, 900, -134),
        target_pos  = Vector(730, 2500, -134),
    },
    {
        name        = "Smoke Cabeça do CT (A site)",
        description = "Fecha o spot do CT no A, necessário em qualquer exec A",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(-640, 1780, -134),
        target_pos  = Vector(640, 2300, -134),
    },
    {
        name        = "Smoke Mid doors",
        description = "Fecha as portas do mid para Ts passarem pelo short sem exposição",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "power",
        difficulty  = 1,
        throw_pos   = Vector(-500, 380, -70),
        target_pos  = Vector(70, 570, -70),
    },
    {
        name        = "Flash Over Long",
        description = "Flash que cega CTs em Long, permite peek seguro",
        grenade     = "flash",
        side        = "T",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(-1560, 670, -134),
        target_pos  = Vector(-900, 1200, 200),
    },
    {
        name        = "Smoke B tuns",
        description = "Fecha o CT/car em B, permite entrada segura pelos tunnels",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(150, -1100, -134),
        target_pos  = Vector(560, -780, -134),
    },
}

-- ────────────────────────────────────────────────────────
--  DE_MIRAGE
-- ────────────────────────────────────────────────────────
MapData["de_mirage"] = {
    {
        name        = "Smoke Jungle (A)",
        description = "Fecha o Jungle/CT ao executar A, pair obrigatória",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "jump",
        difficulty  = 4,
        throw_pos   = Vector(-940, -440, -72),
        target_pos  = Vector(-340, 690, -72),
    },
    {
        name        = "Smoke CT de Ramp (A)",
        description = "Fecha o CT spot no A, lineup do ramp",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "jump",
        difficulty  = 3,
        throw_pos   = Vector(-1060, -250, -72),
        target_pos  = Vector(20, 700, -72),
    },
    {
        name        = "Smoke Window (mid)",
        description = "Fecha a janela para controle de mid, essencial em MIrage",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(-1200, -800, -72),
        target_pos  = Vector(-500, -350, 50),
    },
}

-- ────────────────────────────────────────────────────────
--  DE_NUKE
-- ────────────────────────────────────────────────────────
MapData["de_nuke"] = {
    {
        name        = "Smoke Helipad (T side)",
        description = "Fecha a entrada do heli, crucial para T-side",
        grenade     = "smoke",
        side        = "T",
        throw_type  = "power",
        difficulty  = 3,
        throw_pos   = Vector(-800, -990, -415),
        target_pos  = Vector(380, -1560, -415),
    },
    {
        name        = "Smoke Ramp Upper",
        description = "Fecha a ramp para Upper A, padrão em Nuke CT",
        grenade     = "smoke",
        side        = "CT",
        throw_type  = "power",
        difficulty  = 2,
        throw_pos   = Vector(650, -1090, -415),
        target_pos  = Vector(-620, -990, -380),
    },
}

-- ────────────────────────────────────────────────────────
--  Funções de acesso
-- ────────────────────────────────────────────────────────

-- Retorna todos os lineups de um mapa, opcionalmente filtrado por grenade/side
function MapData.GetLineups(map_name, filters)
    local lineups = MapData[map_name]
    if not lineups then return {} end
    if not filters then return lineups end

    local result = {}
    for _, lu in ipairs(lineups) do
        local match = true
        if filters.grenade and lu.grenade ~= filters.grenade then match = false end
        if filters.side and lu.side ~= filters.side and lu.side ~= "both" then match = false end
        if filters.max_difficulty and lu.difficulty > filters.max_difficulty then match = false end
        if match then table.insert(result, lu) end
    end
    return result
end

-- Mapas disponíveis
function MapData.GetAvailableMaps()
    local maps = {}
    for k, _ in pairs(MapData) do
        if type(k) == "string" then
            table.insert(maps, k)
        end
    end
    table.sort(maps)
    return maps
end

return MapData
