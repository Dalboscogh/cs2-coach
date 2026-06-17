-- grenade_calc.lua
-- Cálculo de trajetória e balística inversa de granadas CS2
--
-- Constantes do CS2 (valores aproximados da comunidade, testados empiricamente):
--   - Power throw (click esquerdo):  1430 units/s
--   - Lob throw (click direito):      600 units/s  (ainda não há throw no CS2 vanilla, mas útil pra mods)
--   - Gravity: 800 units/s²
--   - O player adiciona ~5% da sua velocidade horizontal à granada
--
-- Referências:
--   https://github.com/ValveSoftware/source-sdk-2013 (física Source)
--   Testes da comunidade de CS:GO/CS2

local GrenadeCalc = {}

-- ────────────────────────────────────────────────────────
--  Constantes
-- ────────────────────────────────────────────────────────

GrenadeCalc.GRAVITY          = 800.0   -- units/s² (sv_gravity padrão)
GrenadeCalc.THROW_SPEED_POWER =1430.0  -- power throw (left click + run)
GrenadeCalc.THROW_SPEED_LOB  = 600.0   -- lob throw
GrenadeCalc.THROW_SPEED_JUMP = 1050.0  -- running jump throw (mais comum em lineups)
GrenadeCalc.SIM_DT           = 0.01    -- passo de simulação (segundos)
GrenadeCalc.SIM_MAX_STEPS    = 600     -- ~6 segundos de simulação max
GrenadeCalc.GRENADE_RADIUS   = 2.5     -- radius para colisão
GrenadeCalc.BOUNCE_DAMPING   = 0.45    -- 0 = para, 1 = sem perda (estimativa)

-- ────────────────────────────────────────────────────────
--  Vetor utilitário (CS2 VScript usa Vector())
-- ────────────────────────────────────────────────────────

local function VecLength(v)
    return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
end

local function VecLengthXY(v)
    return math.sqrt(v.x * v.x + v.y * v.y)
end

local function VecNormalize(v)
    local len = VecLength(v)
    if len < 0.0001 then return Vector(0, 0, 0) end
    return Vector(v.x / len, v.y / len, v.z / len)
end

local function VecAdd(a, b) return Vector(a.x + b.x, a.y + b.y, a.z + b.z) end
local function VecSub(a, b) return Vector(a.x - b.x, a.y - b.y, a.z - b.z) end
local function VecScale(v, s) return Vector(v.x * s, v.y * s, v.z * s) end
local function VecDot(a, b) return a.x*b.x + a.y*b.y + a.z*b.z end

-- ────────────────────────────────────────────────────────
--  Converter ângulo de mira → vetor de velocidade inicial
-- ────────────────────────────────────────────────────────

-- pitch, yaw em graus (convenção CS2: pitch positivo = olhando pra baixo)
function GrenadeCalc.AimAngleToVelocity(pitch_deg, yaw_deg, throw_speed)
    local pitch = math.rad(pitch_deg)
    local yaw   = math.rad(yaw_deg)

    -- No CS2, pitch negativo = olhando pra cima (inversão)
    local vx = math.cos(-pitch) * math.cos(yaw)
    local vy = math.cos(-pitch) * math.sin(yaw)
    local vz = math.sin(-pitch)

    return Vector(vx * throw_speed, vy * throw_speed, vz * throw_speed)
end

-- Vetor de velocidade → ângulo de mira (pitch, yaw em graus)
function GrenadeCalc.VelocityToAimAngle(vel)
    local xyLen = VecLengthXY(vel)
    local pitch_deg = -math.deg(math.atan2(vel.z, xyLen))  -- negativo = convenção CS2
    local yaw_deg   = math.deg(math.atan2(vel.y, vel.x))
    return pitch_deg, yaw_deg
end

-- ────────────────────────────────────────────────────────
--  Simulação de trajetória (forward)
--  Retorna lista de pontos {Vector, ...}
-- ────────────────────────────────────────────────────────

function GrenadeCalc.SimulateTrajectory(startPos, initVelocity, options)
    options = options or {}
    local g      = options.gravity      or GrenadeCalc.GRAVITY
    local dt     = options.dt           or GrenadeCalc.SIM_DT
    local maxSteps = options.max_steps  or GrenadeCalc.SIM_MAX_STEPS
    local detectGround = options.detect_ground ~= false  -- padrão true

    local points  = {}
    local pos     = Vector(startPos.x,      startPos.y,      startPos.z)
    local vel     = Vector(initVelocity.x, initVelocity.y, initVelocity.z)
    local landed  = false

    for i = 1, maxSteps do
        table.insert(points, Vector(pos.x, pos.y, pos.z))

        -- Aplicar gravidade
        vel.z = vel.z - g * dt

        -- Atualizar posição
        local newPos = VecAdd(pos, VecScale(vel, dt))

        -- Detecção de colisão com o mundo (trace ray)
        if detectGround then
            local trace = TraceLine(pos, newPos, nil)
            if trace.hit then
                -- Granada bateu em algo — registrar ponto de impacto e parar
                table.insert(points, trace.pos)
                landed = true
                break
            end
        end

        pos = newPos
    end

    return points, landed
