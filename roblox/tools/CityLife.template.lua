--[[ CityLife: people, animals, cars and spaceships moving around the city.

     Put this in StarterPlayer > StarterPlayerScripts as a LocalScript (it runs on each player's
     computer, so the movement is smooth). It needs the imported model "Life" (Life.glb) in Workspace
     and the city from step 1. Made by build_life.py: change the lists there, not the numbers here. ]]

--DATA--

local RunService = game:GetService("RunService")

-- ---------- find the imported model ----------
local lifeModel = workspace:WaitForChild("Life", 30)
if not lifeModel then
	warn("CityLife: Workspace has no model called Life. Import Life.glb and name it Life.")
	return
end

local tagOf = {}     -- "c_ninja_F3" -> creature entry
for _, c in ipairs(LIFE) do
	for tag in pairs(c.offsets) do tagOf[tag] = c end
end

local function findTag(inst)
	while inst and inst ~= lifeModel do
		if tagOf[inst.Name] then return inst.Name end
		-- in case Studio added something to the name, like "c_ninja_F1.001"
		local m = string.match(inst.Name, "^(.-_F%d+)")
		if m and tagOf[m] then return m end
		inst = inst.Parent
	end
	return nil
end

for _, c in ipairs(LIFE) do c.parts = {} end
for _, d in ipairs(lifeModel:GetDescendants()) do
	if d:IsA("BasePart") then
		local tag = findTag(d)
		local c = tag and tagOf[tag]
		if c then
			local f = tonumber(string.match(tag, "_F(%d+)"))
			d.Anchored = true
			d.CanCollide = false
			d.CanTouch = false
			d.CanQuery = false
			table.insert(c.parts, { part = d, frame = f, offset = CFrame.new(c.offsets[tag]) })
		end
	end
end

local found = 0
for _, c in ipairs(LIFE) do
	if #c.parts == 0 then
		warn("CityLife: did not find " .. c.file .. " (" .. c.name .. ") inside Life")
	else
		found += 1
	end
end

