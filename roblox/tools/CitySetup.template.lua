--[[ CitySetup: run once in Roblox Studio's Command Bar (View > Command Bar), after importing
     City_1 .. City_4 and Clouds with File > Import 3D.

     It puts every imported part back on its own spot and size, anchors it, adds the sea, the sky light
     and a spawn point on the road. Running it again is safe: it only moves things back into place.
     Made by build_roblox.py, do not edit the numbers by hand. ]]

local P = --PLACEMENT--

local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local VERSION = "final"
local report = {}
local function say(line) table.insert(report, line) end

if RunService:IsRunning() then
	warn("CitySetup " .. VERSION .. ": the game is playing. Press Stop first, then run this again (changes made during Play are thrown away).")
	return
end

-- every imported copy of each file, wherever it ended up (Studio may call it "City_1", "City_1.glb", ...)
local NAMES = { "City_1", "City_2", "City_3", "City_4", "Clouds" }
local copies = {}
for _, n in ipairs(NAMES) do copies[n] = {} end
for _, m in ipairs(workspace:GetDescendants()) do
	if m:IsA("Model") then
		for _, n in ipairs(NAMES) do
			if m.Name == n or string.find(m.Name, n, 1, true) then
				-- skip models that sit inside another copy of the same file
				local p, inside = m.Parent, false
				while p and p ~= workspace do
					if p.Name == m.Name then inside = true end
					p = p.Parent
				end
				if not inside then table.insert(copies[n], m) end
			end
		end
	end
end

-- which piece of the city is this part? (Studio may add something to the name, like ".001")
local function partKey(part, model, parts)
	local inst = part
	while inst and inst ~= model do
		if parts[inst.Name] then return inst.Name end
		local m = string.match(inst.Name, "^(%a+_%d+)")
		if m and parts[m] then return m end
		inst = inst.Parent
	end
	return nil
end

-- extra copies (a file imported twice) go to ServerStorage, so only one city is left in the world
local extra = game:GetService("ServerStorage"):FindFirstChild("CityExtraCopies") or Instance.new("Folder")
extra.Name = "CityExtraCopies"
extra.Parent = game:GetService("ServerStorage")

local totalPlaced, totalParts = 0, 0
for _, name in ipairs(NAMES) do
	local list, want = copies[name], P[name]
	if #list == 0 then
		say(name .. ": NOT FOUND in Workspace")
	else
		local model = list[1]
		for i = 2, #list do list[i].Parent = extra end
		local isCloud = name == "Clouds"
		local n, placed, lost, colored = 0, 0, {}, 0
		for _, d in ipairs(model:GetDescendants()) do
			if d:IsA("BasePart") then
				n += 1
				d.Anchored = true
				d.CastShadow = not isCloud
				-- Roblox makes a simpler copy of a mesh to show from far away ("Automatic").
				-- For a road loop that spans the whole city, that simpler copy turns into big flat
				-- grey sheets over the buildings. "Precise" always shows the real shape.
				if d:IsA("MeshPart") then
					pcall(function() d.RenderFidelity = Enum.RenderFidelity.Precise end)
				end
				if isCloud then d.Transparency = 0.12 end
				local key = partKey(d, model, want.parts)
				if key then
					local spot = want.parts[key]
					d.Size = spot[2]
					d.CFrame = CFrame.new(spot[1])
					placed += 1
					-- parts without a picture (roads, road lines, concrete, undersides, clouds): the import
					-- leaves them white, so give them back the colour they have on the website
					if spot[3] then
						d.Color = spot[3]
						d.Material = Enum.Material.SmoothPlastic
						for _, sa in ipairs(d:GetChildren()) do
							if sa:IsA("SurfaceAppearance") then pcall(function() sa.Color = spot[3] end) end
						end
						colored += 1
					end
					-- road paint is walked over; ground and buildings get their real shape, not a rough box
					if isCloud or string.match(key, "^Line") then
						d.CanCollide = false
						d.CanQuery = false
					else
						d.CanCollide = true
						pcall(function() d.CollisionFidelity = Enum.CollisionFidelity.PreciseConvexDecomposition end)
					end
				else
					table.insert(lost, d.Name)
				end
			end
		end
		model.Parent = workspace
		totalPlaced += placed
		totalParts += n
		local line = string.format("%s: %d parts, %d placed, %d coloured", name, n, placed, colored)
		if #list > 1 then line ..= string.format(", %d extra copies moved to ServerStorage", #list - 1) end
		if #lost > 0 then line ..= ", unknown names: " .. table.concat(lost, " ", 1, math.min(#lost, 8)) end
		say(line)
	end