end

-- ────────────────────────────────────────────────────────
--  BALÍSTICA INVERSA
--  Dado: posição de lançamento, posição alvo, velocidade de lançamento
--  Retorna: {pitch_low, yaw, pitch_high} — dois arcos possíveis
--
--  Equação da balística:
--    h  = d * tan(θ) - g*d² / (2*v²*cos²(θ))
--  Onde:
--    d  = distância horizontal (m)
--    h  = diferença de altura (alvo.z - origem.z)
--    θ  = ângulo de lançamento (positivo = para cima)
--    v  = velocidade inicial
--    g  = gravidade
-- ────────────────────────────────────────────────────────

function GrenadeCalc.SolveThrowAngle(throwPos, targetPos, throw_speed, options)
    options = options or {}
    local g = options.gravity or GrenadeCalc.GRAVITY

    local dx = targetPos.x - throwPos.x
    local dy = targetPos.y - throwPos.y
    local dz = targetPos.z - throwPos.z

    local horizontalDist = math.sqrt(dx * dx + dy * dy)
    local yaw_rad = math.atan2(dy, dx)
    local yaw_deg = math.deg(yaw_rad)

    local v  = throw_speed
    local v2 = v * v
    local v4 = v2 * v2

    -- Discriminante: v⁴ - g*(g*d² + 2*h*v²)
    local discriminant = v4 - g * (g * horizontalDist * horizontalDist + 2 * dz * v2)

    if discriminant < 0 then
        -- Alvo fora de alcance com essa velocidade
        return nil, "Alvo fora de alcance (tente uma velocidade maior ou posição mais próxima)"
    end

    local sqrtDisc = math.sqrt(discriminant)

    -- Dois ângulos: arco baixo e arco alto
    local angle_low_rad  = math.atan2(v2 - sqrtDisc, g * horizontalDist)
    local angle_high_rad = math.atan2(v2 + sqrtDisc, g * horizontalDist)

    -- Converter para convenção CS2 (pitch negativo = para cima)
    local pitch_low  = -math.deg(angle_low_rad)
    local pitch_high = -math.deg(angle_high_rad)

    return {
        low = {
            pitch = pitch_low,
            yaw   = yaw_deg,
            arc   = "baixo",   -- trajetória mais reta, mais rápida
        },
        high = {
            pitch = pitch_high,
            yaw   = yaw_deg,
            arc   = "alto",    -- trajetória mais alta, cai mais verticalmente
        },
        horizontal_dist = horizontalDist,
        height_diff     = dz,
    }
end

-- ────────────────────────────────────────────────────────
--  Dado o ângulo calculado, retorna o ponto no mundo que
--  representa "onde o jogador deve apontar o crosshair"
--  para aquela angulação — útil para criar o marcador visual.
--
--  Como funciona: projeta um ponto a X units na direção do ângulo
--  a partir dos olhos do jogador (eye position).
-- ────────────────────────────────────────────────────────

function GrenadeCalc.GetAimWorldPoint(eyePos, pitch_deg, yaw_deg, dist)
    dist = dist or 150  -- units à frente dos olhos

    local pitch = math.rad(pitch_deg)
    local yaw   = math.rad(yaw_deg)

    local dir = Vector(
        math.cos(-pitch) * math.cos(yaw),
        math.cos(-pitch) * math.sin(yaw),
        math.sin(-pitch)
    )

    return VecAdd(eyePos, VecScale(dir, dist))
end

-- ────────────────────────────────────────────────────────
--  Estimar tempo de voo (para feedback "a smoke vai cair em Xs")
-- ────────────────────────────────────────────────────────

function GrenadeCalc.EstimateFlightTime(horizontalDist, pitch_deg, throw_speed, options)
    options = options or {}
    local g = options.gravity or GrenadeCalc.GRAVITY
    local pitch = -math.rad(pitch_deg)  -- converter de volta para rad positivo
    local vx = throw_speed * math.cos(pitch)
    if vx < 1 then return 0 end
    return horizontalDist / vx
end

return GrenadeCalc