-- ---------- paths ----------
local function prepare(points)
	local L = { 0 }
	for i = 2, #points + 1 do
		local a, b = points[i - 1], points[(i - 1) % #points + 1]
		L[i] = L[i - 1] + (b.p - a.p).Magnitude
	end
	return { pts = points, L = L, len = L[#points + 1] }
end

local rayParams = RaycastParams.new()
rayParams.FilterType = Enum.RaycastFilterType.Exclude
rayParams.FilterDescendantsInstances = { lifeModel }

local roads, roadNames = {}, {}
for name, list in pairs(ROADS) do
	local pts = {}
	for _, q in ipairs(list) do
		local p = q[1]
		-- sit the road line right on the road surface (like the web version does)
		local hit = workspace:Raycast(p + Vector3.new(0, 0.12 * SCALE, 0), Vector3.new(0, -0.3 * SCALE, 0), rayParams)
		if hit then p = Vector3.new(p.X, hit.Position.Y, p.Z) end
		table.insert(pts, { p = p, w = q[2] })
	end
	roads[name] = prepare(pts)
	table.insert(roadNames, name)
end
table.sort(roadNames)

local walks = {}
for _, list in ipairs(WALKS) do
	local pts = {}
	for _, p in ipairs(list) do table.insert(pts, { p = p, w = 0 }) end
	table.insert(walks, prepare(pts))
end

local function at(rd, s)
	s = s % rd.len
	local lo, hi = 1, #rd.pts + 1
	while hi - lo > 1 do
		local mid = (lo + hi) // 2
		if rd.L[mid] <= s then lo = mid else hi = mid end
	end
	local t = (s - rd.L[lo]) / math.max(1e-6, rd.L[lo + 1] - rd.L[lo])
	local a, b = rd.pts[lo], rd.pts[lo % #rd.pts + 1]
	return a.p:Lerp(b.p, t), a.w
end

-- ---------- give everybody a place ----------
local roadSlot, walkSlot, skySlot = 0, 0, 0
local U = SCALE
for _, c in ipairs(LIFE) do
	c.dir = 1
	c.t0 = math.random() * 10
	c.timeScale = 1
	if c.kind == "sky" then
		local i = skySlot
		skySlot += 1
		c.rx = (2.4 + (i % 4) * 0.7) * U
		c.rz = (2 + ((i + 2) % 4) * 0.6) * U
		c.y0 = (1.1 + (i % 3) * 0.45 + (c.file == "a_snik" and 0.4 or 0)) * U
		c.amp = 0.18 * U
		c.ph = i * 1.7
		c.th = i * 0.9
		c.dir = (i % 2 == 1) and -1 or 1
		c.v = c.speed * U
	elseif c.kind == "walk" and #walks > 0 then
		local k = walkSlot
		walkSlot += 1
		c.walk = walks[k % #walks + 1]
		c.s = (k * 0.37 % 1) * c.walk.len
		c.dir = (k % 2 == 1) and -1 or 1
		c.yaw = 0
		c.v = c.size * c.speed * U
	else
		local k = roadSlot
		roadSlot += 1
		c.road = roads[roadNames[k % #roadNames + 1]]
		c.s = (k * 0.37 % 1) * c.road.len
		c.dir = (k % 3 == 1) and -1 or 1
		c.hover = c.kind == "car" and c.extra * U or 0
		c.lat = c.kind == "car" and 0.24 or ((k % 2 == 1) and 0.43 or -0.43) * c.dir
		c.v = (c.kind == "walk" and c.size * c.speed or c.speed) * U
		if c.kind == "animal" then c.timeScale = c.speed / (c.size * 1.45) end
	end
end

-- ---------- move them every frame ----------
local UP = Vector3.new(0, 1, 0)
local function flat(v)
	v = Vector3.new(v.X, 0, v.Z)
	return v.Magnitude > 1e-6 and v.Unit or Vector3.new(0, 0, -1)
end

local movedParts, movedCFrames = {}, {}
local clock = 0

RunService.RenderStepped:Connect(function(dt)
	dt = math.min(dt, 0.05)
	clock += dt
	table.clear(movedParts)
	table.clear(movedCFrames)
	for _, c in ipairs(LIFE) do
		local base
		if c.kind == "sky" then
			c.th += c.v * dt / c.rx * c.dir
			local function P(th)
				return Vector3.new(CENTER.X + c.rx * math.cos(th), c.y0 + c.amp * math.sin(2 * th + c.ph), CENTER.Z + c.rz * math.sin(th))
			end
			local p = P(c.th)
			local d = (P(c.th + 0.01 * c.dir) - p).Unit
			base = CFrame.lookAt(p, p + d) * CFrame.Angles(0, 0, c.extra * c.dir)
		elseif c.walk then
			c.s += c.v * c.dir * dt
			local p = at(c.walk, c.s)
			local q = at(c.walk, c.s + 0.02 * U * c.dir)
			local d = q - p
			if d.Magnitude > 1e-4 then
				local want = math.atan2(-d.X, -d.Z)
				local diff = math.atan2(math.sin(want - c.yaw), math.cos(want - c.yaw))
				c.yaw += diff * math.min(1, dt * 8)
			end
			base = CFrame.new(p) * CFrame.Angles(0, c.yaw, 0)
		else
			c.s += c.v * c.dir * dt
			local p, w = at(c.road, c.s)
			local q = at(c.road, c.s + 0.03 * U * c.dir)
			local fwd = flat(q - p)
			local right = fwd:Cross(UP)
			p = p + right * (c.lat * w * c.dir) + Vector3.new(0, c.hover, 0)
			base = CFrame.lookAt(p, p + fwd)
		end
		-- flip book: show one pose of the walk cycle at a time
		local frame = 1
		if c.frames > 1 and c.duration > 0 then
			frame = math.floor(((clock + c.t0) * c.timeScale / c.duration) * c.frames) % c.frames + 1
		end
		for _, e in ipairs(c.parts) do
			e.part.Transparency = (e.frame == frame) and 0 or 1
			table.insert(movedParts, e.part)
			table.insert(movedCFrames, base * e.offset)
		end
	end
	workspace:BulkMoveTo(movedParts, movedCFrames, Enum.BulkMoveMode.FireCFrameChanged)
end)

print("CityLife: " .. found .. " of " .. #LIFE .. " moving things are in the city.")