end

-- the moving things (step 2): the whole small city is sent to every player at once,
-- so the people and cars are all there when the game starts
workspace.StreamingEnabled = false
local life = workspace:FindFirstChild("Life")
if life then
	local n, names = 0, {}
	for _, d in ipairs(life:GetDescendants()) do
		if d:IsA("BasePart") then
			n += 1
			d.Anchored = true
			if #names < 4 then table.insert(names, d:GetFullName()) end
		end
	end
	say(string.format("Life: %d parts (should be 104). Examples: %s", n, table.concat(names, " | ")))
else
	say("Life: not in Workspace (fine if you have not done step 2 yet)")
end

-- keep only the city in the world: anything else with parts (the Baseplate, old tries, other
-- imports) moves to ServerStorage > NotCity. Nothing is deleted; drag it back if you want it.
local KEEP = { City_1 = true, City_2 = true, City_3 = true, City_4 = true, Clouds = true, Life = true, CitySpawn = true }
local store = game:GetService("ServerStorage"):FindFirstChild("NotCity") or Instance.new("Folder")
store.Name = "NotCity"
store.Parent = game:GetService("ServerStorage")
for _, child in ipairs(workspace:GetChildren()) do
	local ours = KEEP[child.Name] or child:IsA("Terrain") or child:IsA("Camera")
	for _, n in ipairs(NAMES) do
		if copies[n][1] == child then ours = true end
	end
	if not ours then
		local parts = child:IsA("BasePart") and 1 or 0
		for _, d in ipairs(child:GetDescendants()) do
			if d:IsA("BasePart") then parts += 1 end
		end
		if parts > 0 then
			child.Parent = store
			say(string.format("moved %s (%d parts) to ServerStorage > NotCity", child.Name, parts))
		end
	end
end

-- the sea: terrain water around the city, its surface where the web version has it
local SEA_Y = P.seaLevel
workspace.Terrain:FillBlock(CFrame.new(0, SEA_Y - 8, 0), Vector3.new(2048, 16, 2048), Enum.Material.Water)
workspace.Terrain.WaterColor = P.seaColor
workspace.Terrain.WaterTransparency = 0.3
workspace.Terrain.WaterWaveSize = 0.1

-- the sky: sun from the same direction, same soft blue air
-- (the web city has the sun 45 degrees up; early afternoon gives about the same light)
Lighting.ClockTime = 14
Lighting.GeographicLatitude = 30
Lighting.Ambient = Color3.new(0.25, 0.3, 0.38)
Lighting.OutdoorAmbient = P.ambient:Lerp(Color3.new(0, 0, 0), 0.45)
Lighting.Brightness = 2.5
local atm = Lighting:FindFirstChildOfClass("Atmosphere") or Instance.new("Atmosphere", Lighting)
atm.Color = P.skyHorizon
atm.Decay = P.skyZenith
atm.Density = 0.3
atm.Haze = 1.2

-- a spawn point on road loop A, so players start in the city and not in the sea
local spawn = workspace:FindFirstChild("CitySpawn") or Instance.new("SpawnLocation")
spawn.Name = "CitySpawn"
spawn.Anchored = true
spawn.Size = Vector3.new(8, 1, 8)
spawn.Transparency = 1
spawn.CanCollide = false
spawn.Position = P.spawn
spawn.Parent = workspace

print("CitySetup " .. VERSION .. " report:")
for _, line in ipairs(report) do print("  " .. line) end
local expectedParts = 0
for _, n in ipairs(NAMES) do for _ in pairs(P[n].parts) do expectedParts += 1 end end
print(string.format("CitySetup %s done: %d of %d parts placed (should be %d of %d).", VERSION, totalPlaced, totalParts, expectedParts, expectedParts))
